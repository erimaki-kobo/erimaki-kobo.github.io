"""Run load_probe.py in every release, restarting after an interpreter abort.

usage: python3 -I run_load.py <versions.txt> <pk dir> <saved dir> <candidates.json> <out dir>
Writes <out dir>/<v>.json = {candidate id: result}; a candidate that killed the interpreter gets {"ok": false, "abort": true, "err": last stderr line}.
Resumable (finished releases are skipped); about 10 seconds for 46 releases.
"""
import json
import os
import subprocess
import sys

vt, pk, saved, cand, out = sys.argv[1:6]
here = os.path.dirname(os.path.abspath(__file__))
n = len(json.load(open(cand, encoding="utf-8")))
os.makedirs(out, exist_ok=True)
for line in open(vt):
    v, _, py, _ = line.split()
    final = "%s/%s.json" % (out, v)
    if os.path.exists(final):
        continue
    exe = subprocess.run(["uv", "python", "find", py], capture_output=True, text=True).stdout.strip()
    part = final + "l.part"
    if os.path.exists(part):
        os.remove(part)
    aborted = {}
    for _ in range(n + 1):
        r = subprocess.run([exe, "-I", here + "/load_probe.py", "%s/%s" % (pk, v), cand, "%s/%s.json" % (saved, v), part], capture_output=True, text=True)
        if r.returncode == 0:
            break
        last = json.loads(open(part, encoding="utf-8").read().strip().split("\n")[-1])
        assert last.get("begin"), (v, last, r.stderr[-500:])
        tail = [x for x in r.stderr.strip().split("\n") if x.strip()]
        first = [x for x in tail if "panicked at" in x]
        aborted[last["id"]] = {"ok": False, "abort": True, "err": (first[0] if first else tail[-1])[:300], "returncode": r.returncode}
    else:
        sys.exit("never finished: " + v)
    res = {}
    for l in open(part, encoding="utf-8"):
        d = json.loads(l)
        if not d.get("begin"):
            res[d.pop("id")] = d
    res.update(aborted)
    assert len(res) == n, (v, len(res), n)
    json.dump(res, open(final, "w", encoding="utf-8"), ensure_ascii=False)
    os.remove(part)
    print(v, "ok", sum(x["ok"] for x in res.values()), "err", sum(not x["ok"] for x in res.values()), "abort", len(aborted))
