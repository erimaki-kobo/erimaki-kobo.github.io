"""Write a small byte-level BPE Hugging Face tokenizer to DIR without network access.
It is trained on the Python standard library's own .py files, and " tok" (the mock server's
output chunk) is one token, so each streamed chunk counts as exactly one output token.
Benchmark tools need a tokenizer to build prompts; this lets them run fully offline."""
import glob, json, os, sys, sysconfig
from tokenizers import Tokenizer, models, pre_tokenizers, decoders, trainers

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
files = sorted(glob.glob(os.path.join(sysconfig.get_paths()["stdlib"], "*.py")))[:200]
def corpus():
    for f in files:
        with open(f, encoding="utf-8", errors="ignore") as fh:
            yield fh.read()
    for _ in range(2000):
        yield " tok" * 64
tk = Tokenizer(models.BPE())
tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
tk.decoder = decoders.ByteLevel()
tk.train_from_iterator(corpus(), trainers.BpeTrainer(
    vocab_size=8000, special_tokens=["<|endoftext|>"],
    initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
tk.save(os.path.join(out, "tokenizer.json"))
json.dump({"tokenizer_class": "PreTrainedTokenizerFast", "model_max_length": 1 << 20,
           "bos_token": "<|endoftext|>", "eos_token": "<|endoftext|>", "unk_token": "<|endoftext|>",
           "chat_template": "{% for m in messages %}{{ m['content'] }}\n{% endfor %}"},
          open(os.path.join(out, "tokenizer_config.json"), "w"))
json.dump({"model_type": "gpt2", "vocab_size": tk.get_vocab_size(), "n_positions": 1 << 20,
           "bos_token_id": 0, "eos_token_id": 0},
          open(os.path.join(out, "config.json"), "w"))
assert tk.encode(" tok" * 5).ids == [tk.token_to_id("Ġtok")] * 5
print("wrote", out, "vocab", tk.get_vocab_size())
