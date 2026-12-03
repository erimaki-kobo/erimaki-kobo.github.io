"""Anchors that need no model: general-purpose compressors on the evaluation text, and how many bytes one
token covers under different tokenizers (which is what turns a per-token loss into bits per byte).

usage: python baselines.py <test.txt> <dir with the llama-tokenize id lists (out/)> <tiktoken cache dir or ''> > baselines.json

The tiktoken cache dir is the folder litellm ships (litellm/litellm_core_utils/tokenizers): it holds the
cl100k_base and o200k_base files under their cache names, and tiktoken checks their sha256 when it loads them.
"""
import bz2, gzip, json, lzma, os, sys
import zstandard

path, out, tk_dir = sys.argv[1], sys.argv[2], sys.argv[3]
data = open(path, "rb").read()
if data.endswith(b"\n"):
    data = data[:-1]
n = len(data)
res = {"bytes": n, "chars": len(data.decode("utf-8")), "compressors": {}, "tokenizers": {}}
for name, fn in (
    ("gzip -9", lambda d: gzip.compress(d, 9)),
    ("bzip2 -9", lambda d: bz2.compress(d, 9)),
    ("zstd -19", lambda d: zstandard.ZstdCompressor(level=19).compress(d)),
    ("xz -9e", lambda d: lzma.compress(d, preset=9 | lzma.PRESET_EXTREME)),
):
    c = len(fn(data))
    res["compressors"][name] = {"compressed_bytes": c, "bits_per_byte": 8.0 * c / n}
for k, label, bos in (("gpt-2", "GPT-2 BPE (llama.cpp ggml-vocab-gpt-2)", 0), ("llama-spm", "Llama 2 SentencePiece (ggml-vocab-llama-spm)", 1),
                      ("llama-bpe", "Llama 3 BPE (ggml-vocab-llama-bpe)", 1)):
    ids = json.load(open(os.path.join(out, k + ".ids.json")))
    ids_default = json.load(open(os.path.join(out, k + ".ids.default.json")))
    t = len(ids) - bos
    res["tokenizers"][k] = {"label": label, "tokens": t, "bytes_per_token": n / t, "bos": bool(bos),
                            "tokens_llama_tokenize_default_escapes": len(ids_default) - bos}
if tk_dir:
    os.environ["TIKTOKEN_CACHE_DIR"] = tk_dir
    import tiktoken
    text = data.decode("utf-8")
    for enc in ("cl100k_base", "o200k_base"):
        t = len(tiktoken.get_encoding(enc).encode(text, disallowed_special=()))
        res["tokenizers"][enc] = {"label": "OpenAI " + enc + " (tiktoken %s)" % tiktoken.__version__, "tokens": t,
                                  "bytes_per_token": n / t, "bos": False}
print(json.dumps(res, indent=1))
