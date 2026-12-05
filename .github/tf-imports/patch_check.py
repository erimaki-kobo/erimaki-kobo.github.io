#!/usr/bin/env python3
"""How far the page's per-minor reading is from a reading of every release (patch releases included).

usage: python3 -I patch_check.py pypi.json names_hist.py data.json <cache dir> > patch_check.json
pypi.json is https://pypi.org/pypi/transformers/json. Every final, non-yanked release from 2.0.0 to data.json's "latest" is
fetched once from PyPI (the smallest py3 wheel; the sdist where there is none) and read by this directory's names_hist.py,
unchanged, one release at a time: its git calls (tag, ls-tree, cat-file, fetch) are answered from the files of the PyPI
archive, so the rules for what counts as a name are exactly the page's. Nothing is installed, imported or run; no git.
To keep the cache small, files under models/ are kept only as their first top-level `__all__ = [...]` statement, which is
all names_hist.py reads from them (dunder_all).
Each patch release is compared with the first release of its minor (both read this way) for the top level, utils and
file_utils. A difference is listed when it also differs from what data.json says for that release (what the lookup
answers), so differences between the PyPI archive and the git tag the page read are left out.
Output: {"releases_read", "first_vs_page": per minor, the names where the PyPI reading of the first release differs from
data.json, "diffs": [{"kind", "name", "releases": [[version, date, has]]}]}.
The alias rules of 5.x (XTokenizerFast -> XTokenizer, ...) are not compared release by release.
Written 2026-12-05.
"""
import ast, contextlib, gzip, hashlib, io, json, os, re, runpy, subprocess, sys, tarfile, tempfile, urllib.request, zipfile

P, NH, D, CACHE = json.load(open(sys.argv[1])), os.path.abspath(sys.argv[2]), json.load(open(sys.argv[3])), sys.argv[4]
os.makedirs(CACHE, exist_ok=True)
ver = lambda v: tuple(int(x) for x in v.split("."))
KEEP = ("__init__.py", "utils/__init__.py", "file_utils.py", "utils/import_utils.py", "convert_slow_tokenizer.py")


def ok(v):
    fs = P["releases"][v]
    return re.fullmatch(r"\d+\.\d+\.\d+", v) and fs and not all(f.get("yanked") for f in fs) and (2, 0, 0) <= ver(v) <= ver(D["latest"])


finals = sorted((v for v in P["releases"] if ok(v)), key=ver)
dates = {v: min(f["upload_time_iso_8601"] for f in P["releases"][v])[:10] for v in finals}


def first_all(text):
    """The source of the first top-level `__all__ = ...` statement, or "" (what names_hist.dunder_all reads)."""
    if "__all__" not in text:
        return ""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text                       # keep it whole: names_hist.py would fail on it the same way
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets):
            return ast.get_source_segment(text, n)
    return ""


def files_of(v):
    fs = [f for f in P["releases"][v] if not f.get("yanked")]
    whl = [f for f in fs if f["filename"].endswith(".whl")]
    f = min(whl or [x for x in fs if x["packagetype"] == "sdist"], key=lambda f: f["size"])
    cp = os.path.join(CACHE, f["filename"] + ".json.gz")
    if os.path.exists(cp):
        return json.load(gzip.open(cp, "rt", encoding="utf-8"))
    data = urllib.request.urlopen(f["url"], timeout=600).read()
    members = {}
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
    pre = min((n for n in members if n == "transformers/__init__.py" or n.endswith("/transformers/__init__.py")), key=len)[:-len("__init__.py")]
    out = {}
    for n in members:
        if not n.startswith(pre):
            continue
        rel = n[len(pre):]
        if rel in KEEP:
            out[rel] = members[n]().decode("utf-8", "replace")
        elif rel.startswith("models/"):
            out[rel] = first_all(members[n]().decode("utf-8", "replace"))
    json.dump(out, gzip.open(cp, "wt", encoding="utf-8"))
    return out


# ---- answers to names_hist.py's git calls, from the files of one release ----
CUR = {"tag": None, "files": {}, "sha": {}}


def fake_run(cmd, *a, **kw):
    assert cmd[0] == "git" and cmd[1] == "-C", cmd
    args = cmd[3:]
    if args and args[0] == "-c":          # -c fetch.negotiationAlgorithm=noop
        args = args[2:]
    text = kw.get("text")
    out = ""
    if args[0] == "tag":
        out = CUR["tag"] + "\n"
    elif args[0] == "ls-tree":
        paths = args[args.index("--") + 1:]
        rec = "-r" in args
        lines = []
        if not rec:                       # root(): does src/transformers exist at this tag
            lines = ["040000 tree 0\tsrc/transformers"] if "src/transformers" in paths else []
        else:
            for p, s in sorted(CUR["files"].items()):
                full = "src/transformers/" + p
                if any(full == q or full.startswith(q.rstrip("/") + "/") for q in paths):
                    lines.append("100644 blob %s\t%s" % (CUR["sha"][p], full))
        out = "\n".join(lines) + ("\n" if lines else "")
    elif args[0] == "cat-file" and "--batch-all-objects" in args:
        out = "".join("%s blob\n" % s for s in CUR["sha"].values())
    elif args[0] == "fetch":
        out = ""
    elif args[0] == "cat-file" and "--batch" in args:
        by = {CUR["sha"][p]: t for p, t in CUR["files"].items()}
        buf = b""
        for s in kw["input"].decode().split():
            b = by[s].encode("utf-8")
            buf += ("%s blob %d\n" % (s, len(b))).encode() + b + b"\n"
        return subprocess.CompletedProcess(cmd, 0, buf, b"")
    else:
        raise AssertionError(cmd)
    return subprocess.CompletedProcess(cmd, 0, out if text else out.encode(), "" if text else b"")


tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
json.dump({"dates": dates, "yanked": []}, tmp)
tmp.close()


def read(v):
    files = files_of(v)
    CUR["tag"], CUR["files"] = "v" + v, files
    CUR["sha"] = {p: hashlib.sha1(t.encode("utf-8", "surrogatepass")).hexdigest() for p, t in files.items()}
    buf = io.StringIO()
    old = sys.argv, subprocess.run
    sys.argv, subprocess.run = [NH, "repo", tmp.name], fake_run
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            runpy.run_path(NH, run_name="__main__")
    finally:
        sys.argv, subprocess.run = old
    res = json.loads(buf.getvalue())
    t = "v" + v
    return {"top": set(res["top"][t]["names"]), "utils": set(res["utils"][t]) if t in res["utils"] else None,
            "file_utils": set(res["file_utils"][t]) if t in res["file_utils"] else None}


R = D["releases"]


def at(v):
    i = -1
    for k, r in enumerate(R):
        if ver(r[0]) <= ver(v):
            i = k
    return i


def page_has(kind, name, i):
    d = D[kind].get(name)
    if d is None:
        return False
    r = d[1:] if kind == "top" else d
    return any(a <= i and (b == 0 or i < b) for a, b in zip(r[0::2], r[1::2]))


groups = {}
for v in finals:
    groups.setdefault(ver(v)[:2], []).append(v)
diffs, first_vs_page, n = {}, [], 0
for mi, vs in sorted(groups.items()):
    got = {v: read(v) for v in vs}
    n += len(vs)
    f = vs[0]
    i = at(f)
    if i >= 0 and R[i][0] == f:
        for kind in ("top", "utils", "file_utils"):
            if got[f][kind] is None:
                continue
            page = {x for x in D[kind] if page_has(kind, x, i)}
            d = sorted(page ^ got[f][kind])
            if d:
                first_vs_page.append([f, kind, len(d), d[:8]])
    for v in vs[1:]:
        for kind in ("top", "utils", "file_utils"):
            a, b = got[f][kind], got[v][kind]
            if a is None or b is None:
                continue
            for x in a ^ b:
                has = x in b
                if has != page_has(kind, x, at(v)):
                    diffs.setdefault((kind, x), []).append([v, dates[v], has])
    print("%d.%d: %d releases, %d differences" % (mi + (len(vs), len(diffs))), file=sys.stderr)
os.unlink(tmp.name)
out = [{"kind": k, "name": x, "releases": sorted(r, key=lambda y: ver(y[0]))} for (k, x), r in sorted(diffs.items())]
json.dump({"releases_read": n, "minors": len(groups), "names_with_differences": len(out),
           "by_kind": {k: sum(1 for d in out if d["kind"] == k) for k in ("top", "utils", "file_utils")},
           "first_vs_page": first_vs_page, "diffs": out}, sys.stdout, indent=1)
