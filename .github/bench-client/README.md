# Is my LLM benchmark client the bottleneck? (source)

Source for https://erimaki-kobo.github.io/en/llm-benchmark-client-overhead-check/

## Files

| file | what it does |
| --- | --- |
| `clientcheck.py` | the deliverable: fixed-latency OpenAI-compatible mock server (`serve`), server-side truth (`report`), built-in clients (`probe`). Standard library only for `serve`/`report`; `probe` needs aiohttp, httpx or openai. Copied to the page folder by `build_page.py`. |
| `make_tokenizer.py` | writes a small byte-level BPE tokenizer offline (benchmark tools need one to build prompts); `" tok"`, the mock's chunk, is one token |
| `run_matrix.py` | every client x concurrency 1..1024 x 3 runs against the mock, one JSON row per run |
| `run_burst.sh` | N = 1000/2000/4000 requests submitted at once (no cap in the script), 3 runs |
| `aggregate.py` | medians -> `data.json` (flags cells where the mock server itself ran late) |
| `build_page.py`, `page.css`, `page.js` | `data.json` -> `index.html`; asserts stop the build if a re-run changes a fact the prose states |
| `test_page.js` | runs the page script in a fake DOM for every client x level and checks the numbers it prints against `data.json` |
| `results.jsonl`, `burst.jsonl` | raw rows from the 2026-12-02 run |

## Rebuild (about 2 hours on a 2-vCPU VM)

```bash
W=/tmp/work
python3 -m venv $W/venv     && $W/venv/bin/pip install "openai[aiohttp]==3.62.2" httpx==0.29.0 aiohttp==3.14.5
python3 -m venv $W/v_oai2   && $W/v_oai2/bin/pip install openai==2.46.0
python3 -m venv $W/v_vllm   && $W/v_vllm/bin/pip install vllm==0.34.0
python3 -m venv $W/v_guidellm && $W/v_guidellm/bin/pip install guidellm==0.8.1
python3 -m venv $W/v_aiperf && $W/v_aiperf/bin/pip install aiperf==0.14.0
$W/v_vllm/bin/python make_tokenizer.py $W/tok

taskset -c 0 python3 clientcheck.py serve --port 8765 &      # 50 ms TTFT, 20 ms ITL, 64 tokens
VENVS=$W TOK=$W/tok python3 run_matrix.py --out results.jsonl --reps 3
VENVS=$W bash run_burst.sh burst.jsonl                        # starts its own server on 8766
python3 aggregate.py results.jsonl burst.jsonl data.json
PAGE_DATE=YYYY-MM-DD python3 build_page.py data.json ../../en/llm-benchmark-client-overhead-check/
node test_page.js ../../en/llm-benchmark-client-overhead-check
```

## Things to know

- guidellm 0.8.1 sent no request within 120 s when restricted to one core with `taskset -c 1`
  (also with `GUIDELLM__MAX_WORKER_PROCESSES=1`), so `run_matrix.py` gives it cores 0,1
  (`GUIDELLM_CORES` overrides). It then shares core 0 with the server; its cells from 256 up are
  flagged because the server ran late.
- aiperf picks `max(1, min(int(cpu_count * 0.75) - 1, 32))` workers, i.e. 1 on a 2-vCPU VM.
- The mock server is pure Python; on our core it kept its token timers within ~2-4 ms (p99) up to
  about 256-512 streams at 50 tokens/s. `report` prints the lateness; trust a row only when it is low.
- When a tool's new release changes the CLI, fix the command in `run_matrix.py` (`vllm_bench`,
  `guidellm`, `aiperf`) and the result parsing next to it.
- If a re-run changes a fact the prose states (e.g. which AsyncOpenAI variant is fastest), an assert in
  `build_page.py` fails: edit the sentence and the assert together.
