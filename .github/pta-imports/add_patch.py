#!/usr/bin/env python3
"""Add patch_check.py's findings to the page's <lib>.json as "patch": {"<module>:<name>": [[version, date, has], ...]}.

usage: python3 -I add_patch.py <lib>.json patch_check.json YYYY-MM-DD      (<lib>.json is rewritten in place)
"patch" maps each key to an index into "patch_lists" (the lists repeat a lot).
<module> is "" for the top level; <name> is "" for an entry about the module itself.
A patch release is listed when the PyPI reading of it differs both from the first release of its minor (read the same way)
and from what <lib>.json says for that release (the release entry at or below it, as the lookup reads it). The second test
drops differences that come only from the PyPI files differing from the git tag the page read (tests shipped in a wheel,
names the page adds in a later step).
"""
import json, os, sys
D, C, ASOF = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]
NAMES = None
if D is not None and "names" not in D and "files" in D:     # diffusers: the module names are in separate files
    NAMES = {"": D["top"]}
    for _k, _f in D["files"].items():
        if _k != "where":
            NAMES.update(json.load(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), _f))))
R, T = D["releases"], D["ranges"]
ver = lambda v: tuple(int(x) for x in v.split("."))


def at(v):
    i = -1
    for k, r in enumerate(R):
        if ver(r[0]) <= ver(v):
            i = k
    return i


def has(ri, i):
    return any(a <= i and (b == 0 or i < b) for a, b in zip(T[ri][0::2], T[ri][1::2]))


def page_has(m, n, i):
    if m and (m not in D["mods"] or not has(D["mods"][m], i)):
        return False
    if n is None:
        return True
    ri = (NAMES or D["names"]).get(m, {}).get(n)
    return ri is not None and has(ri, i)


P, dropped = {}, 0
for d in C["diffs"]:
    keep = []
    for v, date, h in d["releases"]:
        i = at(v)
        if i < 0:
            continue
        if h != page_has(d["mod"], d["name"], i):
            keep.append([v, date, h])
        else:
            dropped += 1
    if keep:
        P["%s:%s" % (d["mod"], d["name"] or "")] = keep
# many names share one list (all the names of a module that comes in a patch release): store each list once
lists, ix = [], {}
for k, v in P.items():
    t = json.dumps(v)
    if t not in ix:
        ix[t] = len(lists)
        lists.append(v)
    P[k] = ix[t]
D["patch"], D["patch_lists"], D["patch_read"], D["patch_asof"] = P, lists, C["releases_read"], ASOF
json.dump(D, open(sys.argv[1], "w"), separators=(",", ":"), sort_keys=True)
print("patch entries: %d (top level %d, modules %d); release differences dropped as matching the page: %d" % (
    len(P), sum(1 for k in P if k.startswith(":")), sum(1 for k in P if k.endswith(":")), dropped), file=sys.stderr)
