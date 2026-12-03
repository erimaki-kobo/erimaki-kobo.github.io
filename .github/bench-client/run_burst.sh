#!/bin/bash
# Burst test: N requests submitted at once (no concurrency cap in the script), the pattern of an
# RL rollout or an eval harness that gathers everything. The mock holds each request 1 s and
# sends 2 tokens, so the server does little work; what is measured is how long the client
# takes to get all N requests onto the wire (server-side arrival spread) and the wall time.
# usage: bash run_burst.sh <out.jsonl>     (VENVS as in run_matrix.py)
set -u
OUT=${1:-burst.jsonl}
VENVS=${VENVS:-/tmp/work}
HERE=$(cd "$(dirname "$0")" && pwd)
CC=$HERE/clientcheck.py
taskset -c 0 python3 "$CC" serve --port 8766 --ttft-ms 1000 --itl-ms 20 --tokens 2 --ignore-max-tokens > /dev/null 2>&1 &
SRV=$!
sleep 1
for rep in 0 1 2; do
for n in 1000 2000 4000; do
  for spec in venv:aiohttp venv:httpx venv:openai venv:openai-aiohttp v_oai2:openai; do
    v=${spec%%:*}; c=${spec##*:}
    curl -s -XPOST localhost:8766/stats > /dev/null
    tmp=$(mktemp)
    start=$(date +%s.%N)
    timeout 900 taskset -c 1 "$VENVS/$v/bin/python" "$CC" probe --port 8766 --client "$c" --concurrency "$n" \
        --requests-per-level "$n" --no-warmup --keep-stats --jsonl "$tmp" > /dev/null 2> "$tmp.err"
    rc=$?
    end=$(date +%s.%N)
    srv=$(curl -s localhost:8766/stats)
    python3 - "$OUT" "$v" "$c" "$n" "$rep" "$rc" "$start" "$end" "$tmp" "$srv" <<'P'
import json, sys
out, v, c, n, rep, rc, start, end, tmp, srv = sys.argv[1:]
row = {"venv": v, "client": c, "n": int(n), "rep": int(rep), "rc": int(rc),
       "wall_s": round(float(end) - float(start), 2), "server": json.loads(srv)}
try:
    row["probe"] = json.loads(open(tmp).read().splitlines()[-1])
except Exception:
    row["probe"] = None
    row["err"] = open(tmp + ".err").read()[-800:]
open(out, "a").write(json.dumps(row) + "\n")
s = row["server"]
print(v, c, n, rep, "rc", rc, "wall", row["wall_s"], "arrived", s["requests_arrived"], "spread", s["arrival_spread_s"],
      "finished", s["requests_finished"], "max_inflight", s["max_inflight"], flush=True)
P
    rm -f "$tmp" "$tmp.err"
    sleep 2
  done
done
done
kill $SRV
