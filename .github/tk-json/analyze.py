"""Turn the probe results into the data the page embeds.

usage: python3 -I analyze.py <work dir with versions.txt, candidates.json, saved/, loaded/, behave/, pins.json> <data.json>

A component of a tokenizer.json is identified by a signature: section, type, the sorted field names, and for
booleans / null / enumerated strings the value itself (sig()). page.js computes the same string for the file a
reader loads (test_page.js checks that both agree on every probed form). Stops when two probed forms with the
same signature behave differently, or when a Sequence does not behave like its container plus its members.
"""
import json
import os
import re
import sys

W, OUT = sys.argv[1], sys.argv[2]
rows_v = [l.split() for l in open(W + "/versions.txt") if l.strip()]
VS = [r[0] for r in rows_v]
C = json.load(open(W + "/candidates.json", encoding="utf-8"))
L = {v: json.load(open("%s/loaded/%s.json" % (W, v), encoding="utf-8")) for v in VS}
S = {v: json.load(open("%s/saved/%s.json" % (W, v), encoding="utf-8")) for v in VS}
B = {v: json.load(open("%s/behave/%s.json" % (W, v), encoding="utf-8")) for v in VS}
PINS = json.load(open(W + "/pins.json"))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sigs import SEQ_KEY, sig  # noqa: E402

# ---- one status per (candidate, release)
STATUS, sindex = [], {}


def status_id(r):
    if r["ok"]:
        if "type" in [p.split(".")[-1] for p in r["changed"]]:
            s = {"k": "type"}
        elif r["dropped"]:
            # which of two tokens with one id survives differs from run to run: do not record the name
            s = {"k": "drop", "f": list(dict.fromkeys("vocab.*" if p.startswith("vocab.") else p for p in r["dropped"]))}
        else:
            s = {"k": "ok"}
    elif r.get("abort"):
        s = {"k": "abort", "m": re.sub(r", /__w/.*$", "", r["err"])}
    else:
        m = re.sub(r"^Exception: ", "", r["err"])
        m, npos = re.subn(r" at line \d+ column \d+$", "", m)
        at = r.get("at")
        # "none": the message has a position that is not the end of a section; "nopos": it has no position
        s = {"k": "err", "m": m, "at": "eof" if at == "(end of file)" else ("section" if at else ("none" if npos else "nopos"))}
        if at and at != "(end of file)":
            assert at in ("model", "normalizer", "pre_tokenizer", "decoder", "post_processor", "truncation", "padding", "added_tokens"), at
    key = json.dumps(s, sort_keys=True)
    if key not in sindex:
        sindex[key] = len(STATUS)
        STATUS.append(s)
    return sindex[key]


def row(c):
    return [status_id(L[v][str(c["id"])]) for v in VS]


def bad(i):
    return STATUS[i]["k"] in ("err", "abort")


# every error that carries a position points at the end of the section that failed, or at the end of the file
for c in C:
    for v in VS:
        r = L[v][str(c["id"])]
        if not r["ok"] and not r.get("abort") and r.get("at") not in (None, "(end of file)"):
            assert r["at"] == c["section"], (c["id"], v, r)

forms, relaxed, broken = {}, {}, []
for c in C:
    if c["kind"] == "broken":
        broken.append({"section": c["section"], "label": c["label"], "r": row(c)})
        continue
    section = c["section"]
    if section == "(missing)":
        forms["(missing)/" + c["form"]] = {"r": row(c), "by": [], "ex": c["label"], "rs": "(missing)/" + c["form"]}
        continue
    items = [("added_token", t) for t in c["form"]] if section == "added_tokens" else [(section, c["form"])]
    r = row(c)
    for sec, f in items:
        s = sig(sec, f)
        if isinstance(f, dict) and f.get("type") == "Sequence" and f.get(SEQ_KEY.get(sec, "-")):
            continue  # filled Sequences are checked below, not stored
        e = forms.get(s)
        if e is None:
            e = forms[s] = {"r": r, "by": [], "ex": c.get("label") or c["recipes"][0], "rs": sig(sec, f, True)}
        elif e["r"] != r:
            # same signature, different outcome: only acceptable where the difference is which field got dropped
            for a, b in zip(e["r"], r):
                assert STATUS[a]["k"] == STATUS[b]["k"], (s, c["id"], STATUS[a], STATUS[b])
        e["by"] += c["saved_by"]

for s, e in forms.items():
    by = sorted(set(e["by"]), key=VS.index)
    e["by"] = [VS.index(by[0]), VS.index(by[-1])] if by else None
    relaxed.setdefault(e.pop("rs"), []).append(e["r"])
RELAXED = {k: v[0] for k, v in relaxed.items() if all([STATUS[i]["k"] for i in x] == [STATUS[i]["k"] for i in v[0]] and
                                                      [bad(i) and STATUS[i] for i in x] == [bad(i) and STATUS[i] for i in v[0]] for x in v)}

# ---- a filled Sequence fails exactly where its container or one of its members fails
nseq = 0
for c in C:
    f = c["form"]
    if c["kind"] == "broken" or not isinstance(f, dict) or f.get("type") != "Sequence":
        continue
    key = SEQ_KEY[c["section"]]
    if not f.get(key):
        continue
    nseq += 1
    cont = forms[sig(c["section"], {"type": "Sequence", key: []})]["r"]
    kids = [forms[sig(c["section"], k)]["r"] for k in f[key]]
    r = row(c)
    for n, v in enumerate(VS):
        want = bad(cont[n]) or any(bad(k[n]) for k in kids)
        if v == "0.11.3" and c["section"] == "pre_tokenizer":
            continue  # 0.11.3 accepts any pre_tokenizer object (fixed in 0.11.4)
        assert bad(r[n]) == want, (c["id"], v, STATUS[r[n]], want)
assert nseq >= 8, nseq

# ---- first release that reads each type, and each later field
types = {}
for s, e in forms.items():
    m = re.match(r"([a-z_]+)/([A-Za-z]+)\{", s)
    if not m:
        continue
    ok = [n for n, i in enumerate(e["r"]) if not bad(i) and STATUS[i]["k"] != "type"]
    if ok:
        k = m.group(1) + "/" + m.group(2)
        types[k] = min(types.get(k, 999), ok[0])

# ---- behaviour: where a dropped field changes the tokens
behave = []
for name in B[VS[-1]]:
    runs = []
    for n, v in enumerate(VS):
        r = B[v][name]
        t = " ".join(r["tokens"]) if "tokens" in r else None
        if runs and runs[-1][0] == t:
            runs[-1][2] = n
        else:
            runs.append([t, n, n])
    behave.append({"name": name, "text": B[VS[-1]][name]["text"], "runs": runs})

pins = [[p["version"], p["date"], p["spec"]] for p in PINS if tuple(int(x) for x in p["version"].split(".")[:2]) >= (4, 0) and not p["yanked"]]
classes = {v: S[v]["classes"] for v in (VS[0], VS[-1])}
data = {
    "versions": [[r[0], r[1], r[3] == "yanked"] for r in rows_v],
    "reported": {v: S[v]["version"] for v in VS if S[v]["version"] != v},
    "status": STATUS, "forms": forms, "relaxed": RELAXED, "types": types, "broken": broken, "behave": behave, "pins": pins,
    "counts": {"candidates": len(C), "saved": sum(c["kind"] == "saved" for c in C), "variants": sum(c["kind"] == "variant" for c in C),
               "broken": len(broken), "loads": len(C) * len(VS), "sequences": nseq, "transformers": len(pins)},
}
json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("forms", len(forms), "relaxed", len(RELAXED), "of", len(relaxed), "statuses", len(STATUS), "broken", len(broken), "pins", len(pins))
