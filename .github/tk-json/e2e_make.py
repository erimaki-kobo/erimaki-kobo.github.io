"""Make whole tokenizer.json files with one tokenizers release, the way a user would (train, save), plus the ids
the in-memory tokenizer gives for a few strings.

usage: python -I e2e_make.py <dir with a tokenizers release> <out dir> <set: new|v019|v014>
Writes <out dir>/<name>.json (Tokenizer.save, pretty) and <out dir>/<name>.truth.json.
"""
import json
import os
import sys

sys.path.insert(0, sys.argv[1])
import tokenizers  # noqa: E402
from tokenizers import Regex, Tokenizer, decoders, models, normalizers, pre_tokenizers, processors, trainers  # noqa: E402

OUT, SET = sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
CORPUS = [
    "The quick brown fox jumps over the lazy dog.", "Hello world, this is a test of the tokenizer.", "Tokenizers split text into tokens; models read ids.",
    "A naïve café serves crème brûlée in 2024 and 2025.", "def main(argv):\n    return len(argv) + 12345", "New York is not new, and York is old.",
    "special cases: don't, can't, it's, we'll, they've", "numbers 0 1 2 3 4 5 6 7 8 9 10 100 1000", "UPPER lower MiXeD case words Words WORDS",
] * 8
TEXTS = ["Hello world, this is a test.", "  leading spaces and  double", "naïve café 東京 \U0001F600", "the quick brown fox 12345", "don't stop"]


def finish(name, tok):
    tok.save(os.path.join(OUT, name + ".json"))
    truth = {"made_by": tokenizers.__version__, "texts": TEXTS, "ids": [tok.encode(t).ids for t in TEXTS], "decoded": [tok.decode(tok.encode(t).ids) for t in TEXTS]}
    json.dump(truth, open(os.path.join(OUT, name + ".truth.json"), "w"), ensure_ascii=True)


def train(tok, trainer):
    tok.train_from_iterator(CORPUS, trainer)
    return tok


if SET == "new":
    # 1. byte-level BPE, the GPT-2 layout
    t = Tokenizer(models.BPE())
    t.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    t.decoder = decoders.ByteLevel()
    t.post_processor = processors.ByteLevel(trim_offsets=False)
    train(t, trainers.BpeTrainer(vocab_size=400, special_tokens=["<|endoftext|>"], initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
    finish("bytelevel-bpe", t)
    # 2. byte-level BPE with a Split regex, ignore_merges and a Sequence post-processor
    t = Tokenizer(models.BPE(ignore_merges=True))
    t.pre_tokenizer = pre_tokenizers.Sequence([pre_tokenizers.Split(Regex(r"\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+| ?\p{L}+"), "isolated"),
                                               pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=False)])
    t.decoder = decoders.ByteLevel()
    train(t, trainers.BpeTrainer(vocab_size=400, special_tokens=["<|begin_of_text|>", "<|end_of_text|>"], initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
    t.post_processor = processors.Sequence([processors.ByteLevel(trim_offsets=False),
                                            processors.TemplateProcessing(single="<|begin_of_text|> $A", pair="<|begin_of_text|> $A <|begin_of_text|>:1 $B:1", special_tokens=[("<|begin_of_text|>", 0)])])
    finish("split-ignore-merges-bpe", t)
    # 3. BPE over a Prepend/Replace normalizer with byte fallback, the SentencePiece-BPE layout
    t = Tokenizer(models.BPE(unk_token="<unk>", fuse_unk=True, byte_fallback=True))
    t.normalizer = normalizers.Sequence([normalizers.Prepend("▁"), normalizers.Replace(" ", "▁")])
    t.decoder = decoders.Sequence([decoders.Replace("▁", " "), decoders.ByteFallback(), decoders.Fuse(), decoders.Strip(" ", 1, 0)])
    train(t, trainers.BpeTrainer(vocab_size=600, special_tokens=["<unk>", "<s>", "</s>"] + ["<0x%02X>" % b for b in range(256)]))
    t.post_processor = processors.TemplateProcessing(single="<s> $A", pair="<s> $A <s>:1 $B:1", special_tokens=[("<s>", 1)])
    finish("prepend-bytefallback-bpe", t)
    # 4. Unigram with Metaspace, the T5 layout
    t = Tokenizer(models.Unigram())
    t.normalizer = normalizers.Sequence([normalizers.Nmt(), normalizers.NFKC(), normalizers.Replace(Regex(" {2,}"), " ")])
    t.pre_tokenizer = pre_tokenizers.Metaspace()
    t.decoder = decoders.Metaspace()
    train(t, trainers.UnigramTrainer(vocab_size=300, special_tokens=["<pad>", "</s>", "<unk>"], unk_token="<unk>"))
    t.post_processor = processors.TemplateProcessing(single="$A </s>", pair="$A </s> $B </s>", special_tokens=[("</s>", 1)])
    finish("metaspace-unigram", t)
    # 5. WordPiece, the BERT layout, with truncation and padding switched on
    t = Tokenizer(models.WordPiece(unk_token="[UNK]"))
    t.normalizer = normalizers.BertNormalizer()
    t.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
    t.decoder = decoders.WordPiece()
    train(t, trainers.WordPieceTrainer(vocab_size=400, special_tokens=["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"]))
    t.post_processor = processors.TemplateProcessing(single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B:1 [SEP]:1", special_tokens=[("[CLS]", 2), ("[SEP]", 3)])
    t.enable_truncation(16)
    t.enable_padding(pad_id=0, pad_token="[PAD]", length=16)
    finish("bert-wordpiece", t)
elif SET == "v019":
    # 6. BPE trained without a pre-tokenizer: tokens contain spaces
    t = Tokenizer(models.BPE(unk_token="<unk>"))
    train(t, trainers.BpeTrainer(vocab_size=300, special_tokens=["<unk>"]))
    finish("space-tokens-bpe", t)
    # 6b. the smallest such file: one merge of "a" and " "
    t = Tokenizer(models.BPE({"a": 0, " ": 1, "b": 2, "a ": 3, "<unk>": 4, "c": 5}, [("a", " ")], unk_token="<unk>"))
    finish("space-token-small", t)
elif SET == "v014":
    # 7. Unigram with Metaspace(add_prefix_space=False), as tokenizers before 0.15 wrote it
    t = Tokenizer(models.Unigram())
    t.pre_tokenizer = pre_tokenizers.Metaspace(add_prefix_space=False)
    t.decoder = decoders.Metaspace(add_prefix_space=False)
    train(t, trainers.UnigramTrainer(vocab_size=300, special_tokens=["<unk>"], unk_token="<unk>"))
    finish("legacy-metaspace-unigram", t)
