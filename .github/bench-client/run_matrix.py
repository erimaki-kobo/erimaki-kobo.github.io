#!/usr/bin/env python3
"""Run every client against the clientcheck.py mock and write one JSON row per run.

usage: python3 run_matrix.py --out results.jsonl --reps 3 [--clients a,b] [--levels 1,16,...]

Expects (see README.md): the mock server already running on --port, pinned to core 0;
virtualenvs under $VENVS (default /tmp/work):
  venv      openai 3.62.2 (httpx2 2.17.0), openai[aiohttp], aiohttp 3.14.5, httpx 0.29.0
  v_oai2    openai 2.46.0 (httpx 0.29.0 / httpcore 1.0.9)
  v_vllm    vllm 0.34.0          v_guidellm  guidellm 0.8.1          v_aiperf  aiperf 0.14.0
and a tokenizer made by make_tokenizer.py in $TOK (default /tmp/work/tok).
Every client runs on core 1 (taskset -c 1) except guidellm, which gets cores 0,1 because
guidellm 0.8.1 sent no request within 120 s when pinned to one core in our runs (override
with GUIDELLM_CORES=1). Every client runs cold (no warm-up), 4 x concurrency requests
(at least 32), closed loop at the given concurrency.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CC = os.path.join(HERE, "clientcheck.py")
VENVS = os.environ.get("VENVS", "/tmp/work")
TOK = os.environ.get("TOK", "/tmp/work/tok")
ENV = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONWARNINGS="ignore")


def stats(port, reset=True):
    req = urllib.request.Request("http://127.0.0.1:%d/stats" % port, method="POST" if reset else "GET",
                                 data=b"" if reset else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def run(cmd, timeout, cores="1"):
    t = time.perf_counter()
    try:
        p = subprocess.run(["taskset", "-c", cores] + cmd, capture_output=True, text=True,
                           timeout=timeout, env=ENV)
        return p.returncode, p.stdout + p.stderr, time.perf_counter() - t
    except subprocess.TimeoutExpired as e:
        return "timeout", str(e.stdout or "")[-2000:], time.perf_counter() - t


def probe_client(venv, name):
    def f(c, n, port, tmp, timeout):
        out = os.path.join(tmp, "p.jsonl")
        rc, log, wall = run([os.path.join(VENVS, venv, "bin", "python"), CC, "probe", "--port", str(port),
                             "--client", name, "--concurrency", str(c), "--requests-per-level", str(n),
                             "--no-warmup", "--keep-stats", "--jsonl", out], timeout)
        if rc != 0 or not os.path.exists(out):
            return rc, log, wall, None
        r = json.loads(open(out).read().splitlines()[-1])
        return rc, log, wall, {"ttft_p50": r["ttft_p50"], "ttft_p99": r["ttft_p99"],
                               "tpot_p50": r["tpot_p50"], "tpot_p99": r["tpot_p99"], "ok": r["ok"]}
    return f


def vllm_bench(c, n, port, tmp, timeout):
    rc, log, wall = run([os.path.join(VENVS, "v_vllm", "bin", "vllm"), "bench", "serve", "--backend", "openai",
                         "--base-url", "http://127.0.0.1:%d" % port, "--endpoint", "/v1/completions",
                         "--model", "mock", "--tokenizer", TOK, "--dataset-name", "random",
                         "--random-input-len", "32", "--random-output-len", "64", "--ignore-eos",
                         "--num-prompts", str(n), "--max-concurrency", str(c), "--request-rate", "inf",
                         "--percentile-metrics", "ttft,tpot,itl,e2el", "--metric-percentiles", "50,99",
                         "--save-result", "--result-dir", tmp, "--result-filename", "v.json",
                         "--disable-tqdm"], timeout)
    f = os.path.join(tmp, "v.json")
    if not os.path.exists(f):
        return rc, log, wall, None
    d = json.load(open(f))
    return rc, log, wall, {"ttft_p50": d["p50_ttft_ms"], "ttft_p99": d["p99_ttft_ms"],
                           "tpot_p50": d["p50_tpot_ms"], "tpot_p99": d["p99_tpot_ms"],
                           "ok": d["completed"], "tool_req_s": d["request_throughput"],
                           "tool_peak_concurrency": d.get("max_concurrent_requests")}


def guidellm(c, n, port, tmp, timeout):
    f = os.path.join(tmp, "g.json")
    rc, log, wall = run([os.path.join(VENVS, "v_guidellm", "bin", "guidellm"), "run",
                         "--backend", "kind=openai_http,target=http://127.0.0.1:%d,model=mock,request_format=/v1/completions" % port,
                         "--profile", "kind=concurrent,streams=%d" % c,
                         "--constraint", "kind=max_requests,count=%d" % n,
                         "--tokenizer", "kind=hf_auto,model=%s" % TOK,
                         "--data", "kind=synthetic_text,prompt_tokens=32,output_tokens=64",
                         "--output", "kind=json,path=%s" % f, "--disable-progress"], timeout,
                        cores=os.environ.get("GUIDELLM_CORES", "0,1"))
    if not os.path.exists(f):
        return rc, log, wall, None
    m = json.load(open(f))["benchmarks"][0]["metrics"]
    g = lambda k, p: m[k]["successful"]["percentiles"][p]
    return rc, log, wall, {"ttft_p50": g("time_to_first_token_ms", "p50"), "ttft_p99": g("time_to_first_token_ms", "p99"),
                           "tpot_p50": g("inter_token_latency_ms", "p50"), "tpot_p99": g("inter_token_latency_ms", "p99"),
                           "ok": m["request_totals"]["successful"],
                           "tool_req_s": m["requests_per_second"]["successful"]["mean"],
                           "tool_mean_concurrency": m["request_concurrency"]["successful"]["mean"]}


def aiperf(c, n, port, tmp, timeout):
    d = os.path.join(tmp, "a")
    rc, log, wall = run([os.path.join(VENVS, "v_aiperf", "bin", "aiperf"), "profile", "--model", "mock",
                         "--url", "http://127.0.0.1:%d" % port, "--endpoint-type", "completions", "--streaming",
                         "--concurrency", str(c), "--request-count", str(n),
                         "--prompt-input-tokens-mean", "32", "--prompt-input-tokens-stddev", "0",
                         "--output-tokens-mean", "64", "--output-tokens-stddev", "0",
                         "--tokenizer", TOK, "--artifact-dir", d, "--ui-type", "none"], timeout)
    f = os.path.join(d, "profile_export_aiperf.json")
    if not os.path.exists(f):
        return rc, log, wall, None
    j = json.load(open(f))
    return rc, log, wall, {"ttft_p50": j["time_to_first_token"]["p50"], "ttft_p99": j["time_to_first_token"]["p99"],
                           "tpot_p50": j["inter_token_latency"]["p50"], "tpot_p99": j["inter_token_latency"]["p99"],
                           "ok": int(j["request_count"]["avg"]), "tool_req_s": j["request_throughput"]["avg"]}


CLIENTS = {
    "aiohttp": probe_client("venv", "aiohttp"),
    "httpx": probe_client("venv", "httpx"),
    "openai-3.62.2": probe_client("venv", "openai"),
    "openai-3.62.2-aiohttp": probe_client("venv", "openai-aiohttp"),
    "openai-2.46.0": probe_client("v_oai2", "openai"),
    "vllm-bench-0.34.0": vllm_bench,
    "guidellm-0.8.1": guidellm,
    "aiperf-0.14.0": aiperf,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--clients", default=",".join(CLIENTS))
    ap.add_argument("--levels", default="1,16,64,128,256,512,1024")
    ap.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args()
    for rep in range(a.reps):
        for name in a.clients.split(","):
            for c in [int(x) for x in a.levels.split(",")]:
                n = max(4 * c, 32)
                tmp = tempfile.mkdtemp(prefix="cc_")
                stats(a.port)
                rc, log, wall, r = CLIENTS[name](c, n, a.port, tmp, a.timeout)
                time.sleep(1.5)          # let streams the tool abandoned finish or close
                s = stats(a.port)
                row = {"client": name, "concurrency": c, "requests": n, "rep": rep, "rc": rc,
                       "wall_s": round(wall, 2), "tool": r, "server": s}
                if r is None:
                    row["log_tail"] = log[-1500:]
                with open(a.out, "a") as f:
                    f.write(json.dumps(row) + "\n")
                print("%-24s c=%-5d rep=%d rc=%s wall=%.1fs ttft_p50=%s srv_ttft_p50=%s inflight=%s late<=%s" % (
                    name, c, rep, rc, wall, None if r is None else round(r["ttft_p50"], 1),
                    s["server_ttft_ms"]["p50"], s["mean_inflight"],
                    s["server_timer_lateness_ms"]["any_token_p99_le"]), flush=True)
                shutil.rmtree(tmp, ignore_errors=True)
                if rc == "timeout":
                    break                # higher levels would only be slower


if __name__ == "__main__":
    main()
