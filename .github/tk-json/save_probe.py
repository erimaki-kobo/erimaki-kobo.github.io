"""Run inside one tokenizers release: build every component this release can build and print the JSON it writes.

usage: python -I save_probe.py <dir with this tokenizers release> <charsmap.json> <tmp dir> <out.json>
(old releases print "Ignored unknown kwarg" on stdout, so the result goes to a file)
Writes one JSON object: {"version":..., "classes":{module:[names]}, "base":<tokenizer.json of an empty BPE>,
                         "forms":[{"section":..., "recipe":..., "form":<json>}], "failed":[recipe,...]}
A recipe is a list of ways to call the constructor (the Python signatures changed over the years); the first
that works is used. A recipe that no call satisfies is listed in "failed": this release cannot build it.
"""
import base64
import json
import os
import sys

sys.path.insert(0, sys.argv[1])
import tokenizers  # noqa: E402
from tokenizers import Tokenizer, decoders, models, normalizers, pre_tokenizers, processors  # noqa: E402

try:
    from tokenizers import Regex
except ImportError:
    Regex = None
try:
    from tokenizers import AddedToken
except ImportError:
    AddedToken = None

CHARSMAP = base64.b64decode(json.load(open(sys.argv[2]))["charsmap_b64"])
TMP = sys.argv[3]
os.makedirs(TMP, exist_ok=True)

BPE_VOCAB = {"a": 0, "b": 1, "ab": 2, "<unk>": 3, "c": 4, "abc": 5}
BPE_MERGES = [("a", "b"), ("ab", "c")]
SP_VOCAB = {"a": 0, " ": 1, "b": 2, "a ": 3, "<unk>": 4}
SP_MERGES = [("a", " ")]
WP_VOCAB = {"[UNK]": 0, "a": 1, "##b": 2}
WL_VOCAB = {"<unk>": 0, "a": 1}
UNI_VOCAB = [("<unk>", 0.0), ("a", -1.0), ("b", -2.0)]


def _files(vocab, merges, tag):
    vf = os.path.join(TMP, tag + "-vocab.json")
    json.dump(vocab, open(vf, "w"))
    mf = os.path.join(TMP, tag + "-merges.txt")
    with open(mf, "w") as f:
        f.write("#version: 0.2\n")
        for a, b in merges or []:
            f.write("%s %s\n" % (a, b))
    return vf, mf


def bpe(vocab=BPE_VOCAB, merges=BPE_MERGES, tag="bpe", **kw):
    def new():
        return models.BPE(dict(vocab), list(merges), **kw)

    def old():
        vf, mf = _files(vocab, merges, tag)
        return models.BPE(vf, mf, **kw)

    return [new, old]


def wordpiece(**kw):
    def new():
        return models.WordPiece(dict(WP_VOCAB), **kw)

    def old():
        vf = os.path.join(TMP, "wp-vocab.txt")
        open(vf, "w").write("\n".join(sorted(WP_VOCAB, key=WP_VOCAB.get)) + "\n")
        return models.WordPiece(vf, **kw)

    return [new, old]


def wordlevel(**kw):
    def new():
        return models.WordLevel(dict(WL_VOCAB), **kw)

    def old():
        vf = os.path.join(TMP, "wl-vocab.json")
        json.dump(WL_VOCAB, open(vf, "w"))
        return models.WordLevel(vf, **kw)

    return [new, old]


def rx(p):
    if Regex is None:
        raise RuntimeError("no Regex")
    return Regex(p)


N, P, D, PP = normalizers, pre_tokenizers, decoders, processors
TEMPLATE = dict(single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B:1 [SEP]:1", special_tokens=[("[CLS]", 0), ("[SEP]", 1)])
BEHAVIORS = ["removed", "isolated", "merged_with_previous", "merged_with_next", "contiguous"]

R = []  # (section, recipe name, [callables])


def add(section, name, *calls):
    R.append((section, name, list(calls)))


# ---- models
add("model", "BPE()", lambda: models.BPE(), lambda: models.BPE.empty())
add("model", "BPE(vocab, merges)", *bpe())
add("model", "BPE(unk_token)", *bpe(unk_token="<unk>"))
add("model", "BPE(dropout=0.1)", *bpe(dropout=0.1))
add("model", "BPE(continuing_subword_prefix)", lambda: models.BPE(continuing_subword_prefix="##"))
add("model", "BPE(end_of_word_suffix)", *bpe(end_of_word_suffix="</w>"))
add("model", "BPE(fuse_unk=True)", *bpe(unk_token="<unk>", fuse_unk=True))
add("model", "BPE(byte_fallback=True)", *bpe(unk_token="<unk>", byte_fallback=True))
add("model", "BPE(ignore_merges=True)", *bpe(ignore_merges=True))
add("model", "BPE(a token that contains a space)", *bpe(SP_VOCAB, SP_MERGES, "sp"))
add("model", "WordPiece(vocab)", *wordpiece(unk_token="[UNK]"))
add("model", "WordPiece(max_input_chars_per_word=50)", *wordpiece(unk_token="[UNK]", max_input_chars_per_word=50))
add("model", "WordPiece(continuing_subword_prefix)", *wordpiece(unk_token="[UNK]", continuing_subword_prefix="@@"))
add("model", "WordLevel(vocab)", *wordlevel(unk_token="<unk>"))
add("model", "Unigram(vocab)", lambda: models.Unigram(list(UNI_VOCAB), 0), lambda: models.Unigram(list(UNI_VOCAB)))
add("model", "Unigram(byte_fallback=True)", lambda: models.Unigram(list(UNI_VOCAB), 0, True))

# ---- normalizers
add("normalizer", "BertNormalizer()", lambda: N.BertNormalizer())
add("normalizer", "BertNormalizer(all flags set)", lambda: N.BertNormalizer(clean_text=False, handle_chinese_chars=False, strip_accents=True, lowercase=False))
for n in ("NFD", "NFC", "NFKD", "NFKC", "Lowercase", "StripAccents", "Nmt", "ByteLevel"):
    add("normalizer", n + "()", (lambda n=n: getattr(N, n)()))
add("normalizer", "Strip()", lambda: N.Strip())
add("normalizer", "Strip(left=True, right=False)", lambda: N.Strip(left=True, right=False))
add("normalizer", "Replace(string)", lambda: N.Replace("a", "b"))
add("normalizer", "Replace(Regex)", lambda: N.Replace(rx("a+"), "b"))
add("normalizer", "Prepend()", lambda: N.Prepend("▁"), lambda: N.Prepend(prepend="▁"))
add("normalizer", "Precompiled(nmt_nfkc)", lambda: N.Precompiled(CHARSMAP))
add("normalizer", "Sequence([NFD, Lowercase])", lambda: N.Sequence([N.NFD(), N.Lowercase()]))
add("normalizer", "Sequence([Prepend, Replace])", lambda: N.Sequence([N.Prepend("▁"), N.Replace(" ", "▁")]))
add("normalizer", "Sequence([NFC, ByteLevel])", lambda: N.Sequence([N.NFC(), N.ByteLevel()]))

# ---- pre-tokenizers
for n in ("BertPreTokenizer", "Whitespace", "WhitespaceSplit", "UnicodeScripts"):
    add("pre_tokenizer", n + "()", (lambda n=n: getattr(P, n)()))
add("pre_tokenizer", "ByteLevel()", lambda: P.ByteLevel())
add("pre_tokenizer", "ByteLevel(add_prefix_space=False)", lambda: P.ByteLevel(add_prefix_space=False))
add("pre_tokenizer", "ByteLevel(use_regex=False)", lambda: P.ByteLevel(add_prefix_space=False, use_regex=False))
add("pre_tokenizer", "ByteLevel(trim_offsets=False)", lambda: P.ByteLevel(add_prefix_space=False, trim_offsets=False))
add("pre_tokenizer", "CharDelimiterSplit('x')", lambda: P.CharDelimiterSplit("x"))
add("pre_tokenizer", "Metaspace()", lambda: P.Metaspace())
add("pre_tokenizer", "Metaspace(add_prefix_space=False)", lambda: P.Metaspace(add_prefix_space=False))
for s in ("always", "never", "first"):
    add("pre_tokenizer", "Metaspace(prepend_scheme='%s')" % s, (lambda s=s: P.Metaspace(prepend_scheme=s)))
add("pre_tokenizer", "Metaspace(split=False)", lambda: P.Metaspace(split=False))
add("pre_tokenizer", "Metaspace(replacement='_')", lambda: P.Metaspace(replacement="_"))
add("pre_tokenizer", "Punctuation()", lambda: P.Punctuation())
for b in BEHAVIORS:
    add("pre_tokenizer", "Punctuation(behavior='%s')" % b, (lambda b=b: P.Punctuation(behavior=b)), (lambda b=b: P.Punctuation(b)))
add("pre_tokenizer", "Digits()", lambda: P.Digits())
add("pre_tokenizer", "Digits(individual_digits=True)", lambda: P.Digits(individual_digits=True), lambda: P.Digits(True))
for b in BEHAVIORS:
    add("pre_tokenizer", "Split(string, '%s')" % b, (lambda b=b: P.Split(" ", b)))
    add("pre_tokenizer", "Split(Regex, '%s')" % b, (lambda b=b: P.Split(rx("\\s+"), b)))
add("pre_tokenizer", "Split(Regex, 'isolated', invert=True)", lambda: P.Split(rx("\\w+"), "isolated", invert=True), lambda: P.Split(rx("\\w+"), "isolated", True))
add("pre_tokenizer", "FixedLength(5)", lambda: P.FixedLength(5), lambda: P.FixedLength(length=5))
add("pre_tokenizer", "Sequence([Whitespace, Digits])", lambda: P.Sequence([P.Whitespace(), P.Digits()]))
add("pre_tokenizer", "Sequence([Split(Regex), ByteLevel])", lambda: P.Sequence([P.Split(rx("\\s+"), "isolated"), P.ByteLevel(add_prefix_space=False, use_regex=False)]))
add("pre_tokenizer", "Sequence([Whitespace, FixedLength])", lambda: P.Sequence([P.Whitespace(), P.FixedLength(5)]))

# ---- decoders
add("decoder", "ByteLevel()", lambda: D.ByteLevel())
add("decoder", "WordPiece()", lambda: D.WordPiece())
add("decoder", "WordPiece(prefix='@@', cleanup=False)", lambda: D.WordPiece(prefix="@@", cleanup=False))
add("decoder", "Metaspace()", lambda: D.Metaspace())
add("decoder", "Metaspace(add_prefix_space=False)", lambda: D.Metaspace(add_prefix_space=False))
for s in ("always", "never", "first"):
    add("decoder", "Metaspace(prepend_scheme='%s')" % s, (lambda s=s: D.Metaspace(prepend_scheme=s)))
add("decoder", "Metaspace(split=False)", lambda: D.Metaspace(split=False))
add("decoder", "BPEDecoder()", lambda: D.BPEDecoder())
add("decoder", "BPEDecoder(suffix='</x>')", lambda: D.BPEDecoder(suffix="</x>"))
add("decoder", "CTC()", lambda: D.CTC())
add("decoder", "CTC(cleanup=False)", lambda: D.CTC(pad_token="[P]", word_delimiter_token="/", cleanup=False))
add("decoder", "Replace(string)", lambda: D.Replace("a", "b"))
add("decoder", "Replace(Regex)", lambda: D.Replace(rx("a+"), "b"))
add("decoder", "Fuse()", lambda: D.Fuse())
add("decoder", "ByteFallback()", lambda: D.ByteFallback())
add("decoder", "Strip()", lambda: D.Strip())
add("decoder", "Strip(' ', 1, 0)", lambda: D.Strip(" ", 1, 0), lambda: D.Strip(content=" ", left=1, right=0), lambda: D.Strip(content=" ", start=1, stop=0))
add("decoder", "Sequence([Replace, ByteFallback, Fuse, Strip])", lambda: D.Sequence([D.Replace("▁", " "), D.ByteFallback(), D.Fuse(), D.Strip(" ", 1, 0)]))
add("decoder", "Sequence([Replace, ByteFallback, Fuse])", lambda: D.Sequence([D.Replace("▁", " "), D.ByteFallback(), D.Fuse()]))
add("decoder", "Sequence([WordPiece, CTC])", lambda: D.Sequence([D.WordPiece(), D.CTC()]))

# ---- post-processors
add("post_processor", "BertProcessing()", lambda: PP.BertProcessing(("[SEP]", 1), ("[CLS]", 0)))
add("post_processor", "RobertaProcessing()", lambda: PP.RobertaProcessing(("</s>", 2), ("<s>", 0)))
add("post_processor", "RobertaProcessing(trim_offsets=False, add_prefix_space=False)", lambda: PP.RobertaProcessing(("</s>", 2), ("<s>", 0), trim_offsets=False, add_prefix_space=False))
add("post_processor", "ByteLevel()", lambda: PP.ByteLevel())
add("post_processor", "ByteLevel(trim_offsets=False)", lambda: PP.ByteLevel(trim_offsets=False))
add("post_processor", "TemplateProcessing()", lambda: PP.TemplateProcessing(**TEMPLATE))
add("post_processor", "Sequence([ByteLevel, TemplateProcessing])", lambda: PP.Sequence([PP.ByteLevel(trim_offsets=False), PP.TemplateProcessing(**TEMPLATE)]))

SETTERS = {"normalizer": "normalizer", "pre_tokenizer": "pre_tokenizer", "decoder": "decoder", "post_processor": "post_processor"}


def empty_tok():
    for c in (lambda: models.BPE(), lambda: models.BPE.empty()):
        try:
            return Tokenizer(c())
        except Exception:
            pass
    raise RuntimeError("cannot build an empty BPE")


def dump(tok):
    return json.loads(tok.to_str())


out = {"version": tokenizers.__version__, "python": sys.version.split()[0], "forms": [], "failed": [], "classes": {}}
for m in (models, normalizers, pre_tokenizers, decoders, processors):
    out["classes"][m.__name__.split(".")[-1]] = sorted(n for n in dir(m) if n[0].isupper() and isinstance(getattr(m, n), type))
out["base"] = dump(empty_tok())

for section, name, calls in R:
    done = False
    for c in calls:
        try:
            obj = c()
            if section == "model":
                tok = Tokenizer(obj)
            else:
                tok = empty_tok()
                setattr(tok, SETTERS[section], obj)
            form = dump(tok)[section]
        except BaseException as e:  # pyo3 panics are BaseException
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            continue
        out["forms"].append({"section": section, "recipe": name, "form": form})
        done = True
        break
    if not done:
        out["failed"].append(section + ": " + name)


# ---- top-level settings
def top(section, name, fn):
    try:
        tok = empty_tok()
        fn(tok)
        out["forms"].append({"section": section, "recipe": name, "form": dump(tok)[section]})
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        out["failed"].append(section + ": " + name)


top("truncation", "enable_truncation(128)", lambda t: t.enable_truncation(128))
top("truncation", "enable_truncation(128, stride=8, strategy='only_first')", lambda t: t.enable_truncation(128, stride=8, strategy="only_first"))
top("truncation", "enable_truncation(128, strategy='only_second')", lambda t: t.enable_truncation(128, strategy="only_second"))
top("truncation", "enable_truncation(128, direction='left')", lambda t: t.enable_truncation(128, direction="left"))
top("padding", "enable_padding()", lambda t: t.enable_padding())
top("padding", "enable_padding(direction='left', length=16)", lambda t: t.enable_padding(direction="left", length=16))
top("padding", "enable_padding(pad_to_multiple_of=8)", lambda t: t.enable_padding(pad_to_multiple_of=8))
top("added_tokens", "add_special_tokens(['<s>'])", lambda t: t.add_special_tokens(["<s>"]))
top("added_tokens", "add_tokens(['new'])", lambda t: t.add_tokens(["new"]))
top("added_tokens", "add_tokens([AddedToken(all flags)])", lambda t: t.add_tokens([AddedToken("new", single_word=True, lstrip=True, rstrip=True, normalized=False)]))
top("added_tokens", "add_special_tokens([AddedToken(special=True)])", lambda t: t.add_special_tokens([AddedToken("<s>", special=True)]))

json.dump(out, open(sys.argv[4], "w", encoding="utf-8"), ensure_ascii=False)
