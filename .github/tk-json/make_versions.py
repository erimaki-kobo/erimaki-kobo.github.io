"""List every final tokenizers release from 0.8.0 (the first with tokenizer.json) from PyPI.

usage: python3 -I make_versions.py > versions.txt        lines: <version> <upload date> <python to run it on> <yanked|->
"""
import json
import re
import urllib.request

d = json.load(urllib.request.urlopen("https://pypi.org/pypi/tokenizers/json", timeout=60))
rs = d["releases"]


def key(v):
    return tuple(int(x) for x in v.split("."))


fin = sorted((v for v in rs if re.fullmatch(r"\d+\.\d+\.\d+", v) and rs[v] and key(v) >= (0, 8, 0)), key=key)
for v in fin:
    # wheels: cp38 up to 0.20.3, abi3 (cp39+, later cp310+) after
    print(v, min(f["upload_time"] for f in rs[v])[:10], "3.8" if key(v) <= (0, 20, 3) else "3.12", "yanked" if all(f.get("yanked") for f in rs[v]) else "-")
