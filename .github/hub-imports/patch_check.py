#!/usr/bin/env python3
"""How far the page's per-minor reading is from a reading of every release (patches included).

usage: python3 -I patch_check.py hub_pypi.json data.json [cache dir] > patch_check.json
hub_pypi.json is https://pypi.org/pypi/huggingface-hub/json. Every final, non-yanked release is read from its wheel on PyPI
(three files, parsed with ast; nothing is installed or run). The rules for what counts as a name are the ones in names_hist.py
(copied below). For every name, the releases that have it are compared with what data.json implies: a name is taken to be in
every release of a minor (all its patches) if data.json has it at the first release of that minor.
Written 2026-12-05 after is_offline_mode turned out to be in 1.2.1 (a patch) while the page said "from 1.3.0".
"""
import ast, io, json, os, re, sys, urllib.request, zipfile

P, D = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
CACHE = sys.argv[3] if len(sys.argv) > 3 else None
ver = lambda v: tuple(int(x) for x in v.split("."))


# ---- copied from names_hist.py (same rules) ----
def strs(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return []


def submod_attrs(tree):
    cands = []
    for n in tree.body:
        tg = n.targets[0] if isinstance(n, ast.Assign) and len(n.targets) == 1 else n.target if isinstance(n, ast.AnnAssign) else None
        if isinstance(tg, ast.Name) and tg.id == "_SUBMOD_ATTRS":
            cands.append(n.value)
        v = getattr(n, "value", None)
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "_attach":
            cands += [k.value for k in v.keywords if k.arg == "submod_attrs" and isinstance(k.value, ast.Dict)]
    for value in cands:
        out = {}
        for k, v in zip(value.keys, value.values):
            for a in strs(v):
                out.setdefault(a, k.value)
        return out
    return None


def eager(tree):
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.level >= 1:
            for a in n.names:
                if a.name != "*":
                    out.setdefault(a.asname or a.name, n.module or "")
    return out


def bound(tree):
    out = set()

    def targets(t):
        if isinstance(t, ast.Name):
            out.add(t.id)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for e in t.elts:
                targets(e)

    def walk(body):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out.add(n.name)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    if a.name != "*":
                        out.add((a.asname or a.name).split(".")[0])
            elif isinstance(n, ast.Assign):
                for t in n.targets:
                    targets(t)
            elif isinstance(n, (ast.AnnAssign, ast.AugAssign)):
                targets(n.target)
            elif isinstance(n, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == "TYPE_CHECKING":
                    continue
                for part in ("body", "orelse", "finalbody"):
                    walk(getattr(n, part, []))
                for h in getattr(n, "handlers", []):
                    walk(h.body)
    walk(tree.body)
    return out


def getattr_specials(tree):
    special = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name in ("__getattr__", "__getattribute__"):
            for c in ast.walk(fn):
                if isinstance(c, ast.Compare) and isinstance(c.left, ast.Name) and c.left.id == "name":
                    for comp in c.comparators:
                        special |= set(strs(comp))
    return special
# ---- end of copy ----


def wheel(v):
    f = min((f for f in P["releases"][v] if f["filename"].endswith(".whl") and not f.get("yanked")), key=lambda f: f["size"])
    path = os.path.join(CACHE, f["filename"]) if CACHE else None
    if path and os.path.exists(path):
        return open(path, "rb").read()
    data = urllib.request.urlopen(f["url"], timeout=120).read()
    if path:
        open(path, "wb").write(data)
    return data


def names(v):
    z = zipfile.ZipFile(io.BytesIO(wheel(v)))
    files = set(z.namelist())
    rd = lambda p: z.read(p).decode("utf-8") if p in files else None
    out = {"top": set(), "utils": None, "errors": None}
    tree = ast.parse(rd("huggingface_hub/__init__.py"))
    lazy = submod_attrs(tree)
    out["top"] = set(lazy if lazy is not None else eager(tree))
    s = rd("huggingface_hub/utils/__init__.py")
    if s is not None:
        tree = ast.parse(s)
        n = bound(tree)
        sm = submod_attrs(tree)
        if sm is not None:
            n |= set(sm)
            for x in tree.body:
                if isinstance(x, ast.Assign) and isinstance(x.targets[0], ast.Name) and x.targets[0].id == "_SUBMODULES":
                    n |= set(strs(x.value)) | ({e for e in strs(x.value.args[0])} if isinstance(x.value, ast.Call) and x.value.args else set())
        n |= getattr_specials(tree) & {"httpx", "tqdm"}
        out["utils"] = n
    s = rd("huggingface_hub/errors.py")
    if s is not None:
        out["errors"] = bound(ast.parse(s))
    return out


finals = sorted((v for v in P["releases"] if re.fullmatch(r"\d+\.\d+\.\d+", v) and any(
    f["filename"].endswith(".whl") and not f.get("yanked") for f in P["releases"][v])), key=ver)
R = D["releases"]                       # [first of minor, date, last patch read for that minor]
first_of = {ver(r[0])[:2]: i for i, r in enumerate(R)}
dates = {v: min(f["upload_time"][:10] for f in P["releases"][v]) for v in finals}
finals = [v for v in finals if ver(v) <= ver(D["latest"])]
seen = {v: names(v) for v in finals}
print("read %d releases" % len(finals), file=sys.stderr)


def page_has(kind, name, v):
    """What data.json implies for release v: the value at the first release of v's minor."""
    i = first_of.get(ver(v)[:2])
    if i is None:
        return None
    d = D[kind].get(name)
    if d is None:
        return False
    r = d[1:] if kind == "top" else d
    for a, b in zip(r[0::2], r[1::2]):
        if a <= i and (b == 0 or i < b):
            return True
    return False


diffs = []
for kind in ("top", "utils", "errors"):
    allnames = set(D[kind]) | {n for v in finals for n in (seen[v][kind] or ())}
    for n in sorted(allnames):
        wrong = []
        for v in finals:
            truth = n in (seen[v][kind] or ())
            claim = page_has(kind, n, v)
            if seen[v][kind] is None and kind != "top":
                continue                                   # module not there yet; the page starts at *_since
            if claim is not None and truth != claim:
                wrong.append([v, dates[v], truth])
        if wrong:
            diffs.append({"kind": kind, "name": n, "releases": wrong})
json.dump({"releases_read": len(finals), "minors": len(R), "names_with_differences": len(diffs),
           "by_kind": {k: sum(1 for d in diffs if d["kind"] == k) for k in ("top", "utils", "errors")},
           "diffs": diffs}, sys.stdout, indent=1)
