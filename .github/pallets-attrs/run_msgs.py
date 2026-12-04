"""usage: python3 -I run_msgs.py <pypi dir> [probes dir]     (run in the work directory after run_probes.py dir and get; writes probes/msg_<dist>_<v>.json)
For each release: the names it has and the next release (in version order) does not; msg_probe.py reads their deprecation text from this release."""
import json, sys
from pathlib import Path
from packaging.version import Version
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

PD = sys.argv[2] if len(sys.argv) > 2 else "probes"
MSG = str(Path(__file__).resolve().parent / "msg_probe.py")
for dist in ["flask", "werkzeug", "jinja2", "markupsafe", "itsdangerous"]:
    VS = sorted((p.name[len("get_%s_" % dist):-5] for p in Path(PD).glob("get_%s_*.json" % dist)), key=Version)
    G = {v: json.load(open(PD + "/get_%s_%s.json" % (dist, v))) for v in VS}
    for a, b in zip(VS, VS[1:]):
        want = {}
        for k, x in G[a]["get"].items():
            if not x or "!" in x:
                continue
            y = G[b]["get"].get(k)
            if y and "!" in y:
                continue
            gone = [n for n, st in x.items() if st != "g" and (y is None or y.get(n, "g") == "g")]
            if gone:
                want[k] = gone
        out = Path(PD + "/msg_%s_%s.json" % (dist, a))
        if not want:
            out.write_text("{}")
            continue
        Path("want.json").write_text(json.dumps(want))
        o, e, rc = lib.run(MSG, G[a]["pins"], "39", [dist, "want.json"], timeout=300)
        try:
            json.loads(o)
        except Exception:
            sys.exit("msg_probe failed for %s %s\n%s" % (dist, a, e[-800:]))
        out.write_text(o)
        print(dist, a, "->", b, sum(len(x) for x in want.values()), "names,", sum(len(x) for x in json.loads(o).values()), "with text", file=sys.stderr)
