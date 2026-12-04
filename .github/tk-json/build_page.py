"""Build en/tokenizers-json-min-version-lookup/ (index.html, data.json) from the probe results.

usage: python3 -I build_page.py <data.json from analyze.py> <e2e dir (files/, summary.json)> <out dir> <published YYYY-MM-DD> <today YYYY-MM-DD>

Every release number the prose states is computed from the data or checked by an assert below. When a new
tokenizers or transformers release changes one, the build stops: fix the sentence and the assert together.
"""
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sigs import sig  # noqa: E402

DATA, E2E, OUT, PUBLISHED, TODAY = sys.argv[1:6]
D = json.load(open(DATA, encoding="utf-8"))
SUM = json.load(open(E2E + "/summary.json", encoding="utf-8"))
V = [v[0] for v in D["versions"]]
DATE = {v[0]: v[1] for v in D["versions"]}
YANKED = {v[0] for v in D["versions"] if v[2]}
ST = D["status"]
NV = len(V)
SLUG = "tokenizers-json-min-version-lookup"
URL = "https://erimaki-kobo.github.io/en/%s/" % SLUG
NEWEST = V[-1]


def esc(s):
    return html.escape(str(s), quote=True)


def code(s):
    return "<code>%s</code>" % esc(s)


def ix(v):
    return V.index(v)


def bad(i):
    return ST[i]["k"] in ("err", "abort", "type")


def row_of(section, form):
    return D["forms"][sig(section, form)]["r"]


def first_good(row, field=None):
    """First release from which the form is read (and `field` kept) by every later release."""
    good = [not bad(i) and not (field and ST[i]["k"] == "drop" and field in ST[i]["f"]) for i in row]
    n = NV
    while n > 0 and good[n - 1]:
        n -= 1
    assert n < NV, "never read by the newest release"
    return n, good


def runs(row, key):
    out = []
    for n, i in enumerate(row):
        k = key(ST[i])
        if out and out[-1][0] == k:
            out[-1][2] = n
        else:
            out.append([k, n, n])
    return out


def span(a, b):
    if a == b:
        return V[a]
    if b == NV - 1:
        return "%s and later" % V[a]
    return "%s to %s" % (V[a], V[b])


# ---- transformers pins
def vkey(v):
    m = re.fullmatch(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", v)
    return tuple(int(x or 0) for x in m.groups()) if m else None


def allows(spec, v):
    a = vkey(v)
    for part in spec.split(","):
        m = re.fullmatch(r"(==|>=|<=|!=|<|>)(.+)", part)
        k = vkey(m.group(2)) if m else None
        if k is None:
            return None
        op = m.group(1)
        if (op == "==" and a != k) or (op == "!=" and a == k) or (op == ">=" and a < k) or (op == "<=" and a > k) or (op == "<" and a >= k) or (op == ">" and a <= k):
            return False
    return True


PINS = D["pins"]


def admitted(spec):
    r = [allows(spec, v) for v in V]
    return None if None in r else [n for n, x in enumerate(r) if x and V[n] not in YANKED]


def min_transformers(n):
    """First transformers release from which every release admits a tested tokenizers release >= V[n]."""
    best = None
    for p in reversed(PINS):
        a = admitted(p[2]) if p[2] else None
        if not a or max(a) < n:
            break
        best = (p[0], p[1])
    assert best, n
    return best


def admits_pairs(p):
    a = admitted(p[2]) if p[2] else None
    return bool(a) and max(a) >= ix("0.20.0")


pin_rows = []
for p in PINS:
    if pin_rows and pin_rows[-1]["spec"] == p[2]:
        pin_rows[-1]["to"] = p[0]
    else:
        pin_rows.append({"from": p[0], "to": p[0], "date": p[1], "spec": p[2]})

# ---- features: (group, label html, section, form, field or None)
BPE = {"type": "BPE", "dropout": None, "unk_token": None, "continuing_subword_prefix": None, "end_of_word_suffix": None, "fuse_unk": False}
BPE_NEW = dict(BPE, byte_fallback=False, ignore_merges=False, vocab={}, merges=[["a", "b"]])
BPE_OLD = dict(BPE, byte_fallback=False, ignore_merges=False, vocab={}, merges=["a b"])
RX = {"Regex": "x"}
FEATURES = [
    ("model", "BPE with merges as pairs: " + code('"merges": [["a", "b"], ...]'), "model", BPE_NEW, None),
    ("model", "BPE with " + code('"ignore_merges"') + " honoured", "model", BPE_OLD, "ignore_merges"),
    ("model", "BPE with " + code('"byte_fallback"') + " honoured", "model", BPE_OLD, "byte_fallback"),
    ("model", "Unigram with " + code('"byte_fallback"') + " honoured", "model", {"type": "Unigram", "unk_id": 0, "vocab": [], "byte_fallback": False}, "byte_fallback"),
    ("normalizer", code("Prepend"), "normalizer", {"type": "Prepend", "prepend": "x"}, None),
    ("normalizer", code("ByteLevel") + " as a normalizer", "normalizer", {"type": "ByteLevel"}, None),
    ("normalizer", code("Replace") + ", " + code("Nmt") + ", " + code("Precompiled") + ", " + code("StripAccents"), "normalizer", {"type": "Nmt"}, None),
    ("pre_tokenizer", code("Split"), "pre_tokenizer", {"type": "Split", "pattern": RX, "behavior": "Isolated", "invert": False}, None),
    ("pre_tokenizer", code("Punctuation") + " with " + code('"behavior"'), "pre_tokenizer", {"type": "Punctuation", "behavior": "Isolated"}, None),
    ("pre_tokenizer", code("ByteLevel") + " with " + code('"use_regex"') + " honoured", "pre_tokenizer", {"type": "ByteLevel", "add_prefix_space": False, "trim_offsets": True, "use_regex": False}, "use_regex"),
    ("pre_tokenizer", code("Metaspace") + " with " + code('"prepend_scheme"') + " honoured (file also has " + code('"add_prefix_space"') + ")", "pre_tokenizer",
     {"type": "Metaspace", "replacement": "x", "add_prefix_space": True, "prepend_scheme": "never"}, "prepend_scheme"),
    ("pre_tokenizer", code("Metaspace") + " with " + code('"prepend_scheme"') + " and " + code('"split"') + ", no " + code('"add_prefix_space"'), "pre_tokenizer",
     {"type": "Metaspace", "replacement": "x", "prepend_scheme": "always", "split": True}, None),
    ("pre_tokenizer", code("FixedLength"), "pre_tokenizer", {"type": "FixedLength", "length": 5}, None),
    ("decoder", code("CTC"), "decoder", {"type": "CTC", "pad_token": "x", "word_delimiter_token": "x", "cleanup": True}, None),
    ("decoder", code("Sequence") + " of decoders", "decoder", {"type": "Sequence", "decoders": []}, None),
    ("decoder", code("Replace") + ", " + code("Fuse") + ", " + code("ByteFallback") + ", " + code("Strip"), "decoder", {"type": "Fuse"}, None),
    ("decoder", code("Metaspace") + " with " + code('"prepend_scheme"') + " and " + code('"split"') + ", no " + code('"add_prefix_space"'), "decoder",
     {"type": "Metaspace", "replacement": "x", "prepend_scheme": "always", "split": True}, None),
    ("post_processor", code("Sequence") + " of post-processors", "post_processor", {"type": "Sequence", "processors": []}, None),
    ("truncation", code('"direction"') + " honoured", "truncation", {"direction": "Left", "max_length": 1, "strategy": "LongestFirst", "stride": 0}, "direction"),
]
feat = []
for group, label, section, form, field in FEATURES:
    n, good = first_good(row_of(section, form), field)
    before = runs(row_of(section, form)[:n], lambda s: ("ignored" if s["k"] == "drop" else ("wrong" if s["k"] == "type" else ("ok" if s["k"] == "ok" else s["m"]))))
    before = [b for b in before if b[2] >= ix("0.9.0")]
    last = before[-1] if before else None
    feat.append({"group": group, "label": label, "n": n, "tf": min_transformers(n), "before": last})
FEAT = {html.unescape(re.sub(r"<[^>]+>", "", f["label"])) + " [" + f["group"] + "]": f for f in feat}


def need(label_part):
    hits = [f for k, f in FEAT.items() if label_part in k]
    assert len(hits) == 1, (label_part, [k for k in FEAT])
    return hits[0]


# ---- the facts the prose states
PAIRS = need("merges as pairs")
assert V[PAIRS["n"]] == "0.20.0" and DATE["0.20.0"] == "2024-08-08"
assert PAIRS["tf"] == ("4.45.0", "2024-09-25"), PAIRS["tf"]
# 4.16.0 to 4.17.0 declare no upper bound; 4.18.0 to 4.44.2 cap tokenizers below 0.20
assert [p[0] for p in PINS if admits_pairs(p) and vkey(p[0]) < (4, 45, 0)] == [p[0] for p in PINS if (4, 16, 0) <= vkey(p[0]) < (4, 18, 0)]
assert not any(admits_pairs(p) for p in PINS if (4, 18, 0) <= vkey(p[0]) < (4, 45, 0)) and all(admits_pairs(p) for p in PINS if vkey(p[0]) >= (4, 45, 0))
assert PAIRS["before"][0] == "data did not match any variant of untagged enum ModelWrapper" and V[PAIRS["before"][2]] == "0.19.1"
assert V[need('BPE with "ignore_merges"')["n"]] == "0.19.1"
assert V[need('BPE with "byte_fallback"')["n"]] == "0.13.3"
assert V[need('Unigram with "byte_fallback"')["n"]] == "0.14.0"
assert V[need("Prepend [")["n"]] == "0.13.3"
assert V[need("ByteLevel as a normalizer")["n"]] == "0.20.0"
META_NEW = [f for f in feat if "no <code>&quot;add_prefix_space&quot;" in f["label"]]
assert len(META_NEW) == 2 and all(V[f["n"]] == "0.19.0" for f in META_NEW)
assert V[need("FixedLength")["n"]] == "0.21.2"
assert V[need("Replace, Fuse, ByteFallback, Strip")["n"]] == "0.13.3"
assert V[need("Sequence of decoders")["n"]] == "0.13.0" and V[need("Sequence of post-processors")["n"]] == "0.13.0"
assert V[need("Split [")["n"]] == "0.10.0"
assert V[need('"use_regex"')["n"]] == "0.12.0"
assert V[need('"prepend_scheme" honoured')["n"]] == "0.15.0"
assert V[need('"direction"')["n"]] == "0.11.1"
assert D["forms"][sig("model", BPE_NEW)]["by"] == [ix("0.20.0"), NV - 1] and D["forms"][sig("model", BPE_OLD)]["by"] == [ix("0.19.1"), ix("0.19.1")]
assert NV == 46 and V[0] == "0.8.0" and V[2] == "0.9.0" and NEWEST == "0.23.3", (NV, V[0], NEWEST)

# the name each section's error carries, and the releases that printed it (0.9.0 and later)
WRAP = {}
for name, r in [(k.split("/")[0], e["r"]) for k, e in D["forms"].items()] + [(b["section"], b["r"]) for b in D["broken"]]:
    for n, i in enumerate(r):
        m = re.match(r"data did not match any variant of untagged enum (\w+)$", ST[i].get("m", ""))
        if m and n >= ix("0.9.0"):
            w = WRAP.setdefault(name, {}).setdefault(m.group(1), [n, n])
            w[0], w[1] = min(w[0], n), max(w[1], n)
WRAP = {sec: {k: (V[a], V[z]) for k, (a, z) in d.items()} for sec, d in WRAP.items()}
assert WRAP["model"] == {"ModelWrapper": ("0.9.0", "0.19.1"), "ModelUntagged": ("0.20.0", NEWEST), "MergeType": ("0.20.0", NEWEST)}, WRAP["model"]
assert WRAP["pre_tokenizer"] == {"PyPreTokenizerTypeWrapper": ("0.9.0", "0.21.1"), "PreTokenizerUntagged": ("0.21.2", NEWEST)}, WRAP["pre_tokenizer"]
assert WRAP["normalizer"] == {"PyNormalizerTypeWrapper": ("0.9.0", "0.21.1"), "NormalizerUntagged": ("0.21.2", NEWEST)}, WRAP["normalizer"]
assert WRAP["decoder"] == {"PyDecoderWrapper": ("0.9.0", NEWEST)}, WRAP["decoder"]
assert WRAP["post_processor"] == {"PostProcessorWrapper": ("0.9.0", NEWEST)}, WRAP["post_processor"]
assert set(WRAP) == {"model", "pre_tokenizer", "normalizer", "decoder", "post_processor"}, set(WRAP)

# positions: from 0.9.0 on, every error with a position is at the end of the failing section or of the file;
# model errors move to the end of the file in 0.20.0
npos = {"section": 0, "eof": 0}
for name, r in [(k, e["r"]) for k, e in D["forms"].items()] + [("broken/" + b["section"], b["r"]) for b in D["broken"]]:
    for n, i in enumerate(r):
        s = ST[i]
        if s["k"] != "err" or n < ix("0.9.0"):
            continue
        assert s["at"] in ("section", "eof", "nopos"), (name, V[n], s)
        if s["at"] == "nopos":
            assert s["m"].startswith("PanicException"), s
            continue
        npos[s["at"]] += 1
        if name == "(missing)/model":
            assert s["at"] == "eof"
        elif name.startswith("model/") or name == "broken/model":
            assert (s["at"] == "eof") == (n >= ix("0.20.0")), (name, V[n], s)
        else:
            assert s["at"] == "section", (name, V[n], s)

# files the newest release rejects although a release wrote them
MS_OLD = {"type": "Metaspace", "replacement": "x", "add_prefix_space": False}
r = row_of("pre_tokenizer", MS_OLD)
ms_runs = runs(r, lambda s: s["m"] if s["k"] == "err" else "ok")
assert [(k, V[a], V[z]) for k, a, z in ms_runs if a >= ix("0.10.2")] == [
    ("ok", "0.10.2", "0.15.2"), ("data did not match any variant of untagged enum PyPreTokenizerTypeWrapper", "0.19.0", "0.21.1"),
    ("add_prefix_space does not match declared prepend_scheme", "0.21.2", NEWEST)], ms_runs
r = row_of("decoder", MS_OLD)
msd_runs = runs(r, lambda s: s["m"] if s["k"] == "err" else "ok")
assert [(k, V[a], V[z]) for k, a, z in msd_runs if a >= ix("0.10.2")] == [("ok", "0.10.2", "0.15.2"), ("data did not match any variant of untagged enum PyDecoderWrapper", "0.19.0", NEWEST)], msd_runs
MS_015 = dict(MS_OLD, prepend_scheme="always")
assert D["forms"][sig("pre_tokenizer", MS_015)]["by"] == [ix("0.15.0"), ix("0.15.2")]
assert all(bad(i) for i in row_of("pre_tokenizer", MS_015)[ix("0.19.0"):])
MS_FIX = dict(MS_OLD, prepend_scheme="never")
for sec in ("pre_tokenizer", "decoder"):
    assert not any(bad(i) for i in row_of(sec, MS_FIX)[ix("0.10.2"):]), sec
SP = dict(BPE, byte_fallback=False, ignore_merges=False, vocab={}, merges=["a  "])
sp_by = D["forms"][sig("model", SP)]["by"]
assert V[sp_by[1]] == "0.19.1" and all(bad(i) for i in row_of("model", SP)[ix("0.9.0"):])
SP_UNK = dict(SP, unk_token="<unk>")  # with an unk_token, 0.9.0 to 0.10.0 take the file for a WordLevel
assert all(bad(i) for i in row_of("model", SP_UNK)[ix("0.10.1"):]) and not any(bad(i) for i in row_of("model", SP_UNK)[ix("0.9.0"):ix("0.10.1")])
SP2 = dict(BPE, vocab={}, merges=["a  "])
assert V[D["forms"][sig("model", SP2)]["by"][0]] in ("0.9.0", "0.10.1")
newest_rejects = sorted(k for k, e in D["forms"].items() if e["by"] and bad(e["r"][-1]))
assert all(("Metaspace" in k and "add_prefix_space:false" in k) or "merges:strings!" in k for k in newest_rejects), newest_rejects

# behaviour
BH = {b["name"]: b for b in D["behave"]}


def flip(name):
    return [[r[0], max(r[1], ix("0.9.0")), r[2]] for r in BH[name]["runs"] if r[2] >= ix("0.9.0")]


def boundary(name):
    rs = [r for r in flip(name) if r[0] is not None]
    assert len(rs) == 2, (name, rs)
    return V[rs[1][1]], rs[0][0], rs[1][0]


assert boundary("ignore_merges")[0] == "0.19.1" and boundary("byte_fallback (BPE)")[0] == "0.13.3" and boundary("byte_fallback (Unigram)")[0] == "0.14.0"
assert boundary("use_regex")[0] == "0.12.0" and boundary("prepend_scheme")[0] == "0.15.0" and boundary("truncation direction")[0] == "0.11.1"
for kind in ("pre_tokenizer", "decoder"):
    leg = [r for r in flip("Metaspace legacy form, add_prefix_space false (%s)" % kind) if r[0] is not None]
    fix = [r for r in flip("Metaspace repaired, add_prefix_space false + prepend_scheme never (%s)" % kind) if r[0] is not None]
    assert len(leg) == 1 and len(fix) == 1 and leg[0][0] == fix[0][0] and V[fix[0][1]] == "0.10.2" and fix[0][2] == NV - 1 and V[leg[0][2]] == "0.15.2", (leg, fix)

# quirks
assert D["reported"] == {v: "0.11.0" for v in ("0.11.1", "0.11.2", "0.11.3", "0.11.4", "0.11.5")}
TR_OLD = {"max_length": 1, "strategy": "LongestFirst", "stride": 0}
assert [V[n] for n, i in enumerate(row_of("truncation", TR_OLD)) if bad(i)] == ["0.11.1"]
PU = {"type": "Punctuation"}
assert [V[n] for n, i in enumerate(row_of("pre_tokenizer", PU)) if bad(i) and n >= ix("0.9.0")] == ["0.11.0", "0.11.1", "0.11.2"]
unk_pre = [b for b in D["broken"] if b["section"] == "pre_tokenizer" and b["label"] == "unknown type name"][0]["r"]
assert [V[n] for n, i in enumerate(unk_pre) if ST[i]["k"] != "err" and n >= ix("0.9.0")] == ["0.11.3"] and ST[unk_pre[ix("0.11.3")]]["k"] == "type"
assert any(p["spec"] and "!=0.11.3" in p["spec"] and p["from"] == "4.16.0" for p in pin_rows)
aborts = sorted({V[n] for b in D["broken"] for n, i in enumerate(b["r"]) if ST[i]["k"] == "abort"})
assert aborts == ["0.8.0", "0.8.1"], aborts

# end-to-end files
assert SUM["files"] == 13 and SUM["loads"] == 13 * NV and SUM["state_mismatch"] == 0 and SUM["message_mismatch"] == 0 and SUM["untested_components"] == 0, SUM
assert SUM["ok_same_ids"] == SUM["ok_loads"] and SUM["messages_unpredicted"] == 13 * 2, SUM
PF = SUM["per_file"]
assert PF["bytelevel-bpe"]["ok"].startswith("0.20.0 and later") and PF["bytelevel-bpe@strings"]["ok"].startswith("0.9.0 and later")
assert PF["split-ignore-merges-bpe@strings"]["ok"].startswith("0.19.1 and later") and PF["split-ignore-merges-bpe@strings"]["warn"] == "0.13.0 to 0.19.0"
assert PF["prepend-bytefallback-bpe@script"]["ok"].startswith("0.13.3 and later")
assert PF["legacy-metaspace-unigram"]["ok"] == "0.10.2 to 0.15.2" and PF["legacy-metaspace-unigram@metaspace"]["ok"].startswith("0.10.2 and later")
assert PF["space-token-small@pairs"]["ok"].startswith("0.20.0 and later") and PF["space-tokens-bpe"]["ok"] == "none"
C = D["counts"]
N09 = (NV - ix("0.9.0")) * C["candidates"]
split_bad = [b for b in D["broken"] if b["label"] == "Split: the regex does not compile"][0]["r"]
assert [V[n] for n, i in enumerate(split_bad) if ST[i].get("m", "").startswith("Oniguruma error")] == V[ix("0.21.2"):]
n_wrong_0113 = sum(1 for k, e in D["forms"].items() if k.startswith("pre_tokenizer/") and ST[e["r"][ix("0.11.3")]]["k"] == "type")
assert n_wrong_0113 >= 5, n_wrong_0113
MS_STR = dict(MS_OLD, str_rep="x")
assert D["forms"][sig("pre_tokenizer", MS_STR)]["by"] == [ix("0.9.0"), ix("0.10.1")]
LAST_TF = PINS[-1][0]

# ---- html pieces
def th(*cells):
    return "<tr>" + "".join("<th>%s</th>" % c for c in cells) + "</tr>"


def tr(*cells):
    return "<tr>" + "".join(c if c.startswith("<td") else "<td>%s</td>" % c for c in cells) + "</tr>"


GROUP_NAME = {"model": "model", "normalizer": "normalizer", "pre_tokenizer": "pre_tokenizer", "decoder": "decoder", "post_processor": "post_processor", "truncation": "truncation"}


def before_text(f):
    b = f["before"]
    if not b:
        return "&ndash;"
    if b[0] == "ignored":
        return "loads, field ignored"
    if b[0] == "ok":
        return "&ndash;"
    return code(b[0])


feat_rows = "\n".join(tr(GROUP_NAME[f["group"]], f["label"], "<td class='n'>%s</td>" % V[f["n"]], "<td class='n'>%s</td>" % DATE[V[f["n"]]], "<td class='n'>%s</td>" % f["tf"][0], before_text(f)) for f in feat)

wrap_rows = "\n".join(tr(code(sec), "; ".join("%s (%s)" % (code(k), "%s to %s" % (a, z) if z != NEWEST else "%s and later" % a) for k, (a, z) in WRAP[sec].items()))
                      for sec in ("model", "pre_tokenizer", "normalizer", "decoder", "post_processor"))

pin_html = []
for p in pin_rows:
    a = admitted(p["spec"]) if p["spec"] else None
    if a is None:
        continue
    reads_pairs = [n for n in a if n >= PAIRS["n"]]
    cell = ("ok", "yes") if a and len(reads_pairs) == len(a) else (("warn", "only %s and later" % V[PAIRS["n"]]) if reads_pairs else ("bad", "no"))
    pin_html.append(tr("<td class='n'>%s</td>" % (p["from"] if p["from"] == p["to"] else "%s to %s" % (p["from"], p["to"])), "<td class='n'>%s</td>" % p["date"], code(p["spec"]),
                       (", ".join(V[n] for n in a) if len(a) <= 8 else "%s to %s (%d releases)" % (V[a[0]], V[a[-1]], len(a))) or "&ndash;", "<td class='%s'>%s</td>" % cell))
assert len(pin_html) >= 12
pin_html = "\n".join(pin_html)

broken_rows = []
for b in D["broken"]:
    if b["label"] == "unknown type name" and b["section"] != "model":
        continue
    rs = runs(b["r"], lambda s: ("loads" if s["k"] in ("ok", "drop", "type") else ("aborts" if s["k"] == "abort" else s["m"])))
    old = [r for r in rs if r[1] <= ix("0.19.1") <= r[2]][0][0]
    new = [r for r in rs if r[2] == NV - 1][0]
    def show(x):
        return "<td class='ok'>loads</td>" if x == "loads" else "<td>%s</td>" % code(x)
    broken_rows.append(tr(esc(b["section"]), esc(b["label"]), show(old), show(new[0]), "<td class='n'>%s</td>" % V[new[1]]))
broken_rows = "\n".join(broken_rows)

BEHAVE_LABEL = {
    "ignore_merges": ("BPE " + code('"ignore_merges": true'), "abc"),
    "byte_fallback (BPE)": ("BPE " + code('"byte_fallback": true'), "aé"),
    "byte_fallback (Unigram)": ("Unigram " + code('"byte_fallback": true'), "aé"),
    "use_regex": ("ByteLevel pre-tokenizer " + code('"use_regex": false'), "a b"),
    "prepend_scheme": ("Metaspace " + code('"add_prefix_space": true, "prepend_scheme": "never"'), "a b"),
    "truncation direction": ("truncation " + code('"direction": "Left"') + ", max_length 2", "a b c"),
}
behave_rows = []
for name, (label, text) in BEHAVE_LABEL.items():
    assert BH[name]["text"] == text
    v, old, new = boundary(name)
    behave_rows.append(tr(label, code(text), "<td class='n'>%s</td>" % v, code(old), code(new)))
behave_rows = "\n".join(behave_rows)

EX = [
    ("bytelevel-bpe", "byte-level BPE saved by tokenizers 0.23.3"),
    ("split-ignore-merges-bpe", "BPE with a Split regex and ignore_merges, saved by 0.23.3"),
    ("legacy-metaspace-unigram", "Unigram with Metaspace(add_prefix_space=False), saved by 0.14.1"),
    ("space-tokens-bpe", "BPE whose tokens contain spaces, saved by 0.19.1"),
]
examples = {k: {"label": lab, "json": json.load(open("%s/files/%s.json" % (E2E, k), encoding="utf-8"))} for k, lab in EX}
ex_buttons = " ".join("<button type='button' data-ex='%s'>%s</button>" % (k, esc(lab)) for k, lab in EX)

page_data = dict(D, examples=examples)
data_json = json.dumps(page_data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

TF_PAIRS = PAIRS["tf"][0]
FAQ = [
    ("How do I fix \"data did not match any variant of untagged enum ModelWrapper\"?",
     "The installed tokenizers could not read the model section of tokenizer.json. In files written since August 2024 the usual reason is that tokenizers 0.20.0 or later saved the BPE merges as pairs, "
     "and tokenizers 0.19.1 or earlier reads only strings. Install tokenizers 0.20.0 or later; transformers requires that from %s, and 4.18.0 to 4.44.2 do not allow it. If the merges are already strings, or the model is not BPE, the file "
     "content is wrong: tokenizers 0.20.0 or later names the real problem instead of this message." % TF_PAIRS),
    ("What does the line number in an untagged enum error mean?",
     "It is the line where the failing section ends, not the line of the problem. In the %s loads we ran on tokenizers 0.9.0 to %s, every error that carried a position pointed at the last character of the "
     "failing top-level section, or at the last character of the file for model errors on 0.20.0 and later. That is why the message says column 3 for a pretty-printed file read by an older release, "
     "and why the line is close to the end of the file." % ("{:,}".format((NV - 2) * C["candidates"]), NEWEST)),
    ("Which tokenizers version does transformers install?",
     "Each transformers release declares a range. 4.40.0 to 4.44.2 require tokenizers>=0.19,<0.20 and cannot read merges written as pairs; %s to 4.46.3 require >=0.20,<0.21; 4.47.0 to 4.55.4 require "
     ">=0.21,<0.22. Upgrading tokenizers alone past the range makes pip report a conflict, so upgrade transformers." % TF_PAIRS),
    ("Why does a newer tokenizers reject a tokenizer.json that an older one reads?",
     "Two cases in our runs. A Metaspace pre-tokenizer or decoder with add_prefix_space false and no prepend_scheme \"never\" (written by 0.14.1 and earlier, and by 0.15.x) is rejected by 0.19.0 and "
     "later; 0.21.2 and later say \"add_prefix_space does not match declared prepend_scheme\" for the pre-tokenizer. And a BPE whose tokens contain spaces, saved by 0.19.1 or earlier, is rejected by "
     "every release from 0.10.1. Adding \"prepend_scheme\": \"never\" repairs the first; the second needs the merges rebuilt as pairs, which is not always possible from the file alone."),
    ("Can I make a tokenizer.json from tokenizers 0.20 or later load in an older tokenizers?",
     "Yes when the only obstacle is the merges: rewrite each pair [\"a\", \"b\"] as the string \"a b\". It works only if no token contains a space. The file then loads in 0.19.1 and, where the other "
     "components allow, in older releases; in our runs the converted files gave the same ids as the originals. Releases before 0.19.1 load the file but ignore ignore_merges, which changes the tokens "
     "when it is true."),
    ("An old tokenizers loads the file without an error. Are the tokens the same?",
     "Not always. Releases from 0.9.0 skip fields they do not know. Before 0.19.1 ignore_merges is ignored, before 0.13.3 byte_fallback of BPE, before 0.14.0 byte_fallback of Unigram, before 0.12.0 "
     "use_regex of ByteLevel, before 0.15.0 prepend_scheme of Metaspace, and before 0.11.1 the truncation direction. We ran one small tokenizer for each and the tokens changed at exactly those releases."),
]
assert 4 <= len(FAQ) <= 6
tf_rows = {p["from"]: p for p in pin_rows}
assert tf_rows["4.40.0"]["spec"] == "<0.20,>=0.19" and tf_rows["4.40.0"]["to"] == "4.44.2"
assert tf_rows["4.45.0"]["spec"] == "<0.21,>=0.20" and tf_rows["4.45.0"]["to"] == "4.46.3"
assert tf_rows["4.47.0"]["spec"] == "<0.22,>=0.21" and tf_rows["4.47.0"]["to"] == "4.55.4", tf_rows["4.47.0"]

TITLE = "untagged enum ModelWrapper: tokenizers version lookup"
DESC = ("Fix \"data did not match any variant of untagged enum ModelWrapper\": which tokenizers release reads your tokenizer.json, run on 46 releases, with a file checker.")
H1 = "data did not match any variant of untagged enum ModelWrapper (PyPreTokenizerTypeWrapper, PyDecoderWrapper, PyNormalizerTypeWrapper): which tokenizers release reads your tokenizer.json"
assert len(TITLE) <= 60, len(TITLE)
assert 150 <= len(DESC) <= 160, len(DESC)

ORG = {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"}
ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle", "@id": URL + "#article", "headline": H1[:110], "description": DESC, "url": URL, "datePublished": PUBLISHED, "dateModified": TODAY, "inLanguage": "en",
     "about": ["Hugging Face tokenizers", "tokenizer.json", "transformers", "serde untagged enum"], "author": ORG, "publisher": ORG, "mainEntityOfPage": URL},
    {"@type": "WebApplication", "name": "tokenizer.json version checker", "url": URL + "#check", "applicationCategory": "DeveloperApplication", "operatingSystem": "Any (runs in the browser)",
     "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
     "description": "Load a tokenizer.json and get the tokenizers releases that read it, the message each other release prints, the transformers releases that allow them, and repairs."},
    {"@type": "Dataset", "@id": URL + "#data", "name": "Which tokenizers release reads which tokenizer.json form", "url": URL, "dateModified": TODAY,
     "description": "The result of Tokenizer.from_str for %d tokenizer.json forms in each of %d tokenizers releases (%s to %s), and the tokenizers requirement of %d transformers releases." % (C["candidates"], NV, V[0], NEWEST, C["transformers"]),
     "license": "https://creativecommons.org/licenses/by/4.0/", "creator": {"@type": "Organization", "name": "Erimaki Kobo"},
     "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": URL + "data.json"}]},
    {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 2, "name": "untagged enum ModelWrapper: which tokenizers release", "item": URL}]},
]}

faq_html = "\n".join("<h3>%s</h3>\n<p>%s</p>" % (esc(q), esc(a)) for q, a in FAQ)
STYLE = open(HERE + "/style.css", encoding="utf-8").read()
JS = open(HERE + "/page.js", encoding="utf-8").read()
assert "</script" not in JS

BODY = """<main>
<p class="meta"><a href="/en/">Answers for LLM inference engineers</a></p>
<h1>{h1}</h1>

<p class="lede"><code>Exception: data did not match any variant of untagged enum ModelWrapper at line N column 3</code> means the installed <code>tokenizers</code> could not read the <code>model</code> section of <code>tokenizer.json</code>; <code>PyPreTokenizerTypeWrapper</code>, <code>PyNormalizerTypeWrapper</code>, <code>PyDecoderWrapper</code> and <code>PostProcessorWrapper</code> are the same failure in the <code>pre_tokenizer</code>, <code>normalizer</code>, <code>decoder</code> and <code>post_processor</code> sections. The usual cause in files written since August 2024: tokenizers 0.20.0 and later save BPE merges as pairs (<code>["a", "b"]</code>), and 0.19.1 and earlier read only strings (<code>"a b"</code>). Install tokenizers 0.20.0 or later, which transformers requires from {tf_pairs} (4.18.0 to 4.44.2 cap it below 0.20), or rewrite the merges as strings. The line number is where the section ends, not where the problem is.</p>

<p class="meta">Published {published} &middot; Data as of {today} &middot; tokenizers {v0} to {newest} ({nv} releases from PyPI, each installed and run), {ncand} tokenizer.json forms, {nloads} loads &middot; transformers 4.0.0 to {last_tf} ({ntf} releases, requirements read from PyPI)</p>

<h2 id="check">Which tokenizers release can read my tokenizer.json?</h2>
<p>Load the file: the checker lists every component, the releases that read it, the message the others print, and the transformers releases whose requirement allows a release that works. Without the file, paste the error and pick your version.</p>
<div class="tool">
<label for="file">tokenizer.json (read in your browser, not uploaded)</label>
<input type="file" id="file" accept=".json,application/json">
<label for="src">or paste it</label>
<textarea id="src" rows="5" spellcheck="false" placeholder='{{"version": "1.0", "truncation": null, ... "model": {{"type": "BPE", ...}}}}'></textarea>
<div class="row2">
<div><label for="ver">tokenizers you have (optional)</label><select id="ver"><option value="">all releases</option></select></div>
<div><label for="err">the error line (optional)</label><input type="text" id="err" spellcheck="false" placeholder="Exception: data did not match any variant of untagged enum ModelWrapper at line 757443 column 3"></div>
</div>
<p class="note" id="examples">Examples (trained on nine sentences): {ex_buttons}</p>
<p class="note" id="fixmsg"></p>
<div id="out"></div>
</div>
<p class="note">Your version: <code>pip show tokenizers</code> (do not trust <code>tokenizers.__version__</code> on 0.11.1 to 0.11.5: those five releases report 0.11.0). The checker matches each component against the {nforms} distinct forms we ran; a combination of fields outside them is reported as not tested instead of guessed.</p>

<h2 id="meaning">What does "untagged enum ModelWrapper" mean?</h2>
<p>The name after <code>untagged enum</code> tells you which top-level section of tokenizer.json failed to parse, and nothing more. tokenizers tries every type it knows for that section and reports only that none fitted.</p>
<div class="tw"><table>
<thead>{wrap_head}</thead>
<tbody>
{wrap_rows}
</tbody></table></div>
<p>The position in the message is the end of that section. In the {n09} loads on 0.9.0 to {newest}, {npos_section} errors pointed at the last character of the failing section and {npos_eof} at the last character of the file; none pointed at the field that caused it. Model errors are reported at the end of the file from 0.20.0 on, at the end of <code>model</code> before. Since <code>model</code> is the last section tokenizers writes, a file saved with the default pretty layout gives <code>line (last line - 1) column 3</code> on 0.19.1 and earlier and <code>line (last line) column 1</code> on 0.20.0 and later.</p>
<p>From 0.20.0 the model section also reports what is wrong instead of this message when the type is known (see <a href="#broken">the broken-file table</a>); the pre-tokenizer does so from 0.21.2 for a regex that does not compile and for the Metaspace mismatch below.</p>

<h2 id="features">Which tokenizers version does each tokenizer.json feature need?</h2>
<p>These are the first releases that read each form and kept reading it through {newest}. "transformers from" is the first transformers release from which every release allows such a tokenizers.</p>
<div class="tw"><table>
<thead>{feat_head}</thead>
<tbody>
{feat_rows}
</tbody></table></div>
<p class="note">"Honoured" rows: older releases from 0.9.0 load the file and skip the field, see <a href="#silent">below</a>. A component inside a <code>Sequence</code> needs both the row for the Sequence and its own row: in {nseq} Sequences we ran, the Sequence failed exactly where its container or one of its members failed. The last column is what the newest release before it does.</p>

<h2 id="transformers">Which transformers versions allow which tokenizers?</h2>
<p>transformers declares a tokenizers range and pip keeps tokenizers inside it, so the fix is usually a transformers upgrade: merges written as pairs need transformers {tf_pairs} or later.</p>
<div class="tw"><table>
<thead>{pin_head}</thead>
<tbody>
{pin_rows}
</tbody></table></div>
<p class="note">From the <code>Requires-Dist</code> of each final transformers release on PyPI ({today}). The fourth column lists the releases we ran that the range admits (yanked 0.12.0 and 0.20.4 left out). 4.16.0 to 4.17.0 declare no upper bound, so pip gives them the newest tokenizers that has a wheel for your Python; we did not run transformers itself. transformers before 4.0.0 pinned one exact tokenizers build, some of them release candidates we did not run.</p>

<h2 id="newer">Can a newer tokenizers fail on a file an older one reads?</h2>
<p>Yes, in two cases. Of the {nsaved} forms the releases themselves wrote, {newest} rejects only these.</p>
<ul>
<li><b>Metaspace with <code>"add_prefix_space": false</code></b> and no <code>"prepend_scheme": "never"</code>. Releases up to 0.14.1 wrote <code>{{"type": "Metaspace", "replacement": "▁", "add_prefix_space": false}}</code> (0.9.0 to 0.10.1 with one more field, <code>str_rep</code>), and 0.15.0 to 0.15.2 added <code>"prepend_scheme": "always"</code> to it. 0.10.2 to 0.15.2 read both; 0.19.0 and later reject them. As a pre-tokenizer the message is <code>untagged enum PyPreTokenizerTypeWrapper</code> on 0.19.0 to 0.21.1 and <code>add_prefix_space does not match declared prepend_scheme</code> from 0.21.2; as a decoder it is <code>untagged enum PyDecoderWrapper</code> through {newest}. Repair: add <code>"prepend_scheme": "never"</code> (keep <code>add_prefix_space</code>). That form loads in every release from 0.10.2 to {newest}, and gave the same tokens and the same decoded text as the old form did on 0.10.2 to 0.15.2.</li>
<li><b>BPE with a token that contains a space</b>, saved by 0.19.1 or earlier. Merges were written as <code>"left right"</code>, so a merge of <code>"a"</code> and <code>" "</code> became <code>"a  "</code> and could not be split again: every release from 0.10.1 rejects the file (<code>untagged enum ModelWrapper</code> up to 0.19.1, <code>Merges text file invalid at line N</code> from 0.20.0). It happens when a BPE is trained with no pre-tokenizer. The checker rebuilds the pairs from the vocab when every line splits in exactly one way, and the result needs 0.20.0 or later; in the BPE we trained without a pre-tokenizer, merge 48 already split two ways, so that file can only be saved again from the tokenizer in memory with 0.20.0 or later, or retrained.</li>
</ul>

<h2 id="silent">Does an older tokenizers that loads the file give the same tokens?</h2>
<p>Not when the file sets a field the release does not know: from 0.9.0, unknown fields are skipped without a warning. One small tokenizer per field, run in every release:</p>
<div class="tw"><table>
<thead>{behave_head}</thead>
<tbody>
{behave_rows}
</tbody></table></div>
<p class="note">The checker reports such a release as "reads it, ignores a field" only when the file's value differs from what the old release does anyway (for example <code>ignore_merges: false</code> is harmless).</p>

<h2 id="broken">What if the file itself is broken?</h2>
<p>Then no upgrade fixes it, but 0.20.0 or later tells you what is wrong where older releases only say <code>ModelWrapper</code>. Hand-edited or generated files we ran:</p>
<div class="tw"><table>
<thead>{broken_head}</thead>
<tbody>
{broken_rows}
</tbody></table></div>
<p class="note">The checker finds the vocab, merge and Unigram problems of this table in your file; it does not compile regexes or decode a Precompiled charsmap. Two BPE tokens with the same id load in every release that reads the merges, and the loaded tokenizer keeps one of them (which one differed between two runs of the same release). A WordPiece or WordLevel whose <code>unk_token</code> is not in the vocab loads from 0.9.0; 0.8.0 and 0.8.1 abort the Python process.</p>

<h2 id="convert">Can I convert the file instead of upgrading?</h2>
<p>Yes for merges written as pairs, if no token contains a space. The checker does it in the browser; the same in Python:</p>
<pre><code>{snippet}</code></pre>
<p>We converted three trained files this way (two with the checker's code, one with this script). The byte-level BPE then loaded in 0.9.0 and later, the one with a <code>Prepend</code> normalizer and byte fallback in 0.13.3 and later, and the one with <code>ignore_merges</code> in 0.19.1 and later (0.13.0 to 0.19.0 load it and ignore that field). Every load the checker calls full gave the ids of the original in {newest}.</p>

<h2 id="quirks">Which releases behave differently from their neighbours?</h2>
<p>Four patch releases of 0.11 do; transformers excludes one of them.</p>
<ul>
<li>0.11.1 rejects a <code>truncation</code> block without <code>"direction"</code> (<code>missing field `direction`</code>), which is what every release up to 0.11.0 wrote. 0.11.2 and later read it.</li>
<li>0.11.0 to 0.11.2 reject <code>{{"type": "Punctuation"}}</code> without <code>"behavior"</code>, which 0.9.0 to 0.10.3 wrote.</li>
<li>0.11.3 accepts any object as a pre-tokenizer, including an unknown type, and loads several as a different component. transformers has declared <code>!=0.11.3</code> since 4.16.0.</li>
<li>0.11.1 to 0.11.5 report <code>tokenizers.__version__ == "0.11.0"</code>.</li>
</ul>

<h2 id="method">How was this measured?</h2>
<p>Every final tokenizers release on PyPI from {v0} ({d0}) to {newest} ({dn}) was installed from its wheel (CPython 3.8 up to 0.20.3, 3.12 after) and run on Linux x86_64.</p>
<ul>
<li><b>Forms.</b> In each release we built every component its Python API can build ({nsaved} distinct JSON forms across releases), added {nvariants} variants (each boolean flipped, each enumerated value, an <code>unk_token</code> or <code>dropout</code> set, missing keys, empty Sequences) and {nbroken} broken files. Each of the {ncand} forms was put into that release's own empty tokenizer.json (indent 2) and loaded with <code>Tokenizer.from_str</code> in all {nv} releases: {nloads} loads. A load counts as "ignores a field" when the release writes the tokenizer back without it.</li>
<li><b>Whole files.</b> Eight tokenizers were built and saved the normal way (five with {newest}, two with 0.19.1, one with 0.14.1; seven of them trained on nine sentences) and five more files were made from them with the repairs on this page. All {e2e_files} were loaded with <code>Tokenizer.from_file</code> in all {nv} releases ({e2e_loads} loads). The checker's verdict matched in every case, the predicted message matched character for character, line and column included, in all {e2e_msgs} failures on 0.9.0 and later (0.8.0 and 0.8.1 report a position inside the section, which the checker does not predict), and all {e2e_ok} loads the checker calls "reads it fully" gave the ids of the release that saved the file for five test strings.</li>
<li><b>Not covered.</b> Release candidates, the Node and Rust packages, and files from the Hub (not reachable from the machine that ran this; the trained files stand in for them). A file can load and still tokenize differently between releases for reasons other than the file format.</li>
</ul>

<h2 id="faq">Questions</h2>
{faq_html}

<h2 id="sources">Sources</h2>
<ul>
<li><a href="https://pypi.org/project/tokenizers/#history">tokenizers on PyPI</a>: the {nv} releases installed and run; dates are PyPI upload dates.</li>
<li><a href="https://pypi.org/project/transformers/#history">transformers on PyPI</a>: the tokenizers requirement of each release.</li>
<li>huggingface/tokenizers, the changes behind the boundaries above: <a href="https://github.com/huggingface/tokenizers/pull/909">#909</a> merges as pairs and <a href="https://github.com/huggingface/tokenizers/pull/1595">#1595</a> better serialization errors (0.20.0), <a href="https://github.com/huggingface/tokenizers/pull/1476">#1476</a> Metaspace refactor (0.19.0), <a href="https://github.com/huggingface/tokenizers/pull/1504">#1504</a> ignore_merges serialization (0.19.1), <a href="https://github.com/huggingface/tokenizers/pull/1183">#1183</a> and <a href="https://github.com/huggingface/tokenizers/pull/1196">#1196</a> byte fallback and the new decoders (0.13.3), <a href="https://github.com/huggingface/tokenizers/pull/1217">#1217</a> Unigram byte fallback (0.14.0), <a href="https://github.com/huggingface/tokenizers/pull/1555">#1555</a> ByteLevel normalizer (0.20.0), <a href="https://github.com/huggingface/tokenizers/pull/1713">#1713</a> FixedLength (0.21.2), <a href="https://github.com/huggingface/tokenizers/pull/882">#882</a> and <a href="https://github.com/huggingface/tokenizers/pull/884">#884</a> Punctuation deserialization (0.11.3, 0.11.4).</li>
<li>Reports of the error without a version answer: <a href="https://discuss.huggingface.co/t/error-loading-tokenizer-data-did-not-match-any-variant-of-untagged-enum-modelwrapper-at-line-1251003-column-3/111124">Hugging Face forum, October 2024</a>, <a href="https://discuss.huggingface.co/t/load-tokenizer-from-file-exception-data-did-not-match-any-variant-of-untagged-enum-modelwrapper/25325">forum, November 2022 (tokenizers 0.13.1)</a>, <a href="https://huggingface.co/ibm-granite/granite-3.1-2b-instruct/discussions/2">granite-3.1-2b-instruct discussion, December 2024</a>.</li>
</ul>
<p>The same data as JSON: <a href="data.json">data.json</a>, licensed <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
<p class="note">Related: <a href="/en/transformers-import-name-version-lookup/">"cannot import name 'X' from 'transformers'"</a> &middot; <a href="/en/huggingface-hub-import-name-version-lookup/">"cannot import name 'cached_download' from 'huggingface_hub'"</a> &middot; <a href="/en/gguf-tokenizer-parity-check/">GGUF token ids that differ from Transformers</a> &middot; <a href="/en/python-version-ml-wheel-lookup/">which Python each ML package installs on</a>.</p>
</main>
"""
body = BODY.format(
    h1=esc(H1), tf_pairs=TF_PAIRS, published=PUBLISHED, today=TODAY, v0=V[0], newest=NEWEST, nv=NV, ncand=C["candidates"], nloads="{:,}".format(C["loads"]), last_tf=LAST_TF, ntf=C["transformers"],
    ex_buttons=ex_buttons, nforms=len(D["forms"]), wrap_head=th("section of tokenizer.json", "name in the message (releases that print it)"), wrap_rows=wrap_rows,
    npos_section="{:,}".format(npos["section"]), npos_eof="{:,}".format(npos["eof"]), n09="{:,}".format(N09),
    feat_head=th("section", "form in the file", "tokenizers from", "released", "transformers from", "the release before it says"), feat_rows=feat_rows, nseq=C["sequences"],
    pin_head=th("transformers", "first released", "requires tokenizers", "releases we ran in that range", "reads merges as pairs"), pin_rows=pin_html,
    nsaved=C["saved"], behave_head=th("the file sets", "input", "honoured from", "tokens before", "tokens from then on"), behave_rows=behave_rows,
    broken_head=th("section", "what is wrong", "0.19.1 says", "%s says" % NEWEST, "%s behaviour since" % NEWEST), broken_rows=broken_rows,
    d0=DATE[V[0]], dn=DATE[NEWEST], nvariants=C["variants"], nbroken=C["broken"], e2e_files=SUM["files"], e2e_loads=SUM["loads"], e2e_msgs=SUM["messages_checked"], e2e_ok=SUM["ok_loads"],
    faq_html=faq_html, snippet=esc(open(HERE + "/convert_snippet.py", encoding="utf-8").read().rstrip()))

page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
<meta name="description" content="%s">
<link rel="canonical" href="%s">
<style>
%s</style>
<script type="application/ld+json">%s</script>
</head>
<body>
%s<script type="application/json" id="data">%s</script>
<script>
%s</script>
</body>
</html>
""" % (esc(TITLE), esc(DESC), URL, STYLE, json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"), body, data_json, JS)

assert not re.search(r"[぀-ヿ㐀-鿿＀-￯]", page), "CJK text in the page"
assert page.count("<h1") == 1
os.makedirs(OUT, exist_ok=True)
open(OUT + "/index.html", "w", encoding="utf-8").write(page)
json.dump(D, open(OUT + "/data.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("index.html %d bytes, data.json %d bytes; title %d chars, description %d chars" % (len(page.encode()), os.path.getsize(OUT + "/data.json"), len(TITLE), len(DESC)))
