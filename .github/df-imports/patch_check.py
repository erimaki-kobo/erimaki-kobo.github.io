#!/usr/bin/env python3
"""Which names differ between a patch release and the first release of its minor version, read from PyPI files.

usage: python3 -I patch_check.py <pypi.json> <names_hist.py> <import root, e.g. openai or llama_index/core> <cache dir>
                                 [--min X.Y.Z] [--below X.Y.Z] [--upto X.Y.Z] [--dist wheel|sdist] [--data <lib>.json]
                                 [--post <script> ...] [--range] [--wheel-match <text in the file name>]
                                 > patch_check.json

<pypi.json> is https://pypi.org/pypi/<name>/json. Every final, non-yanked release in the range is fetched once from PyPI
(the smallest py3 wheel, or the sdist with --dist sdist or when there is no wheel); only the .py files under the import
root are kept (as text, in <cache dir>/<version>.json.gz). Nothing is installed, imported or run.
The page's own names_hist.py does the reading, unchanged: it is run once per minor version on every release of that minor,
with a stand-in for its `fetch` module that hands it the files from PyPI instead of a git checkout. So the rules for what
counts as a name are exactly the page's. Each patch release is then compared with the first release of its minor (both
read the same way), per module and per name.
--post runs a later step of the page on the result, unchanged, in order (each is called as `<script> repo <json> <root>` and
must print the updated json): the steps that add names served by a module's __getattr__ or created in a loop. A step that
reads files with `git show <tag>:<path>` gets them from the same PyPI files (the call is answered here, no git is run).
With --data (the page's <lib>.json), the first release of every minor, read from PyPI, is also compared with what the
page has for that minor ("first_vs_page": top-level names and all module-and-name pairs that differ; differences between
the PyPI files and the git tag the page read show up there).
Output: {"releases_read", "minors", "skipped": [[minor, reason]], "diffs": [{"mod", "name" (null = the module itself),
"releases": [[version, date, has]]}], "by_mod": {...}}.
Written 2026-12-05 (after huggingface_hub's is_offline_mode turned out to be in a patch release that the page skipped).
"""
import ast, contextlib, gzip, hashlib, io, json, os, re, runpy, subprocess, sys, tarfile, tempfile, types, urllib.request, zipfile

a = sys.argv[1:]
POST = []
while "--post" in a:                     # a later step of the page that adds names (getattr_hist.py, proxy_hist.py, ...)
    i = a.index("--post")
    POST.append(os.path.abspath(a[i + 1]))
    del a[i:i + 2]
opt = {}
RANGE = "--range" in a                  # read the .py files of a wheel by HTTP range requests (big wheels: gradio)
if RANGE:
    a.remove("--range")
for k in ("--min", "--below", "--upto", "--dist", "--data", "--wheel-match"):
    if k in a:
        i = a.index(k)
        opt[k] = a[i + 1]
        del a[i:i + 2]
PYPI, NH, ROOT, CACHE = json.load(open(a[0])), os.path.abspath(a[1]), a[2].strip("/"), a[3]
os.makedirs(CACHE, exist_ok=True)
DATA = json.load(open(opt["--data"])) if "--data" in opt else None
NAMES = None
if DATA is not None and "names" not in DATA and "files" in DATA:     # diffusers: the module names are in separate files
    NAMES = {"": DATA["top"]}
    for _k, _f in DATA["files"].items():
        if _k != "where":
            NAMES.update(json.load(open(os.path.join(os.path.dirname(os.path.abspath(opt["--data"])), _f))))
ver = lambda v: tuple(int(x) for x in v.split("."))


def ok(v):
    if not re.fullmatch(r"\d+\.\d+(\.\d+)?", v):          # pydantic has two-part versions (2.0)
        return False
    fs = PYPI["releases"][v]
    if not fs or all(f.get("yanked") for f in fs):
        return False
    if "--min" in opt and ver(v) < ver(opt["--min"]):
        return False
    if "--below" in opt and ver(v) >= ver(opt["--below"]):
        return False
    if "--upto" in opt and ver(v) > ver(opt["--upto"]):
        return False
    return True


finals = sorted((v for v in PYPI["releases"] if ok(v)), key=ver)
dates = {v: min(f["upload_time_iso_8601"] for f in PYPI["releases"][v])[:10] for v in finals}


class Remote(io.RawIOBase):
    """A file on PyPI read with HTTP range requests (as in ../gradio-imports/early_repo.py)."""
    def __init__(self, url):
        self.url, self.pos = url, 0
        self.size = int(urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60).headers["Content-Length"])

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def readinto(self, buf):
        n = len(buf)
        if n == 0 or self.pos >= self.size:
            return 0
        end = min(self.size, self.pos + n) - 1
        b = urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": "bytes=%d-%d" % (self.pos, end)}), timeout=120).read()
        buf[:len(b)] = b
        self.pos += len(b)
        return len(b)


def has_sdist(v):
    return any(f["packagetype"] == "sdist" and not f.get("yanked") for f in PYPI["releases"][v])


def pick(v):
    """--dist sdist: the sdist, unless a release of the same minor has none; then wheels for the whole minor, so that the
    releases compared with each other are read from the same kind of file."""
    fs = [f for f in PYPI["releases"][v] if not f.get("yanked")]
    whl = [f for f in fs if f["filename"].endswith(".whl") and ("py3" in f["filename"] or "cp3" in f["filename"])
           and opt.get("--wheel-match", "") in f["filename"]]          # e.g. manylinux x86_64 for triton
    sd = [f for f in fs if f["packagetype"] == "sdist" and f["filename"].endswith((".tar.gz", ".zip"))]
    if opt.get("--dist") == "sdist" and sd and all(has_sdist(w) for w in finals if ver(w)[:2] == ver(v)[:2]):
        return min(sd, key=lambda f: f["size"])
    if whl:
        return min(whl, key=lambda f: f["size"])
    return min(sd, key=lambda f: f["size"]) if sd else None


def files_of(v):
    """{path relative to the import root: text} for release v, cached."""
    f = pick(v)
    if f is None:
        return None
    cp = os.path.join(CACHE, f["filename"] + ".json.gz")
    if os.path.exists(cp):
        return json.load(gzip.open(cp, "rt", encoding="utf-8"))
    members = {}
    if RANGE and f["filename"].endswith(".whl"):
        z = zipfile.ZipFile(io.BufferedReader(Remote(f["url"]), 1 << 20))
        out = {n[len(ROOT) + 1:]: z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.startswith(ROOT + "/") and n.endswith(".py")}
        if "__init__.py" not in out:
            return None
        json.dump(out, gzip.open(cp, "wt", encoding="utf-8"))
        return out
    data = urllib.request.urlopen(f["url"], timeout=600).read()
    if f["filename"].endswith((".whl", ".zip")):
        z = zipfile.ZipFile(io.BytesIO(data))
        for n in z.namelist():
            if n.endswith(".py"):
                members[n] = lambda n=n: z.read(n)
    else:
        t = tarfile.open(fileobj=io.BytesIO(data), mode="r:*")
        for m in t.getmembers():
            if m.isfile() and m.name.endswith(".py"):
                members[m.name] = lambda m=m: t.extractfile(m).read()
    inits = [n for n in members if n == ROOT + "/__init__.py" or n.endswith("/" + ROOT + "/__init__.py")]
    if not inits:
        return None
    pre = min(inits, key=len)[:-len("__init__.py")]
    out = {n[len(pre):]: members[n]().decode("utf-8", "replace") for n in members if n.startswith(pre)}
    del data, members
    json.dump(out, gzip.open(cp, "wt", encoding="utf-8"))
    out["__source__"] = f["filename"]
    return out


# ---- a stand-in for the page's fetch module ----
CUR = {}
stand_in = types.ModuleType("fetch")
stand_in.tags = lambda repo, pypi, every=False: (list(CUR), list(CUR))


def _load(repo, tg, root=None):
    want, text = {}, {}
    for t in tg:
        want[t] = {}
        for p, s in CUR[t].items():
            sha = hashlib.sha1(s.encode("utf-8", "surrogatepass")).hexdigest()
            want[t][p] = sha
            text[sha] = s
    return want, text


stand_in.load = _load
stand_in.git = lambda *a, **k: ""
stand_in.ver = lambda t: tuple(int(x) for x in t.split("==")[-1].lstrip("v").split("."))


def fake_run(cmd, *args, **kw):
    """`git ... show <tag>:<path>` and `git ... grep -l <pattern> <tag> -- <dir>` for the post steps, answered from the
    PyPI files of that release (fb_fix.py of ../tv-imports uses grep)."""
    if cmd[0] == "git" and "grep" in cmd and "-l" in cmd:
        i = cmd.index("-l")
        pat, tag, top = cmd[i + 1], cmd[i + 2], cmd[cmd.index("--") + 1]
        v = tag if tag in CUR else tag.lstrip("v")
        assert top == ROOT.split("/")[-1], top
        hits = ["%s:%s/%s" % (tag, top, p) for p, t in sorted(CUR.get(v, {}).items()) if re.search(pat, t)]
        out = "".join(h + "\n" for h in hits)
        return subprocess.CompletedProcess(cmd, 0 if hits else 1, out if kw.get("text") else out.encode(), "")
    assert cmd[0] == "git" and "show" in cmd, cmd
    tag, path = cmd[cmd.index("show") + 1].split(":", 1)
    v = tag if tag in CUR else tag.lstrip("v")
    rel = path.split(ROOT + "/", 1)[1] if (ROOT + "/") in path else None
    s = CUR.get(v, {}).get(rel) if rel is not None else None
    out = s if kw.get("text") or kw.get("universal_newlines") else (s or "").encode()
    return subprocess.CompletedProcess(cmd, 0 if s is not None else 128, out if s is not None else ("" if kw.get("text") else b""), "")


def run_script(path, argv):
    buf, err = io.StringIO(), io.StringIO()
    old_argv, old_run, old_cwd = sys.argv, subprocess.run, os.getcwd()
    sys.argv, subprocess.run = [path] + argv, fake_run
    with tempfile.TemporaryDirectory() as td:
        os.chdir(td)                      # mig_hist.py writes mig.json into the working directory
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                runpy.run_path(path, run_name="__main__")
        finally:
            sys.argv, subprocess.run = old_argv, old_run
            os.chdir(old_cwd)
    return buf.getvalue()


def read_minor(vs):
    """Run the page's names_hist.py on the releases vs; returns {version: {module: set(names)}}."""
    CUR.clear()
    for v in vs:
        fs = files_of(v)
        if fs is None:
            continue
        fs.pop("__source__", None)
        CUR[v] = fs
    if len(CUR) < (1 if DATA else 2):
        return None
    sys.modules["fetch"] = stand_in
    out = run_script(NH, ["repo", os.path.abspath(a[0]), ROOT, "--every-release"])
    for step in POST:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            tf.write(out)
        try:
            out = run_script(step, ["repo", tf.name, ROOT])
        finally:
            os.unlink(tf.name)
    res = json.loads(out)
    return {t: {m: set(ns) for m, ns in res["mods"][t].items()} for t in res["mods"]}


FIRST = {"releases": 0, "top": [], "pairs": 0, "examples": []}


def page_vs_first(v, base):
    R = DATA["releases"]
    ix = [i for i, r in enumerate(R) if r[0] == v]
    if not ix:
        return
    i, T = ix[0], DATA["ranges"]
    has = lambda ri: any(x <= i and (y == 0 or i < y) for x, y in zip(T[ri][0::2], T[ri][1::2]))
    page = {m: {n for n, ri in ns.items() if has(ri)} for m, ns in (NAMES or DATA["names"]).items()}
    page = {m: ns for m, ns in page.items() if m == "" or has(DATA["mods"][m])}
    FIRST["releases"] += 1
    for m in set(page) | set(base):
        d = page.get(m, set()) ^ base.get(m, set())
        FIRST["pairs"] += len(d)
        if m == "":
            FIRST["top"] += [[v, n, n in base[m]] for n in sorted(d)]
        if d and len(FIRST["examples"]) < 40:
            FIRST["examples"].append([v, m, sorted(d)[:5]])


groups = {}
for v in finals:
    groups.setdefault(ver(v)[:2], []).append(v)
diffs, skipped, read, BASES = {}, [], 0, {}
for mi, vs in sorted(groups.items()):
    if len(vs) < 2 and not DATA:
        read += 1
        continue
    try:
        got = read_minor(vs)
    except BaseException as ex:          # SystemExit from an assert in names_hist, SyntaxError in old code, ...
        skipped.append(["%d.%d" % mi, "%s: %s" % (type(ex).__name__, str(ex)[:200])])
        print("skip %d.%d: %s" % (mi + (skipped[-1][1],)), file=sys.stderr)
        continue
    if got is None:
        skipped.append(["%d.%d" % mi, "fewer than two releases readable"])
        continue
    read += len(got)
    have = [v for v in vs if v in got]
    f = have[0]
    # the release the page read for this minor, if it is not the first on PyPI (trl 0.9.2 has no git tag: 0.9.3)
    if DATA:
        on_page = [r[0] for r in DATA["releases"] if r[0] in have]
        if on_page and on_page[0] != f:
            f = on_page[0]
            skipped.append(["%d.%d" % mi, "compared with %s, the release the page read for this minor" % f])
    if f != vs[0] and not (DATA and f in [r[0] for r in DATA["releases"]]):
        skipped.append(["%d.%d" % mi, "first release %s not readable; compared with %s" % (vs[0], f)])
    base = got[f]
    if DATA:
        page_vs_first(f, base)
    BASES[f] = base
    if DATA:                              # every release the page read (timm and others read more than one per minor)
        BASES.update({v: got[v] for v in have if v in [r[0] for r in DATA["releases"]]})
    for v in [x for x in have if x != f]:
        cur = got[v]
        if DATA:
            # compare with the release whose data the lookup answers for v (the page's release at or below v): for a
            # release before the one the page read in its minor (trl 0.9.2, read at 0.9.3) that is the previous minor
            ref = [r[0] for r in DATA["releases"] if ver(r[0]) <= ver(v)]
            ref = ref[-1] if ref else None
            if ref is None or ref == v:          # v is itself a release the page read (the newest, for example)
                continue
            if ref != f:
                if ref not in BASES:
                    skipped.append(["%d.%d" % mi, "%s: the release the page uses for it (%s) was not read" % (v, ref)])
                    continue
                base_v = BASES[ref]
            else:
                base_v = base
        else:
            base_v = base
        for m in set(base_v) | set(cur):
            if (m in base_v) != (m in cur):
                diffs.setdefault((m, None), []).append([v, dates[v], m in cur])
                for n in (cur if m in cur else base_v)[m]:          # every name of a module that comes or goes
                    diffs.setdefault((m, n), []).append([v, dates[v], m in cur])
                continue
            for n in base_v[m] ^ cur[m]:
                diffs.setdefault((m, n), []).append([v, dates[v], n in cur[m]])
    print("%d.%d: %d releases, %d differences so far" % (mi + (len(have), len(diffs))), file=sys.stderr)

out = [{"mod": m, "name": n, "releases": sorted(r, key=lambda x: ver(x[0]))} for (m, n), r in sorted(diffs.items(), key=lambda kv: (kv[0][0], kv[0][1] or ""))]
by_mod = {}
for d in out:
    by_mod[d["mod"]] = by_mod.get(d["mod"], 0) + 1
json.dump({"first_vs_page": FIRST if DATA else None, "releases_read": read, "releases_in_range": len(finals), "minors": len(groups), "skipped": skipped,
           "names_with_differences": len(out), "top_level": sum(1 for d in out if d["mod"] == "" and d["name"]),
           "by_mod": dict(sorted(by_mod.items(), key=lambda kv: -kv[1])), "diffs": out}, sys.stdout, indent=0)
