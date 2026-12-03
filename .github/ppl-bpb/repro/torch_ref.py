"""Independent reference: recompute what llama-perplexity scores, in PyTorch, from the Hugging Face checkpoint.

It takes the token ids from llama.cpp's own tokenizer (so the tokenizer is not what is being tested), cuts them
into chunks the way tools/perplexity/perplexity.cpp does at b12925, and sums the negative log-likelihood of the
tokens we believe are scored:

  n_chunk = floor(n_tokens / n_ctx)                      the tail that does not fill a chunk is dropped
  chunk i = tokens[i*n_ctx : (i+1)*n_ctx]                its first token is replaced by BOS if the vocab adds BOS
  scored  = positions n_ctx/2 + 1 ... n_ctx - 1          n_ctx - 1 - n_ctx/2 tokens per chunk

If the PPL printed here equals llama-perplexity's "Final estimate", that reading of the source is right, and
the bytes that ppl2bpb.py assigns to the scored tokens are the right bytes.

usage: python torch_ref.py <hf model dir> <ids.json from llama-tokenize> <n_ctx> <bos id or -1> [max chunks]
"""
import json, math, sys
import torch
from transformers import AutoModelForCausalLM

d, ids_file, n_ctx, bos = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
ids = json.load(open(ids_file))
model = AutoModelForCausalLM.from_pretrained(d, dtype=torch.float64).eval()
first = n_ctx // 2
n_chunk = len(ids) // n_ctx
if len(sys.argv) > 5:
    n_chunk = min(n_chunk, int(sys.argv[5]))
nll, count = 0.0, 0
with torch.no_grad():
    for i in range(0, n_chunk, 2):
        xs = []
        for c in range(i, min(i + 2, n_chunk)):
            x = list(ids[c * n_ctx:(c + 1) * n_ctx])
            if bos >= 0:
                x[0] = bos
            xs.append(x)
        x = torch.tensor(xs)
        # logits at position p predict token p+1; scored targets are first+1 .. n_ctx-1
        lp = torch.log_softmax(model(input_ids=x).logits[:, first:n_ctx - 1, :], dim=-1)
        tgt = x[:, first + 1:]
        got = lp.gather(-1, tgt.unsqueeze(-1)).squeeze(-1)
        nll -= got.sum().item()
        count += tgt.numel()
print(json.dumps({"n_tokens": len(ids), "n_ctx": n_ctx, "n_chunk": n_chunk, "count": count, "nll_nats": nll,
                  "nats_per_token": nll / count, "ppl": math.exp(nll / count)}))
