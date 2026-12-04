"""Run inside one tokenizers release: load small tokenizers whose result depends on one field, and print the tokens
(or, where the input is a list of ids, the decoded string).

usage: python -I behave_probe.py <dir with this tokenizers release> <saved/<v>.json of this release> <out.json>
Shows that a release which reads a file but does not know a field tokenizes differently from one that knows it.
The first six use forms every release since 0.9 can parse (merges as strings).
"""
import copy
import json
import sys

sys.path.insert(0, sys.argv[1])
from tokenizers import Tokenizer  # noqa: E402

base = json.load(open(sys.argv[2], encoding="utf-8"))["base"]
BPE = {"type": "BPE", "dropout": None, "unk_token": None, "continuing_subword_prefix": None, "end_of_word_suffix": None, "fuse_unk": False}
CASES = {
    "ignore_merges": ({"model": dict(BPE, ignore_merges=True, vocab={"a": 0, "b": 1, "c": 2, "bc": 3, "abc": 4}, merges=["b c"])}, "abc"),
    "byte_fallback (BPE)": ({"model": dict(BPE, unk_token="<unk>", byte_fallback=True, vocab={"a": 0, "<unk>": 1, "<0xC3>": 2, "<0xA9>": 3}, merges=[])}, "aé"),
    "byte_fallback (Unigram)": ({"model": {"type": "Unigram", "unk_id": 0, "vocab": [["<unk>", 0.0], ["a", -1.0], ["<0xC3>", -2.0], ["<0xA9>", -2.0]], "byte_fallback": True}}, "aé"),
    "use_regex": ({"pre_tokenizer": {"type": "ByteLevel", "add_prefix_space": False, "trim_offsets": True, "use_regex": False},
                   "model": dict(BPE, vocab={"a": 0, "Ġ": 1, "b": 2, "Ġb": 3, "aĠ": 4}, merges=["a Ġ"])}, "a b"),
    "prepend_scheme": ({"pre_tokenizer": {"type": "Metaspace", "replacement": "▁", "add_prefix_space": True, "prepend_scheme": "never"},
                        "model": {"type": "WordLevel", "vocab": {"▁a": 0, "a": 1, "<unk>": 2, "▁b": 3}, "unk_token": "<unk>"}}, "a b"),
    "truncation direction": ({"truncation": {"direction": "Left", "max_length": 2, "strategy": "LongestFirst", "stride": 0},
                              "pre_tokenizer": {"type": "Whitespace"},
                              "model": {"type": "WordLevel", "vocab": {"a": 0, "b": 1, "c": 2, "<unk>": 3}, "unk_token": "<unk>"}}, "a b c"),
}
WL = {"type": "WordLevel", "vocab": {"\u2581a": 0, "a": 1, "<unk>": 2, "\u2581b": 3}, "unk_token": "<unk>"}
for label, fields in (("Metaspace legacy form, add_prefix_space false", {"add_prefix_space": False}),
                      ("Metaspace as 0.15 wrote it, add_prefix_space false + prepend_scheme always", {"add_prefix_space": False, "prepend_scheme": "always"}),
                      ("Metaspace repaired, add_prefix_space false + prepend_scheme never", {"add_prefix_space": False, "prepend_scheme": "never"}),
                      ("Metaspace legacy form, add_prefix_space true", {"add_prefix_space": True})):
    m = dict({"type": "Metaspace", "replacement": "\u2581"}, **fields)
    CASES[label + " (pre_tokenizer)"] = ({"pre_tokenizer": m, "model": WL}, "a b")
    CASES[label + " (decoder)"] = ({"decoder": m, "model": WL}, [0, 3])
out = {}
for name, (parts, text) in CASES.items():
    obj = copy.deepcopy(base)
    obj.update(parts)
    try:
        tok = Tokenizer.from_str(json.dumps(obj, indent=2, ensure_ascii=False))
        if isinstance(text, list):
            out[name] = {"text": text, "tokens": [repr(tok.decode(text))]}
        else:
            out[name] = {"text": text, "tokens": tok.encode(text).tokens}
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        out[name] = {"text": text, "error": "%s: %s" % (type(e).__name__, e)}
json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False)
