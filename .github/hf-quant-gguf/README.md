# hf-quantized-checkpoint-to-gguf-lookup

Page: https://erimaki-kobo.github.io/en/hf-quantized-checkpoint-to-gguf-lookup/ (published 2026-11-30, drafted 2026-11-28)

The repro (make_ckpts.py, run_matrix.sh, check_gguf.py, run_runtime.sh, results.jsonl with all 682 conversions, test_page.js)
lives in the project docs at claude/en/drafts/hf-quantized-checkpoint-to-gguf-lookup/ (repro/README.md has the steps).

To add a new llama.cpp build: run repro step 2 for it, then `node test_page.js index.html OUT` must print `0 mismatches`;
if not, move the breakpoints `B` and the per-format functions in the page script.

2026-11-30 re-check: `git diff 3cadf644b b12849 -- conversion/base.py` is empty, so the page's b12830 answers hold for b12849.
Master after b12849 adds a warning for per-channel FP8 that is dequantized (PR #33312, 2026-11-29); update the "Silent outcomes"
bullet once it is in a release tag.
