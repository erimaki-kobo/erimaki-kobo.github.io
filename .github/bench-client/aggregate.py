#!/usr/bin/env python3
"""Aggregate results.jsonl (run_matrix.py) and burst.jsonl (run_burst.sh) into data.json.

usage: python3 aggregate.py results.jsonl burst.jsonl data.json
Medians over repetitions. A cell is flagged when the mock server itself ran late
(token timer lateness p99 above 4 ms in any repetition), because then the server, not
the client, may have set the numbers.
"""
import json, statistics, sys
from collections import defaultdict

LATE_OK = 4.0
ADDED_OK_MS = 5.0      # "keeps up": median TTFT within 5 ms of the server's
ACHIEVED_OK = 0.95     # and at least 95 % of the requested concurrency really in flight

ORDER = ["aiohttp", "vllm-bench-0.34.0", "guidellm-0.8.1", "aiperf-0.14.0",
         "openai-3.62.2-aiohttp", "openai-3.62.2", "openai-2.46.0", "httpx"]


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 2) if xs else None


def main(matrix, burst, out):
    cells = defaultdict(list)
    for line in open(matrix):
        r = json.loads(line)
        cells[(r["client"], r["concurrency"])].append(r)
    rows = []
    for (client, c), rs in sorted(cells.items(), key=lambda kv: (ORDER.index(kv[0][0]), kv[0][1])):
        ok = [r for r in rs if r["tool"]]
        # p99 bucket edge; the top bucket is open-ended (inf in older rows), so fall back to the observed max
        late = max(min(r["server"]["server_timer_lateness_ms"]["any_token_p99_le"],
                       r["server"]["server_timer_lateness_ms"]["any_token_max"]) for r in rs)
        row = {
            "client": client, "concurrency": c, "reps": len(rs), "reps_ok": len(ok),
            "requests": rs[0]["requests"],
            "tool_ttft_p50": med([r["tool"]["ttft_p50"] for r in ok]),
            "tool_ttft_p99": med([r["tool"]["ttft_p99"] for r in ok]),
            "tool_tpot_p50": med([r["tool"]["tpot_p50"] for r in ok]),
            "server_ttft_p50": med([r["server"]["server_ttft_ms"]["p50"] for r in ok]),
            "added_ttft_p50": med([r["tool"]["ttft_p50"] - r["server"]["server_ttft_ms"]["p50"] for r in ok]),
            "added_ttft_p99": med([r["tool"]["ttft_p99"] - r["server"]["server_ttft_ms"]["p99"] for r in ok]),
            "server_mean_inflight": med([r["server"]["mean_inflight"] for r in ok]),
            "server_max_inflight": med([r["server"]["max_inflight"] for r in ok]),
            "server_req_s": med([r["server"]["requests_per_s"] for r in ok]),
            "tool_req_s": med([r["tool"].get("tool_req_s") for r in ok]),
            "tool_peak_concurrency": med([r["tool"].get("tool_peak_concurrency") for r in ok]),
            "wall_s": med([r["wall_s"] for r in rs]),
            "server_late_p99_le_max": late,
            "server_disturbed": late > LATE_OK,
            "timeouts": sum(1 for r in rs if r["rc"] == "timeout"),
        }
        if row["server_mean_inflight"] is not None:
            row["achieved"] = round(row["server_mean_inflight"] / c, 3)
        rows.append(row)
    # largest tested level where the client keeps up, and the first level where it does not
    limits = {}
    for client in ORDER:
        rs = [r for r in rows if r["client"] == client]
        if not rs:
            continue
        keep, first_bad = None, None
        for r in rs:
            good = (r["added_ttft_p50"] is not None and r["added_ttft_p50"] <= ADDED_OK_MS
                    and r.get("achieved", 0) >= ACHIEVED_OK)
            if good and first_bad is None:
                keep = r["concurrency"]
            elif not good and first_bad is None:
                first_bad = r["concurrency"]
        limits[client] = {"keeps_up_to": keep, "first_failing": first_bad,
                          "first_failing_disturbed": next((r["server_disturbed"] for r in rs
                                                           if r["concurrency"] == first_bad), None)}
    bursts = defaultdict(list)
    if burst:
        for line in open(burst):
            r = json.loads(line)
            name = {"venv:aiohttp": "aiohttp", "venv:httpx": "httpx", "venv:openai": "openai-3.62.2",
                    "venv:openai-aiohttp": "openai-3.62.2-aiohttp", "v_oai2:openai": "openai-2.46.0"}[r["venv"] + ":" + r["client"]]
            bursts[(name, r["n"])].append(r)
    burst_rows = []
    for (client, n), rs in sorted(bursts.items(), key=lambda kv: (ORDER.index(kv[0][0]), kv[0][1])):
        burst_rows.append({
            "client": client, "n": n, "reps": len(rs),
            "failed_runs": sum(1 for r in rs if r["rc"] != 0),
            "wall_s": med([r["wall_s"] for r in rs]),
            "arrival_spread_s": med([r["server"]["arrival_spread_s"] for r in rs]),
            "finished": med([r["server"]["requests_finished"] for r in rs]),
            "max_inflight": med([r["server"]["max_inflight"] for r in rs]),
            "ttft_p50_s": med([r["probe"]["ttft_p50"] / 1000 if r["probe"] else None for r in rs]),
            "ttft_p99_s": med([r["probe"]["ttft_p99"] / 1000 if r["probe"] else None for r in rs]),
        })
    json.dump({"rows": rows, "limits": limits, "burst": burst_rows,
               "criteria": {"added_ttft_p50_ms_max": ADDED_OK_MS, "achieved_min": ACHIEVED_OK,
                            "server_late_p99_ms_max": LATE_OK}},
              open(out, "w"), indent=1)
    for c, l in limits.items():
        print("%-24s keeps up to %s, first failing %s" % (c, l["keeps_up_to"], l["first_failing"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 3 else None, sys.argv[-1])
