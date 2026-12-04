"""Read from PyPI which tokenizers versions every final transformers release allows.

usage: python3 -I fetch_pins.py <cache dir> <pins.json>      (resumable; about a minute)
pins.json: [{"version":..., "date":..., "spec": the tokenizers requirement or null, "yanked": bool}]
"""
import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

cache, out = sys.argv[1], sys.argv[2]
os.makedirs(cache, exist_ok=True)


def get(url, path):
    if not os.path.exists(path):
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read()
        open(path + ".part", "wb").write(data)
        os.replace(path + ".part", path)
    return json.load(open(path, encoding="utf-8"))


top = get("https://pypi.org/pypi/transformers/json", cache + "/transformers.json")
vs = [v for v, f in top["releases"].items() if f and re.fullmatch(r"\d+(\.\d+){1,2}", v)]
vs.sort(key=lambda v: tuple(int(x) for x in v.split(".")))


def one(v):
    d = get("https://pypi.org/pypi/transformers/%s/json" % v, "%s/transformers-%s.json" % (cache, v))
    spec = None
    for r in d["info"].get("requires_dist") or []:
        m = re.match(r"\s*tokenizers\s*(\(?[^;]*\)?)\s*(;.*)?$", r)
        if m and not (m.group(2) and "extra" in m.group(2)):
            spec = m.group(1).strip().strip("()").replace(" ", "")
            if m.group(2):
                spec += " " + m.group(2).strip()
    files = top["releases"][v]
    return {"version": v, "date": min(f["upload_time"] for f in files)[:10], "spec": spec, "yanked": all(f.get("yanked") for f in files)}


with ThreadPoolExecutor(8) as ex:
    rows = list(ex.map(one, vs))
json.dump(rows, open(out, "w"), indent=0)
print(len(rows), "transformers releases")
