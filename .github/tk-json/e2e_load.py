"""Run inside one tokenizers release: load every *.json of a directory with Tokenizer.from_file and encode the strings.

usage: python -I e2e_load.py <dir with a tokenizers release> <files dir> <out.json>
"""
import glob
import json
import os
import sys

sys.path.insert(0, sys.argv[1])
from tokenizers import Tokenizer  # noqa: E402

out = {}
for p in sorted(glob.glob(sys.argv[2] + "/*.json")):
    if p.endswith(".truth.json"):
        continue
    name = os.path.basename(p)[:-5]
    texts = json.load(open(sys.argv[2] + "/" + name.split("@")[0] + ".truth.json"))["texts"]
    try:
        tok = Tokenizer.from_file(p)
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        out[name] = {"error": "%s: %s" % (type(e).__name__, e)}
        continue
    r = {"ids": [], "decoded": []}
    for t in texts:
        try:
            ids = tok.encode(t).ids
            r["ids"].append(ids)
            r["decoded"].append(tok.decode(ids))
        except BaseException as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            r["ids"].append("error: %s" % e)
            r["decoded"].append(None)
    out[name] = r
json.dump(out, open(sys.argv[3], "w"), ensure_ascii=True)
