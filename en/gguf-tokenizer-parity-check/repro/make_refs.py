#!/usr/bin/env python3
"""Rebuild Hugging Face tokenizers from llama.cpp's vocab-only GGUFs (models/ggml-vocab-*.gguf).

The container this was run in cannot reach huggingface.co, so the reference tokenizers are
reconstructions: the vocabulary, merges and scores are the real ones (read from the GGUF),
the pre-tokenizer rule is written here by hand. Each one is then checked against the token
ids in models/ggml-vocab-*.gguf.out, which llama.cpp generated with the original Hugging Face
tokenizer (check_refs.py). Only reconstructions that reproduce every line are used.

  python make_refs.py <llama.cpp dir> <out dir> bpe      # tokenizers / any transformers
  python make_refs.py <llama.cpp dir> <out dir> spm      # needs transformers 4.57.6 + sentencepiece
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tokcheck import read_gguf_metadata

src, out, what = sys.argv[1], sys.argv[2], sys.argv[3]
LLAMA3_RE = r"""(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+"""
QWEN2_RE = LLAMA3_RE.replace(r"\p{N}{1,3}", r"\p{N}")


def vocab(name):
    return read_gguf_metadata(os.path.join(src, "models", "ggml-vocab-%s.gguf" % name))


if what == "bpe":
    from tokenizers import Tokenizer, models, pre_tokenizers, decoders, normalizers, processors, Regex, AddedToken
    from transformers import PreTrainedTokenizerFast

    def bpe(name, regex, nfc, ignore_merges, bos, extra_kw, rename=None):
        md = vocab(name)
        toks, types = list(md["tokenizer.ggml.tokens"]), md["tokenizer.ggml.token_type"]
        for i, t in (rename or {}).items():
            assert toks[i].startswith("[PAD"), toks[i]
            toks[i] = t
        merges = [tuple(m.split(" ", 1)) for m in md["tokenizer.ggml.merges"]]
        tk = Tokenizer(models.BPE(vocab={t: i for i, t in enumerate(toks)}, merges=merges, ignore_merges=ignore_merges))
        if nfc:
            tk.normalizer = normalizers.NFC()
        tk.pre_tokenizer = pre_tokenizers.Sequence([
            pre_tokenizers.Split(Regex(regex), behavior="isolated", invert=False),
            pre_tokenizers.ByteLevel(add_prefix_space=False, trim_offsets=False, use_regex=False)])
        tk.decoder = decoders.ByteLevel(add_prefix_space=False, trim_offsets=False, use_regex=False)
        tk.add_special_tokens([AddedToken(t, special=True, normalized=False) for t, ty in zip(toks, types) if ty == 3])
        tk.add_tokens([AddedToken(t, special=False, normalized=False) for t in (rename or {}).values()])
        if bos:
            tk.post_processor = processors.TemplateProcessing(single=bos + " $A", pair=bos + " $A " + bos + " $B",
                                                              special_tokens=[(bos, tk.token_to_id(bos))])
        d = os.path.join(out, name)
        PreTrainedTokenizerFast(tokenizer_object=tk, **extra_kw).save_pretrained(d)
        print("wrote", d, len(toks))

    # Qwen3 names four of the Qwen2 placeholder ids; they are added tokens that are not "special"
    bpe("qwen2", QWEN2_RE, True, False, None, dict(eos_token="<|im_end|>", pad_token="<|endoftext|>"),
        rename={151665: "<tool_response>", 151666: "</tool_response>", 151667: "<think>", 151668: "</think>"})
    bpe("llama-bpe", LLAMA3_RE, False, True, "<|begin_of_text|>",
        dict(bos_token="<|begin_of_text|>", eos_token="<|end_of_text|>"))

if what == "spm":
    from sentencepiece import sentencepiece_model_pb2 as pb
    from transformers import LlamaTokenizer, LlamaTokenizerFast
    md = vocab("llama-spm")
    m = pb.ModelProto()
    for t, s, ty in zip(md["tokenizer.ggml.tokens"], md["tokenizer.ggml.scores"], md["tokenizer.ggml.token_type"]):
        p = m.pieces.add(); p.piece = t; p.score = s; p.type = ty   # GGUF token types use SentencePiece's numbers
    m.trainer_spec.model_type = 2  # BPE
    m.trainer_spec.byte_fallback = True
    m.trainer_spec.unk_id, m.trainer_spec.bos_id, m.trainer_spec.eos_id, m.trainer_spec.pad_id = 0, 1, 2, -1
    m.normalizer_spec.name = "identity"
    m.normalizer_spec.add_dummy_prefix = True
    m.normalizer_spec.remove_extra_whitespaces = False
    m.normalizer_spec.escape_whitespaces = True
    os.makedirs(out, exist_ok=True)
    mp = os.path.join(out, "llama-spm.model")
    open(mp, "wb").write(m.SerializeToString())
    for legacy in (False, True):
        d = os.path.join(out, "llama-spm-legacy-%s" % str(legacy).lower())
        slow = LlamaTokenizer(vocab_file=mp, legacy=legacy)
        fast = LlamaTokenizerFast(vocab_file=mp, legacy=legacy)
        probe = "</s> XML"
        print("legacy=%s slow %s fast %s" % (legacy, slow.encode(probe, add_special_tokens=False),
                                             fast.encode(probe, add_special_tokens=False)))
        fast.save_pretrained(d)
        print("wrote", d)
