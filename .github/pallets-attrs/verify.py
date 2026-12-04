"""usage: python3 -I verify.py <data dir> > expected.json
An independent reading of the raw probe files (no code shared with build_page.py): for every (distribution, module or class, name), the release
that removed it for good (or null) and the first release that has it. test_page.js compares the page's lookup with this for every name."""
import json, re, sys
from pathlib import Path
DD = Path(sys.argv[1])
out = {}
for dist in ["flask", "werkzeug", "jinja2", "markupsafe", "itsdangerous"]:
    files = {p.name[len("get_" + dist + "_"):-len(".json")]: p for p in (DD / "probes").glob("get_" + dist + "_*.json")}
    order = sorted(files, key=lambda v: [int(x) for x in re.findall(r"\d+", v)])
    data = [json.load(open(files[v]))["get"] for v in order]
    for k in data[-1]:
        names = set()
        for g in data:
            if g[k] is not None:
                names.update(n for n in g[k] if n != "!")
        for n in names:
            has = []
            for g in data:
                x = g[k]
                has.append(None if (x is not None and ("!" in x or x[n] == "d")) else bool(x is not None and x[n] != "g"))
            removed = None
            for i in range(len(has) - 1, 0, -1):   # walk back from the latest release
                if has[i] is False and has[i - 1] is True:
                    removed = order[i]
                    break
            if has[-1] is not False:
                removed = None
            first = next((order[i] for i, h in enumerate(has) if h), None)
            out["%s|%s|%s" % (dist, k, n)] = [removed, first, has[-1]]
json.dump(out, sys.stdout)
