"""Run inside one tokenizers release: load every candidate with Tokenizer.from_str and record what happened.

usage: python -I load_probe.py <dir with this tokenizers release> <candidates.json> <saved/<v>.json of this release> <out.jsonl>
Appends one line per candidate to out.jsonl and skips the ids already there, writing {"id": n, "begin": true} first:
0.8.x aborts the whole interpreter on some files, and run_load.py then records that candidate as "abort" and starts again.
Each candidate replaces one top-level section of this release's own empty-BPE tokenizer.json (indent=2, the way
save(pretty=True) lays the file out). Result per candidate:
  {"ok": true, "dropped": [key paths the release read but did not write back], "changed": [key paths written back with another value]}
  {"ok": false, "err": message, "at": the top-level key whose value ends at the reported line/column, or null}
"""
import copy
import json
import re
import sys

sys.path.insert(0, sys.argv[1])
from tokenizers import Tokenizer  # noqa: E402

cands = json.load(open(sys.argv[2], encoding="utf-8"))
base = json.load(open(sys.argv[3], encoding="utf-8"))["base"]
DEC = json.JSONDecoder()
WS = re.compile(r"[ \t\n\r]*")


def top_ends(text):
    """{(line, column of the last character of the value): key} for the top-level object."""
    ends = {}
    i = WS.match(text, 0).end()
    assert text[i] == "{"
    i = WS.match(text, i + 1).end()
    while text[i] != "}":
        key, i = DEC.raw_decode(text, i)
        i = WS.match(text, i).end()
        assert text[i] == ":"
        i = WS.match(text, i + 1).end()
        _, j = DEC.raw_decode(text, i)
        line = text.count("\n", 0, j) + 1
        col = len(text[text.rfind("\n", 0, j) + 1:j].encode("utf-8"))
        ends[(line, col)] = key
        i = WS.match(text, j).end()
        if text[i] == ",":
            i = WS.match(text, i + 1).end()
    return ends


def diff(a, b, path, dropped, changed):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a:
            if k not in b:
                dropped.append(path + k)
            else:
                diff(a[k], b[k], path + k + ".", dropped, changed)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and len(a) <= 64:
        for n, (x, y) in enumerate(zip(a, b)):
            diff(x, y, path + str(n) + ".", dropped, changed)
    elif a != b:
        changed.append(path.rstrip("."))


done = set()
try:
    for line in open(sys.argv[4], encoding="utf-8"):
        done.add(json.loads(line)["id"])
except FileNotFoundError:
    pass
OUT = open(sys.argv[4], "a", encoding="utf-8")


class Res(dict):
    def __setitem__(self, k, v):
        v = dict(v, id=k)
        OUT.write(json.dumps(v, ensure_ascii=False) + "\n")
        OUT.flush()


res = Res()
ok0 = Tokenizer.from_str(json.dumps(base, indent=2, ensure_ascii=False))
for c in cands:
    if c["id"] in done:
        continue
    OUT.write(json.dumps({"id": c["id"], "begin": True}) + "\n")
    OUT.flush()
    obj = copy.deepcopy(base)
    if c["section"] == "(missing)":
        del obj[c["form"]]
    else:
        obj[c["section"]] = c["form"]
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    try:
        tok = Tokenizer.from_str(text)
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        msg = "%s: %s" % (type(e).__name__, e)
        m = re.search(r"at line (\d+) column (\d+)", msg)
        at = None
        if m:
            at = top_ends(text).get((int(m.group(1)), int(m.group(2))))
            if at is None and (int(m.group(1)), int(m.group(2))) == (text.count("\n") + 1, 1):
                at = "(end of file)"
        res[c["id"]] = {"ok": False, "err": msg[:400], "at": at}
        continue
    if c["section"] == "(missing)":
        res[c["id"]] = {"ok": True, "dropped": [], "changed": []}
        continue
    try:
        back = json.loads(tok.to_str())[c["section"]]
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        res[c["id"]] = {"ok": True, "dropped": [], "changed": [], "resave_error": str(e)[:200]}
        continue
    dropped, changed = [], []
    diff(c["form"], back, "", dropped, changed)
    res[c["id"]] = {"ok": True, "dropped": dropped, "changed": changed}
