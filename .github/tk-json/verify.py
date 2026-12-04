"""An independent reading of the probe results for test_page.js: what every release did with every form.

usage: python3 -I verify.py <work dir> > expected.json
{"versions": [...], "bases": [distinct base files], "base_of": {version: index}, "cands": [{"id", "section", "form", "kind", "label", "res": [per version: "ok" | "type" | [message]]}]}
"""
import json
import sys

W = sys.argv[1]
VS = [l.split()[0] for l in open(W + "/versions.txt") if l.strip()]
C = json.load(open(W + "/candidates.json", encoding="utf-8"))
bases, base_of = [], {}
for v in VS:
    b = json.load(open("%s/saved/%s.json" % (W, v), encoding="utf-8"))["base"]
    if b not in bases:
        bases.append(b)
    base_of[v] = bases.index(b)
L = {v: json.load(open("%s/loaded/%s.json" % (W, v), encoding="utf-8")) for v in VS}
out = []
for c in C:
    res = []
    for v in VS:
        r = L[v][str(c["id"])]
        if r["ok"]:
            res.append("type" if any(p.split(".")[-1] == "type" for p in r["changed"]) else "ok")
        else:
            res.append([r["err"], bool(r.get("abort"))])
    out.append({"id": c["id"], "section": c["section"], "form": c["form"], "kind": c["kind"], "label": c.get("label") or c["recipes"][0], "res": res})
json.dump({"versions": VS, "bases": bases, "base_of": base_of, "cands": out}, sys.stdout, ensure_ascii=False)
