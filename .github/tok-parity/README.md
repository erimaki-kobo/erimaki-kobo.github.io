# gguf-tokenizer-parity-check

Source of https://erimaki-kobo.github.io/en/gguf-tokenizer-parity-check/ (published 2026-12-01).

- `build_page.py` builds `index.html` from the measured results. Sentences that depend on a result are guarded by asserts.
- `style.css` is the page style (same as the other check pages).
- The measured data and the scripts that produce it are published next to the page: `en/gguf-tokenizer-parity-check/repro/` and `tokcheck.py`.

## Rebuild the page only (seconds)

    python3 .github/tok-parity/build_page.py en/gguf-tokenizer-parity-check

## Rerun the measurements (about 40 minutes on 2 cores, most of it building llama.cpp twice)

Needs github.com and pypi.org. huggingface.co is not needed: the Hugging Face tokenizers are rebuilt from llama.cpp's vocabulary files.

    git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp && git checkout b12899
    cmake -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF -DGGML_NATIVE=OFF -DBUILD_SHARED_LIBS=OFF
    cmake --build build --target llama-tokenize -j2            # about 8 minutes
    git worktree add ../wold b12738                              # second build, same commands in ../wold
    uv venv venv --python 3.12 && uv pip install --python venv/bin/python tokenizers transformers sentencepiece protobuf
    uv venv venv457 --python 3.12 && uv pip install --python venv457/bin/python "transformers==4.57.6" sentencepiece "protobuf>=5"
    R=en/gguf-tokenizer-parity-check/repro
    venv/bin/python $R/make_refs.py llama.cpp refs bpe
    venv457/bin/python $R/make_refs.py llama.cpp refs spm
    venv/bin/python $R/check_refs.py hf llama.cpp qwen2 refs/qwen2            # must print 47/47
    venv/bin/python $R/check_refs.py hf llama.cpp llama-bpe refs/llama-bpe    # must print 47/47
    # reference set: every vocabulary file that has .inp/.out, both builds -> inp_out.txt ("BUILD NAME bin: n/n same as .out")
    venv/bin/python $R/check_refs.py bin llama.cpp NAME llama.cpp/build/bin/llama-tokenize
    # fault injection, about 12 minutes; rerun the same command if it is interrupted (finished cases are kept)
    venv/bin/python $R/run_matrix.py llama.cpp refs mx venv/bin/python venv457/bin/python \
        b12899=llama.cpp/build/bin/llama-tokenize b12738=wold/build/bin/llama-tokenize
    cp mx/results.jsonl $R/ && python3 .github/tok-parity/build_page.py en/gguf-tokenizer-parity-check

The slow `LlamaTokenizer(legacy=True)` of transformers 4.57.6 is the SentencePiece reference (it reproduces the `.out` file 47/47).
The fast Llama tokenizer rebuilt from the same SentencePiece model reproduced only 2/47 lines, so it is not used.

## When to redo

- A new llama.cpp build changes tokenization (`src/llama-vocab.cpp`), `llama-tokenize` starts honouring `--override-kv`, or BPE starts reading `tokenizer.ggml.normalizer.nfc` (the source has a TODO for it).
- A report in the "known mismatches" table changes state (PR 33223 for falcon-h1, PR 31576 for transformers 5.x). The table is written by hand in `build_page.py` (`KNOWN`).
- Not verified: real model files from the Hub, llama-server itself (only a relay was used for `--server`), llama-cpp-python.
