# en/perplexity-bits-per-byte-check: how the page is built

The page is `template.html` filled in by `build_page.py` from `repro/results.json`. `ppl2bpb.py` (the script readers
download) lives next to the page in `en/perplexity-bits-per-byte-check/`.

## Rebuild the page only (seconds)

```
python3 -I .github/ppl-bpb/build_page.py .github/ppl-bpb/repro/results.json en/perplexity-bits-per-byte-check <today> 2026-12-02
node .github/ppl-bpb/test_page.js en/perplexity-bits-per-byte-check .github/ppl-bpb/repro/results.json
```

`build_page.py` asserts what the text claims (perplexity order A < B < C but bits-per-byte order B < C < A, llama.cpp and
PyTorch agree to 5e-6, the scored share is 49-50%, the whole-file shortcut is within 1%, ...). If a re-measurement breaks
one, the build stops: rewrite the sentence in `template.html`, then the assert.
`test_page.js` must end with `0 failures` (52 checks and 8,640 renders on 2026-12-02).

## Re-measure (about 45 minutes on 2 CPU cores; no GPU, no Hugging Face access needed)

Run from a scratch directory `W`, not from the repository. Network: github.com and pypi.org only.

```
git clone --depth 1 -b <tag> https://github.com/ggml-org/llama.cpp && cd llama.cpp        # b12925 was used
cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build -j2 --target llama-perplexity llama-tokenize                           # ~3 min
git clone --depth 1 -b v3.14.0 https://github.com/python/cpython
uv venv -p 3.13 venv && uv pip install -p venv/bin/python torch transformers tokenizers numpy sentencepiece protobuf zstandard tiktoken ./llama.cpp/gguf-py
venv/bin/python repro/prep_data.py cpython data                                            # test.txt sha256 d423e1a6...
for k in gpt-2 llama-spm llama-bpe; do
  venv/bin/python repro/train_toy.py $k llama.cpp data toys/$k 255                         # 255 s each; resumable
  venv/bin/python llama.cpp/convert_hf_to_gguf.py toys/$k --outtype f32 --outfile gguf/$k.gguf
done
bash repro/run_matrix.sh llama.cpp toys gguf data out <path>/ppl2bpb.py venv/bin/python   # ~25 min; resumable, re-run until all lines print
# tiktoken encodings without network: unpack litellm's wheel and point at litellm/litellm_core_utils/tokenizers
venv/bin/python repro/baselines.py data/test.txt out <litellm tokenizers dir> > out/baselines.json
venv/bin/python repro/collect.py out llama.cpp toys > repro/results.json
```

Training is time-boxed, so the toys (and every perplexity) differ from run to run; the token counts, chunk counts,
tokenizer table and compressor table do not. The agreement between `llama-perplexity` and `torch_ref.py` is the point.

Notes:
- `torch_ref.py` runs float64 with 2 chunks per batch; the 128k-vocabulary toy at n_ctx 1024 needs about 4 GB.
- The converter recognizes the rebuilt tokenizers (its chkhsh check passes) because `train_toy.py` rebuilds them from
  llama.cpp's own `models/ggml-vocab-*.gguf`.
- Hand-copied facts live at the top of `build_page.py` (`PILE`, `OPENAI_VALUES`) and in `template.html` (the OpenAI table,
  the lm-eval and llama-server bullets). They were read on 2026-12-02.

## When to rebuild

- llama.cpp changes `tools/perplexity/perplexity.cpp` (`first = n_ctx/2`, `count += n_ctx - first - 1`, `params.escape = false`,
  the "Final estimate" line) or `llama-tokenize`'s output format or defaults: re-run the matrix on the new tag and update `ppl2bpb.py`.
- OpenAI states the log base, tokenizer or dataset of its log-perplexity figures: rewrite the "Can I compare" section.
- llama-server starts accepting `echo` on `/v1/completions`: rewrite that bullet.
