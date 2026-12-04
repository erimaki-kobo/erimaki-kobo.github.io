"""usage: python3 -I requires.py > requires.json   (run in the work directory, after solve.py installed the releases under pk/39/)
The Requires-Dist lines (without extras) of every installed Flask, Jinja2 and Werkzeug release, from its METADATA."""
import json, sys
from pathlib import Path
out = {}
for dist in ("flask", "jinja2", "werkzeug"):
    for d in sorted((Path("pk") / "39" / dist).iterdir()):
        if not d.is_dir():
            continue
        meta = list(d.glob("*.dist-info/METADATA")) + list(d.glob("*.egg-info/requires.txt")) + list(d.glob("*.egg-info/PKG-INFO"))
        if not meta:
            continue
        req = [l[len("Requires-Dist:"):].strip() for l in meta[0].read_text(errors="replace").splitlines() if l.startswith("Requires-Dist:") and "extra ==" not in l]
        out["%s %s" % (dist, d.name)] = req
json.dump(out, sys.stdout, indent=0)
