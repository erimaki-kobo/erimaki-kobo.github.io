"""Collect every distinct JSON form the releases wrote (saved/<v>.json) and add hand-made broken files.

usage: python3 -I build_candidates.py <versions.txt> <saved dir> <candidates.json>
candidates.json: [{"id": n, "section":..., "form":..., "kind": "saved"|"variant"|"broken", "label":..., "saved_by":[versions], "recipes":[...]}]
"""
import copy
import json
import sys

versions = [l.split()[0] for l in open(sys.argv[1]) if l.strip()]
saved = {v: json.load(open("%s/%s.json" % (sys.argv[2], v), encoding="utf-8")) for v in versions}
cands, index = [], {}


def canon(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


for v in versions:
    for f in saved[v]["forms"]:
        k = (f["section"], canon(f["form"]))
        if k not in index:
            index[k] = len(cands)
            cands.append({"id": len(cands), "section": f["section"], "form": f["form"], "kind": "saved", "saved_by": [], "recipes": []})
        c = cands[index[k]]
        c["saved_by"].append(v)
        if f["recipe"] not in c["recipes"]:
            c["recipes"].append(f["recipe"])


def form_of(v, recipe):
    for f in saved[v]["forms"]:
        if f["recipe"] == recipe:
            return copy.deepcopy(f["form"])
    raise KeyError((v, recipe))


def broken(section, label, form):
    cands.append({"id": len(cands), "section": section, "form": form, "kind": "broken", "label": label, "saved_by": [], "recipes": []})


# one-field variants of every saved form: flip each boolean, try each value of each enumerated field
ENUMS = {
    "prepend_scheme": ["always", "never", "first"],
    "behavior": ["Removed", "Isolated", "MergedWithPrevious", "MergedWithNext", "Contiguous"],
    "direction": ["Left", "Right"],
}
STRATEGY = {"truncation": ["LongestFirst", "OnlyFirst", "OnlySecond"]}
for c in list(cands):
    f = c["form"]
    if not isinstance(f, dict):
        continue
    for k, val in f.items():
        alts = []
        if isinstance(val, bool):
            alts = [not val]
        elif k == "strip_accents" and val is None:
            alts = [True, False]
        elif k == "unk_token" and val is None and c["section"] == "model" and "<unk>" in (f.get("vocab") or {}):
            alts = ["<unk>"]
        elif k == "dropout" and val is None:
            alts = [0.1]
        elif k in ENUMS and val in ENUMS[k]:
            alts = [x for x in ENUMS[k] if x != val]
        elif k == "strategy" and val in STRATEGY.get(c["section"], []):
            alts = [x for x in STRATEGY[c["section"]] if x != val]
        for a in alts:
            g = copy.deepcopy(f)
            g[k] = a
            kk = (c["section"], canon(g))
            if kk in index:
                continue
            index[kk] = len(cands)
            cands.append({"id": len(cands), "section": c["section"], "form": g, "kind": "variant", "saved_by": [], "recipes": [],
                          "label": "%s with %s=%s" % (c["recipes"][0], k, json.dumps(a))})

def variant(section, label, form):
    kk = (section, canon(form))
    if kk in index:
        return
    index[kk] = len(cands)
    cands.append({"id": len(cands), "section": section, "form": form, "kind": "variant", "label": label, "saved_by": [], "recipes": []})


# the bare containers, to tell "Sequence is not known" from "a member is not known"
for section, key in (("normalizer", "normalizers"), ("pre_tokenizer", "pretokenizers"), ("decoder", "decoders"), ("post_processor", "processors")):
    variant(section, "Sequence([])", {"type": "Sequence", key: []})

OLD, NEW = "0.19.1", versions[-1]
for tag, v in (("merges as strings", OLD), ("merges as pairs", NEW)):
    f = form_of(v, "BPE(vocab, merges)")
    g = copy.deepcopy(f)
    del g["vocab"]["ab"]
    broken("model", "BPE, %s: a merge names a token that is not in vocab" % tag, g)
    g = copy.deepcopy(f)
    del g["vocab"]
    broken("model", "BPE, %s: no vocab key" % tag, g)
    g = copy.deepcopy(f)
    del g["type"]
    variant("model", "BPE, %s, no type key" % tag, g)
    g = copy.deepcopy(f)
    g["vocab"]["abc"] = 4
    broken("model", "BPE, %s: two tokens share an id" % tag, g)
f = form_of(OLD, "BPE(vocab, merges)")
f["merges"] = ["a b c"]
broken("model", "BPE, merges as strings: a line with three parts", f)
f = form_of(OLD, "BPE(vocab, merges)")
f["merges"] = ["ab"]
broken("model", "BPE, merges as strings: a line with one part", f)
f = form_of(NEW, "BPE(vocab, merges)")
f["merges"] = [["a", "b", "c"]]
broken("model", "BPE, merges as pairs: an entry with three parts", f)
broken("model", "empty object", {})
for s in ("model", "normalizer", "pre_tokenizer", "decoder", "post_processor"):
    broken(s, "unknown type name", {"type": "NoSuchType"})
f = form_of(NEW, "Unigram(vocab)")
f["unk_id"] = 99
broken("model", "Unigram: unk_id past the end of vocab", f)
f = form_of(NEW, "Unigram(vocab)")
f["vocab"][1][1] = None
broken("model", "Unigram: a score is null (what NaN becomes in JSON)", f)
f = form_of(NEW, "Unigram(vocab)")
f["vocab"] = []
broken("model", "Unigram: empty vocab with unk_id 0", f)
for r in ("Unigram(vocab)", "WordPiece(vocab)", "WordLevel(vocab)"):
    f = form_of(NEW, r)
    del f["type"]
    variant("model", r.split("(")[0] + ", no type key", f)
f = form_of(NEW, "WordPiece(vocab)")
del f["vocab"]["[UNK]"]
broken("model", "WordPiece: unk_token is not in vocab", f)
f = form_of(NEW, "WordLevel(vocab)")
del f["vocab"]["<unk>"]
broken("model", "WordLevel: unk_token is not in vocab", f)
f = form_of(NEW, "TemplateProcessing()")
f["special_tokens"] = {}
broken("post_processor", "TemplateProcessing: a template names a special token that special_tokens lacks", f)
f = form_of(NEW, "Split(Regex, 'isolated')")
f["pattern"] = {"Regex": "(?<=a)(b"}
broken("pre_tokenizer", "Split: the regex does not compile", f)
f = form_of(NEW, "Precompiled(nmt_nfkc)")
f["precompiled_charsmap"] = "AAAA"
broken("normalizer", "Precompiled: charsmap is not a valid blob", f)

# a top-level key left out of the file (load_probe.py deletes the key named by "form")
for k in ("version", "truncation", "padding", "added_tokens", "normalizer", "pre_tokenizer", "post_processor", "decoder", "model"):
    variant("(missing)", "no %s key" % k, k)

json.dump(cands, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False)
print(len(cands), "candidates;", sum(c["kind"] == "variant" for c in cands), "variants,", sum(c["kind"] == "broken" for c in cands), "broken")
