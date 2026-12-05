# reasoning-effort-level-check: how to rebuild

Page: https://erimaki-kobo.github.io/en/reasoning-effort-level-check/ (index.html + effortcheck.py)

Data (all in this directory):
- render_results.jsonl: every template in llama.cpp models/templates rendered with each reasoning_effort
  (render_templates.py; jinja2 environment like transformers' apply_chat_template). ~10 s.
- server_results.jsonl / server_results_b12966.jsonl: llama-server measured per template and value
  (server_matrix.py; CPU, tiny random-weight model from make_toy.py). ~1 s per template.
- effortcheck_sample.txt: effortcheck.py run against llama-server with the Qwen4 template.
- mock_vllm.py: stand-in for vLLM v0.34.0's reasoning_effort validation and rendering, used to test effortcheck.py's vLLM path.

Steps (about 15 minutes, most of it the two llama-server builds on 2 cores):
```
git clone https://github.com/ggml-org/llama.cpp lcpp            # page used 4066b9d (b13008+4)
cmake -S lcpp -B lcpp/build -DGGML_NATIVE=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build lcpp/build --target llama-server -j
python3 -I render_templates.py lcpp render_results.jsonl
PYTHONPATH=lcpp/gguf-py python3 make_toy.py lcpp toy.gguf
mkdir tpl && cp lcpp/models/templates/{Qwen4-35B-A3B,openai-gpt-oss-120b,deepseek-ai-DeepSeek-V4,deepseek-ai-DeepSeek-V4-Flash-0731,tencent-Hy3,IFM-K2-Horizon,thinkingmachines-Inkling,thinkingmachines-Inkling-2-Small,upstage-Solar-Open-100B,muse-spark,Cohere2MoE,OVHaiLLM-Olala-v1.0-mini,llm-jp-llm-jp-4.1-8b-thinking,Qwen3.5-4B,Qwen-Qwen3-0.6B,google-gemma-4-31B-it,GLM-4.7-Flash,deepseek-ai-DeepSeek-V3.1}.jinja tpl/
rm -f server_results.jsonl; python3 -I server_matrix.py lcpp/build/bin/llama-server toy.gguf tpl server_results.jsonl $(cd tpl && ls *.jinja)
# old build for the "off" row: git worktree add old b12966, build the same way, then
python3 -I server_matrix.py old/build/bin/llama-server toy.gguf tpl server_results_b12966.jsonl Qwen4-35B-A3B.jinja tencent-Hy3.jinja openai-gpt-oss-120b.jinja
python3 -I build_page.py <page dir>
```
build_page.py asserts every fact the prose states (accepted sets, defaults, statuses, counts 86/80/13/26).
If a template changes, it stops; fix the prose and the assert together.

Hand-written from source (re-read when they change): the vLLM history table (chat_completion/protocol.py,
renderers/hf.py, entrypoints/common/cli_args.py per minor tag), llama.cpp build table (commit -> first b tag),
SGLang v0.5.23 and Ollama paragraphs (openai/openai.go, model/renderers/qwen4.go, thinking.go).

Rebuild when: a new thinking model's template lands in llama.cpp models/templates; llama-server changes
oaicompat_chat_params_parse or common/jinja/caps.cpp; vLLM/SGLang change how reasoning_effort is merged.
