"""Train a tiny causal LM on train.txt for a few minutes of CPU and save it in Hugging Face format.

The vocabularies are real: they come from llama.cpp's models/ggml-vocab-{gpt-2,llama-spm,llama-bpe}.gguf,
and the text is tokenized by llama.cpp's own llama-tokenize, so training and evaluation see the same ids.
The models are toys (2 layers); they exist to check the arithmetic and the token/byte accounting, not to be good.

usage: python train_toy.py <kind: gpt-2|llama-spm|llama-bpe> <llama.cpp dir> <data dir> <out dir> <seconds>
Resumable: re-running continues from <out dir>/ckpt.pt until <seconds> of training have been spent in total.
"""
import json, os, subprocess, sys, time
import numpy as np, torch, gguf
from transformers import GPT2Config, GPT2LMHeadModel, LlamaConfig, LlamaForCausalLM, PreTrainedTokenizerFast

kind, lcpp, data, out, budget = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5])
os.makedirs(out, exist_ok=True)
vocab_gguf = os.path.join(lcpp, "models", f"ggml-vocab-{kind}.gguf")
r = gguf.GGUFReader(vocab_gguf)


def strs(key):
    f = r.fields[key]
    return [bytes(f.parts[i]).decode("utf-8") for i in f.data]


toks = strs("tokenizer.ggml.tokens")
types = [int(r.fields["tokenizer.ggml.token_type"].parts[i][0]) for i in r.fields["tokenizer.ggml.token_type"].data]
V = len(toks)

# ---- tokenizer files the converter needs ----
if kind == "llama-spm":
    from sentencepiece import sentencepiece_model_pb2 as pb
    scores = [float(r.fields["tokenizer.ggml.scores"].parts[i][0]) for i in r.fields["tokenizer.ggml.scores"].data]
    m = pb.ModelProto()
    for t, s, ty in zip(toks, scores, types):
        p = m.pieces.add(); p.piece = t; p.score = s; p.type = ty
    m.trainer_spec.model_type = 2  # BPE, as in the original Llama tokenizer
    m.trainer_spec.byte_fallback = True
    m.trainer_spec.unk_id, m.trainer_spec.bos_id, m.trainer_spec.eos_id, m.trainer_spec.pad_id = 0, 1, 2, -1
    m.normalizer_spec.name = "identity"; m.normalizer_spec.add_dummy_prefix = True
    m.normalizer_spec.remove_extra_whitespaces = False; m.normalizer_spec.escape_whitespaces = True
    open(os.path.join(out, "tokenizer.model"), "wb").write(m.SerializeToString())
    json.dump({"tokenizer_class": "LlamaTokenizer", "bos_token": "<s>", "eos_token": "</s>", "unk_token": "<unk>",
               "add_bos_token": True, "add_eos_token": False}, open(os.path.join(out, "tokenizer_config.json"), "w"))
else:
    from tokenizers import Tokenizer, models, pre_tokenizers, decoders, processors, Regex, AddedToken
    merges = [tuple(x.split(" ", 1)) for x in strs("tokenizer.ggml.merges")]
    special = [t for t, ty in zip(toks, types) if ty == gguf.TokenType.CONTROL]
    if kind == "gpt-2":
        tk = Tokenizer(models.BPE(vocab={t: i for i, t in enumerate(toks)}, merges=merges))
        tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
        tk.decoder = decoders.ByteLevel()
        tk.add_special_tokens([AddedToken(t, special=True) for t in special])
        fast = PreTrainedTokenizerFast(tokenizer_object=tk, bos_token="<|endoftext|>", eos_token="<|endoftext|>")
    else:  # llama-bpe = the Llama 3 tokenizer
        RE = ("(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\\r\\n\\p{L}\\p{N}]?\\p{L}+|\\p{N}{1,3}| ?[^\\s\\p{L}\\p{N}]+[\\r\\n]*"
              "|\\s*[\\r\\n]+|\\s+(?!\\S)|\\s+")
        tk = Tokenizer(models.BPE(vocab={t: i for i, t in enumerate(toks) if t not in special}, merges=merges,
                                  ignore_merges=True))
        tk.pre_tokenizer = pre_tokenizers.Sequence([
            pre_tokenizers.Split(Regex(RE), behavior="isolated", invert=False),
            pre_tokenizers.ByteLevel(add_prefix_space=False, trim_offsets=True, use_regex=False)])
        tk.decoder = decoders.ByteLevel(add_prefix_space=True, trim_offsets=True, use_regex=True)
        tk.add_special_tokens([AddedToken(t, special=True) for t in special])
        tk.post_processor = processors.TemplateProcessing(
            single="<|begin_of_text|> $A", pair="<|begin_of_text|> $A <|begin_of_text|> $B",
            special_tokens=[("<|begin_of_text|>", toks.index("<|begin_of_text|>"))])
        fast = PreTrainedTokenizerFast(tokenizer_object=tk, bos_token="<|begin_of_text|>", eos_token="<|end_of_text|>")
    assert len(tk.get_vocab()) == V, (len(tk.get_vocab()), V)
    fast.save_pretrained(out)

# ---- token ids of the training text, from llama.cpp ----
ids_file = os.path.join(out, "train.ids.npy")
if not os.path.exists(ids_file):
    txt = subprocess.run([os.path.join(lcpp, "build/bin/llama-tokenize"), "-m", vocab_gguf, "-f", os.path.join(data, "train.txt"),
                          "--log-disable", "--ids", "--no-bos", "--no-escape", "--no-parse-special"], capture_output=True, check=True).stdout
    np.save(ids_file, np.array(json.loads(txt), dtype=np.int64))
ids = torch.from_numpy(np.load(ids_file))
print(kind, "vocab", V, "train tokens", len(ids), flush=True)

# ---- model ----
torch.manual_seed(0)
T = 128
if kind == "gpt-2":
    cfg = GPT2Config(vocab_size=V, n_positions=1024, n_ctx=1024, n_embd=128, n_layer=2, n_head=4, bos_token_id=50256, eos_token_id=50256,
                     resid_pdrop=0.0, embd_pdrop=0.0, attn_pdrop=0.0)
    model, bos = GPT2LMHeadModel(cfg), None
else:
    bos = 1 if kind == "llama-spm" else toks.index("<|begin_of_text|>")
    eos = 2 if kind == "llama-spm" else toks.index("<|end_of_text|>")
    h = 128 if kind == "llama-spm" else 64
    cfg = LlamaConfig(vocab_size=V, hidden_size=h, intermediate_size=2 * h, num_hidden_layers=2, num_attention_heads=4,
                      num_key_value_heads=4, max_position_embeddings=1024, bos_token_id=bos, eos_token_id=eos,
                      tie_word_embeddings=False)
    model = LlamaForCausalLM(cfg)
opt = torch.optim.AdamW(model.parameters(), lr=3e-3, weight_decay=0.0)
ck = os.path.join(out, "ckpt.pt")
spent, step, loss = 0.0, 0, None
if os.path.exists(ck):
    s = torch.load(ck)
    model.load_state_dict(s["model"]); opt.load_state_dict(s["opt"]); spent, step = s["spent"], s["step"]
B = 8
g = torch.Generator().manual_seed(1000 + step)
model.train()
t0 = time.time()
total = budget
while spent + (time.time() - t0) < total:
    frac = (spent + time.time() - t0) / total
    for pg in opt.param_groups:
        pg["lr"] = 3e-3 * min(1.0, (step + 1) / 30) * (0.1 + 0.9 * (1 - frac))
    st = torch.randint(0, len(ids) - T - 1, (B,), generator=g)
    x = torch.stack([ids[s:s + T] for s in st])
    if bos is not None:
        x[:, 0] = bos  # llama-perplexity puts BOS at the start of every chunk
    loss = model(input_ids=x, labels=x).loss
    opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
    step += 1
    if step % 50 == 0:
        print(step, f"{loss.item():.3f}", f"{spent + time.time() - t0:.0f}s", flush=True)
spent += time.time() - t0
torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "spent": spent, "step": step}, ck)
model.eval()
model.save_pretrained(out, safe_serialization=True)
print("saved", out, "steps", step, "seconds", round(spent), "last loss", None if loss is None else round(loss.item(), 3))
