"""usage: python3 -I solve.py <root: flask|flask-serve|jinja2|werkzeug> <python tag: 39|313> <pypi dir> > solve_<root>_<tag>.jsonl   (run in the work directory)
For every release of the root (flask: 0.12 and later; jinja2: 2.10 and later; werkzeug: 0.14 and later):
1. resolve `root==V` today with uv (what a bare install gives), install exactly those versions, run smoke.py;
2. while it fails and smoke.py can name the distribution to lower (see there), add `dist<the version just tried` and repeat
   (the resolver then picks the next lower release that the other requirements allow);
3. when it passes, drop every added bound that turns out not to be needed (remove it alone, re-resolve, re-run).
One JSON line per release: the steps (pins, error), the final bounds and pins, or why the search stopped."""
import json, sys
from pathlib import Path
from packaging.version import Version
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

what, tag, pypi = sys.argv[1], sys.argv[2], Path(sys.argv[3])
root = what.split("-")[0]
FLOOR = {"flask": "0.12", "jinja2": "2.10", "werkzeug": "0.14"}[root]
SMOKE = str(Path(__file__).resolve().parent / "smoke.py")
rel = json.load(open(pypi / ("pypi_%s.json" % root)))["releases"]
VS = sorted((v for v, fs in rel.items() if fs and not Version(v).is_prerelease and Version(v) >= Version(FLOOR)), key=Version)


def attempt(v, bounds):
    reqs = ["%s==%s" % (root, v)] + ["%s<%s" % (d, b) for d, b in sorted(bounds.items())]
    pins, err = lib.resolve(reqs, tag)
    if err:
        return None, {"ok": False, "stage": "resolve", "type": "ResolveError", "msg": err}
    out, serr, rc = lib.run(SMOKE, pins, tag, [what])
    try:
        return pins, json.loads(out.strip().splitlines()[-1])
    except Exception:
        return pins, {"ok": False, "stage": "install" if rc == -1 else "crash", "type": "Error", "msg": (serr or out)[-600:]}


for v in VS:
    bounds, steps, stop = {}, [], None
    for _ in range(60):
        pins, res = attempt(v, bounds)
        steps.append({"bounds": dict(bounds), "pins": pins, "res": res})
        if res["ok"]:
            break
        d = res.get("blame")
        if res["stage"] in ("resolve", "install", "crash") or not d or not pins or d not in pins:
            stop = "no distribution to lower"
            break
        bounds[d] = pins[d]
    else:
        stop = "60 steps"
    final = None
    if steps[-1]["res"]["ok"]:
        changed = True
        while changed:
            changed = False
            for d in sorted(bounds):
                trial = {k: b for k, b in bounds.items() if k != d}
                pins, res = attempt(v, trial)
                if res["ok"]:
                    bounds, changed = trial, True
                    break
        pins, res = attempt(v, bounds)
        assert res["ok"]
        final = {"bounds": bounds, "pins": pins}
    print(json.dumps({"root": what, "version": v, "python": tag, "steps": steps, "final": final, "stop": stop}), flush=True)
