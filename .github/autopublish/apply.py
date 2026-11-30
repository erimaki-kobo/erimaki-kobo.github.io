"""Apply publish bundles (downloaded from the Drive folder) to the site checkout.

usage: python3 -I .github/autopublish/apply.py <dir with downloaded files> <repo root>

A bundle is  <YYYYMMDD-HHMM>__<slug>__<first 16 hex of its sha256>.tar.gz  and holds
  manifest.json   {"kind": "new" | "update" | "probe", "slug": "...", "lastmod": "YYYY-MM-DD",
                   "card": {"title": "...", "desc": "..."}}        (card: kind "new" only; `code` in backticks)
  files/en/<slug>/...            the page (index.html and what it loads)
  files/.github/<name>/...       optional sources to rebuild it (never workflows/ or autopublish/)

Each bundle is applied once: its name goes to done.txt, or to rejected.txt with the reason.
Nothing in a rejected bundle is written to the site. Prints `changed=true|false` and `message=...`
for $GITHUB_OUTPUT; exits 1 if any bundle was rejected or the canary file is missing.
"""
import hashlib, html, io, json, re, sys, tarfile
from html.parser import HTMLParser
from pathlib import Path

SITE = "https://erimaki-kobo.github.io"
NAME_RE = re.compile(r"^(\d{8}-\d{4})__([a-z0-9][a-z0-9-]{2,80})__([0-9a-f]{16})\.tar\.gz$")
OK_EXT = {".html", ".json", ".jsonl", ".py", ".sh", ".js", ".md", ".txt", ".css", ".svg", ".png", ".jpg", ".xz", ".gz", ".yaml", ".yml", ".csv", ".tsv"}
MAX_TOTAL, MAX_FILES, MAX_HTML = 8_000_000, 300, 600_000
CJK = re.compile(r"[぀-ヿ㐀-鿿＀-￯]")


class Reject(Exception):
    pass


class Page(HTMLParser):
    VOID = {"meta", "link", "br", "input", "img", "hr", "source", "wbr", "col", "area", "base"}

    def __init__(self):
        super().__init__()
        self.stack, self.lang, self.canonical, self.viewport, self.robots, self.title, self.ext_scripts, self.bad = [], None, None, False, "", False, [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        if tag == "meta" and a.get("name") == "viewport":
            self.viewport = True
        if tag == "meta" and a.get("name") == "robots":
            self.robots = a.get("content") or ""
        if tag == "title":
            self.title = True
        if tag == "script" and re.match(r"(https?:)?//", a.get("src") or ""):
            self.ext_scripts.append(a["src"])
        if tag not in self.VOID and tag != "option":
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID or tag == "option":
            return
        if not self.stack or self.stack[-1] != tag:
            self.bad.append(tag)
        else:
            self.stack.pop()


def check_index(text, slug):
    if len(text.encode()) > MAX_HTML:
        raise Reject("index.html is larger than %d bytes" % MAX_HTML)
    p = Page()
    p.feed(text)
    if p.bad or p.stack:
        raise Reject("index.html tags do not nest: %s %s" % (p.bad[:3], p.stack[-3:]))
    if p.lang != "en":
        raise Reject('index.html needs <html lang="en">')
    want = "%s/en/%s/" % (SITE, slug)
    if p.canonical != want:
        raise Reject("canonical is %r, expected %r" % (p.canonical, want))
    if not p.viewport or not p.title:
        raise Reject("index.html needs a viewport meta and a title")
    if "noindex" in p.robots.lower():
        raise Reject("index.html has noindex")
    if p.ext_scripts:
        raise Reject("index.html loads an external script: %s" % p.ext_scripts[0])
    if CJK.search(text):
        raise Reject("index.html contains Japanese or other CJK text")
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', text, re.S):
        try:
            json.loads(m.group(1))
        except ValueError as e:
            raise Reject("JSON-LD does not parse: %s" % e)


def read_bundle(path, slug):
    """Return (manifest, {repo-relative path: bytes}) or raise Reject. Nothing is written."""
    files, total = {}, 0
    with tarfile.open(path, "r:gz") as tf:
        members = tf.getmembers()
        if len(members) > MAX_FILES:
            raise Reject("more than %d entries" % MAX_FILES)
        manifest = None
        for m in members:
            if m.isdir():
                continue
            if not m.isfile():
                raise Reject("not a regular file: %s" % m.name)
            name = m.name[2:] if m.name.startswith("./") else m.name
            parts = name.split("/")
            if name.startswith("/") or ".." in parts or "" in parts:
                raise Reject("bad path: %s" % m.name)
            total += m.size
            if total > MAX_TOTAL:
                raise Reject("bundle unpacks to more than %d bytes" % MAX_TOTAL)
            data = tf.extractfile(m).read()
            if name == "manifest.json":
                manifest = json.loads(data.decode("utf-8"))
                continue
            if parts[0] != "files":
                raise Reject("unexpected entry: %s" % name)
            rel = parts[1:]
            ok_page = len(rel) >= 3 and rel[0] == "en" and rel[1] == slug
            ok_src = len(rel) >= 3 and rel[0] == ".github" and re.fullmatch(r"[a-z0-9][a-z0-9-]*", rel[1]) and rel[1] not in ("workflows", "autopublish")
            if not (ok_page or ok_src):
                raise Reject("path not allowed: %s" % "/".join(rel))
            if any(seg.startswith(".") for seg in (rel[1:] if ok_src else rel)) or Path(rel[-1]).suffix.lower() not in OK_EXT:
                raise Reject("file type not allowed: %s" % "/".join(rel))
            files["/".join(rel)] = data
    if not isinstance(manifest, dict):
        raise Reject("manifest.json missing")
    return manifest, files


def card_html(slug, card, date):
    def inline(s):
        return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(s, quote=False))
    return ('<article class="card">\n<h2><a href="%s/">%s</a></h2>\n<p>%s</p>\n<p class="meta">Published %s</p>\n</article>\n'
            % (slug, inline(card["title"]), inline(card["desc"]), date))


def set_sitemap(text, slug, date):
    loc = "%s/en/%s/" % (SITE, slug)
    pat = re.compile(r"(<loc>%s</loc>\s*<lastmod>)[0-9-]+(</lastmod>)" % re.escape(loc))
    if pat.search(text):
        return pat.sub(lambda m: m.group(1) + date + m.group(2), text)
    if loc in text:
        raise Reject("sitemap has %s without a lastmod this script can rewrite" % loc)
    add = "<url>\n<loc>%s</loc>\n<lastmod>%s</lastmod>\n</url>\n" % (loc, date)
    if text.count("</urlset>") != 1:
        raise Reject("sitemap.xml has no single </urlset>")
    return text.replace("</urlset>", add + "</urlset>")


def apply_one(path, root):
    m = NAME_RE.match(path.name)
    if not m:
        raise Reject("file name does not match <YYYYMMDD-HHMM>__<slug>__<sha16>.tar.gz")
    slug, sha16 = m.group(2), m.group(3)
    if hashlib.sha256(path.read_bytes()).hexdigest()[:16] != sha16:
        raise Reject("sha256 of the file does not match its name")
    manifest, files = read_bundle(path, slug)
    kind, date = manifest.get("kind"), manifest.get("lastmod", "")
    if manifest.get("slug") != slug:
        raise Reject("manifest slug differs from the file name")
    if kind == "probe":
        return "probe"
    if kind not in ("new", "update") or not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
        raise Reject("manifest needs kind new|update and lastmod YYYY-MM-DD")
    page_dir = root / "en" / slug
    idx_key = "en/%s/index.html" % slug
    if kind == "new":
        if page_dir.exists():
            raise Reject("en/%s/ already exists (use kind update)" % slug)
        card = manifest.get("card") or {}
        if not (isinstance(card.get("title"), str) and isinstance(card.get("desc"), str) and 20 <= len(card["title"]) <= 200 and 40 <= len(card["desc"]) <= 700):
            raise Reject("kind new needs card.title (20-200 chars) and card.desc (40-700 chars)")
        if CJK.search(card["title"] + card["desc"]):
            raise Reject("card contains CJK text")
        if idx_key not in files:
            raise Reject("kind new needs files/en/%s/index.html" % slug)
    elif not (page_dir / "index.html").exists():
        raise Reject("en/%s/ does not exist (use kind new)" % slug)
    if idx_key in files:
        check_index(files[idx_key].decode("utf-8"), slug)
    for rel, data in files.items():
        if rel.endswith(".json"):
            try:
                json.loads(data.decode("utf-8"))
            except ValueError as e:
                raise Reject("%s does not parse: %s" % (rel, e))
    # everything checked: compute the two shared files first, then write
    sm = set_sitemap((root / "sitemap.xml").read_text(encoding="utf-8"), slug, date)
    index_p = root / "en" / "index.html"
    index_t = index_p.read_text(encoding="utf-8")
    if kind == "new":
        anchor = '<article class="card">'
        if anchor not in index_t or ('href="%s/"' % slug) in index_t:
            raise Reject("en/index.html: no card list, or the slug is already listed")
        index_t = index_t.replace(anchor, card_html(slug, manifest["card"], date) + anchor, 1)
    for rel, data in files.items():
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    (root / "sitemap.xml").write_text(sm, encoding="utf-8")
    index_p.write_text(index_t, encoding="utf-8")
    return kind


def main():
    src, root = Path(sys.argv[1]), Path(sys.argv[2])
    state = root / ".github" / "autopublish"
    done_p, rej_p = state / "done.txt", state / "rejected.txt"
    seen = set()
    for p in (done_p, rej_p):
        if p.exists():
            seen |= {l.split("\t")[0] for l in p.read_text(encoding="utf-8").splitlines() if l.strip()}
    if not (src / "README.txt").exists():
        print("::error::canary README.txt was not downloaded: the Drive folder listing did not work", file=sys.stderr)
        print("changed=false")
        return 1
    applied, rejected = [], []
    for path in sorted(src.glob("*.tar.gz")):
        if path.name in seen:
            continue
        try:
            kind = apply_one(path, root)
            with done_p.open("a", encoding="utf-8") as f:
                f.write("%s\t%s\n" % (path.name, kind))
            applied.append((NAME_RE.match(path.name).group(2), kind))
        except (Reject, tarfile.TarError, UnicodeDecodeError, ValueError, KeyError, OSError) as e:
            reason = re.sub(r"\s+", " ", "%s: %s" % (type(e).__name__, e))[:300]
            with rej_p.open("a", encoding="utf-8") as f:
                f.write("%s\t%s\n" % (path.name, reason))
            rejected.append(path.name)
            print("::error::rejected %s: %s" % (path.name, reason), file=sys.stderr)
    print("changed=%s" % ("true" if applied or rejected else "false"))
    msg = "autopublish: " + ", ".join("%s (%s)" % a for a in applied) if applied else "autopublish: record rejected bundle"
    print("message=%s" % msg)
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
