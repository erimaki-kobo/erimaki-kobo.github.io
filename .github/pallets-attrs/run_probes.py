"""usage: python3 -I run_probes.py <pypi dir> dir|get [probes dir]      (run in the work directory; results in probes/)
For every release of the five packages from the floor versions: resolve `dist==V` as of the day after its release (uv --exclude-newer), install those
versions for Python 3.9, and run probe.py. `dir` first for all; then `get` for the union of names (names_<dist>.json is written by this script).
Finished releases are skipped, so the run can be restarted."""
import datetime, json, sys
from pathlib import Path
from packaging.version import Version
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

pypi, mode = Path(sys.argv[1]), sys.argv[2]
PD = sys.argv[3] if len(sys.argv) > 3 else "probes"
FLOOR = {"flask": "0.12", "werkzeug": "0.14", "jinja2": "2.10", "markupsafe": "1.0", "itsdangerous": "0.24"}
PROBE = str(Path(__file__).resolve().parent / "probe.py")
Path(PD).mkdir(exist_ok=True)
for dist, floor in FLOOR.items():
    rel = json.load(open(pypi / ("pypi_%s.json" % dist)))["releases"]
    VS = sorted((v for v, fs in rel.items() if fs and not Version(v).is_prerelease and Version(v) >= Version(floor)), key=Version)
    if mode == "get":
        union = {}
        for v in VS:
            d = json.load(open(PD + "/dir_%s_%s.json" % (dist, v)))
            for m, x in d["modules"].items():
                union.setdefault(m, set()).update(x["names"])
                if "." in m:   # the module itself, as a name of its parent
                    union.setdefault(m.rsplit(".", 1)[0], set()).add(m.rsplit(".", 1)[1])
            for c, mem in d["classes"].items():
                union.setdefault(c, set()).update(mem)
        Path("names_%s.json" % dist).write_text(json.dumps({k: sorted(x) for k, x in sorted(union.items())}))
    for v in VS:
        out = Path(PD + "/%s_%s_%s.json" % (mode, dist, v))
        if out.exists():
            continue
        day = min(f["upload_time"] for f in rel[v])[:10]
        pins = err = None
        for plus in (1, 3, 10):
            pins, err = lib.resolve(["%s==%s" % (dist, v)], "39", (datetime.date.fromisoformat(day) + datetime.timedelta(days=plus)).isoformat())
            if pins:
                break
        assert pins, (dist, v, err)
        o, e, rc = lib.run(PROBE, pins, "39", [dist, mode] + (["names_%s.json" % dist] if mode == "get" else []), timeout=300)
        try:
            d = json.loads(o)
        except Exception:
            sys.exit("probe failed for %s %s: rc %s\n%s\n%s" % (dist, v, rc, o[-300:], e[-800:]))
        assert "fatal" not in d, (dist, v, d)
        d["pins"], d["released"] = pins, day
        out.write_text(json.dumps(d))
        print(mode, dist, v, d.get("version"), pins, file=sys.stderr, flush=True)
