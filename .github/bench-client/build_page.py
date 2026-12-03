#!/usr/bin/env python3
"""Build index.html for /en/llm-benchmark-client-overhead-check/ from data.json (aggregate.py).

usage: python3 build_page.py data.json page_dir/   (also copies clientcheck.py and data.json there)
The prose quotes numbers from data.json; the asserts below stop the build if a re-run changes
a fact the text states in words, so the text and the tables cannot drift apart.
"""
import html, json, os, shutil, sys

SLUG = "llm-benchmark-client-overhead-check"
URL = "https://erimaki-kobo.github.io/en/%s/" % SLUG
TODAY = os.environ.get("PAGE_DATE", "2026-12-02")
HERE = os.path.dirname(os.path.abspath(__file__))

data = json.load(open(sys.argv[1]))
out_dir = sys.argv[2]
rows = data["rows"]
R = {(r["client"], r["concurrency"]): r for r in rows}
B = {(r["client"], r["n"]): r for r in data["burst"]}
LEVELS = sorted({r["concurrency"] for r in rows})

LABEL = {
    "aiohttp": "bare aiohttp 3.14.5 (unlimited connector)",
    "vllm-bench-0.34.0": "vllm bench serve 0.34.0",
    "guidellm-0.8.1": "guidellm 0.8.1 (concurrent profile)",
    "aiperf-0.14.0": "aiperf 0.14.0 (default workers)",
    "openai-3.62.2-aiohttp": "AsyncOpenAI, openai 3.62.2 + DefaultAioHttpClient",
    "openai-3.62.2": "AsyncOpenAI, openai 3.62.2 (httpx2 2.17.0)",
    "openai-2.46.0": "AsyncOpenAI, openai 2.46.0 (httpx 0.29.0, httpcore 1.0.9)",
    "httpx": "bare httpx 0.29.0 + httpcore 1.0.9 (unlimited pool)",
}
SHORT = {
    "aiohttp": "aiohttp", "vllm-bench-0.34.0": "vllm bench serve", "guidellm-0.8.1": "guidellm",
    "aiperf-0.14.0": "aiperf", "openai-3.62.2-aiohttp": "AsyncOpenAI + aiohttp",
    "openai-3.62.2": "AsyncOpenAI 3.x", "openai-2.46.0": "AsyncOpenAI 2.x", "httpx": "bare httpx",
}
CLIENTS = [c for c in LABEL if any(r["client"] == c for r in rows)]


def g(c, n, k):
    return R[(c, n)][k]


def f0(x):
    return "%.0f" % x


def f1(x):
    return "%.1f" % x


def ms(x):
    if x is None:
        return "–"
    if abs(x) >= 1000:
        return "%.1f s" % (x / 1000)
    return "%.0f ms" % x if abs(x) >= 20 else "%.1f ms" % x


# ---------------------------------------------------------------- facts the prose states
A = lambda c, n: g(c, n, "added_ttft_p50")
ACH = lambda c, n: g(c, n, "achieved")
assert A("aiohttp", 256) < 1.5 and ACH("aiohttp", 256) >= 0.99
assert A("vllm-bench-0.34.0", 16) < 5 and A("vllm-bench-0.34.0", 64) > 5
assert A("vllm-bench-0.34.0", 1024) > 150 and ACH("vllm-bench-0.34.0", 1024) < 0.85
assert all(g("vllm-bench-0.34.0", n, "tool_peak_concurrency") == 2 * n for n in LEVELS)
assert A("openai-3.62.2", 16) < 5 and A("openai-3.62.2", 64) > 20
assert all(A("openai-3.62.2", n) > A("aiohttp", n) for n in LEVELS if n >= 16)
assert A("openai-2.46.0", 16) > 10
assert ACH("aiperf-0.14.0", 1024) < 0.25 and g("aiperf-0.14.0", 1024, "tool_ttft_p50") < 200
assert ACH("httpx", 256) < 0.3 and g("httpx", 1024, "server_req_s") < 60
assert g("openai-3.62.2-aiohttp", 1024, "tool_tpot_p50") < 1
assert all(abs(g(c, 1024, "tool_tpot_p50") - 20) < 3 for c in ("vllm-bench-0.34.0", "guidellm-0.8.1", "aiperf-0.14.0"))
assert g("guidellm-0.8.1", 256, "server_disturbed")
assert all(g("vllm-bench-0.34.0", n, "server_max_inflight") <= n for n in LEVELS)
for n in (64, 128, 256):
    xs = [g(c, n, "added_ttft_p50") for c in ("openai-3.62.2-aiohttp", "openai-3.62.2", "openai-2.46.0")]
    assert xs[0] == min(xs), (n, xs)
assert all(g(c, 256, "added_ttft_p50") > 100 for c in ("openai-3.62.2-aiohttp", "openai-3.62.2", "openai-2.46.0"))
import math
RATE_GAP = math.ceil(max(abs(r["tool_req_s"] - r["server_req_s"]) / r["server_req_s"] * 100
                         for r in rows if r["tool_req_s"] and r["client"] in ("vllm-bench-0.34.0", "guidellm-0.8.1")))
assert RATE_GAP <= 3, RATE_GAP
# runs where some requests never completed (the probe counts them as errors)
partial = []
for line in open(os.environ.get("BURST_JSONL", os.path.join(HERE, "burst.jsonl"))):
    r = json.loads(line)
    if r["rc"] == 0 and r["server"]["requests_finished"] < r["n"]:
        partial.append(r)
BURST_EXTRA = ""
if partial:
    assert len(partial) == 1 and partial[0]["venv"] == "venv" and partial[0]["client"] == "openai" and partial[0]["n"] == 4000
    BURST_EXTRA = ("In one of the three openai 3.62.2 runs at 4,000, %d requests never reached the server and ended as "
                   "client-side errors (that run did not save the error text). " % (4000 - partial[0]["server"]["requests_finished"]))
b4 = B[("openai-2.46.0", 4000)]
assert b4["failed_runs"] == b4["reps"] == 3 and not b4["finished"]
b2 = B[("openai-2.46.0", 2000)]
b3 = B[("openai-3.62.2", 2000)]
assert b2["wall_s"] > 10 * b3["wall_s"]

# ---------------------------------------------------------------- tables
def cls_added(x):
    return "ok" if x <= 5 else ("warn" if x <= 50 else "bad")


def cls_ach(x):
    return "ok" if x >= 0.95 else ("warn" if x >= 0.8 else "bad")


def table_added():
    h = ["<div class='tw'><table id='t-added'><thead><tr><th>Client (one core)</th>"]
    h += ["<th>%d</th>" % n for n in LEVELS] + ["</tr></thead><tbody>"]
    for c in CLIENTS:
        h.append("<tr><td>%s</td>" % html.escape(LABEL[c]))
        for n in LEVELS:
            r = R[(c, n)]
            mark = "<sup>&dagger;</sup>" if r["server_disturbed"] else ""
            h.append("<td class='n %s'>+%s%s</td>" % (cls_added(r["added_ttft_p50"]), ms(r["added_ttft_p50"]), mark))
        h.append("</tr>")
    h.append("</tbody></table></div>")
    return "".join(h)


def table_ach():
    h = ["<div class='tw'><table id='t-ach'><thead><tr><th>Client (one core)</th>"]
    h += ["<th>%d</th>" % n for n in LEVELS] + ["</tr></thead><tbody>"]
    for c in CLIENTS:
        h.append("<tr><td>%s</td>" % html.escape(LABEL[c]))
        for n in LEVELS:
            r = R[(c, n)]
            mark = "<sup>&dagger;</sup>" if r["server_disturbed"] else ""
            h.append("<td class='n %s'>%s%s</td>" % (cls_ach(r["achieved"]), f0(r["server_mean_inflight"]), mark))
        h.append("</tr>")
    h.append("</tbody></table></div>")
    return "".join(h)


def table_detail():
    h = ["<div class='tw'><table id='t-detail'><thead><tr><th>Client</th><th>Concurrency</th><th>Tool's TTFT p50</th>"
         "<th>Server's TTFT p50</th><th>Added p50</th><th>Added p99</th><th>Tool's TPOT or ITL p50 (true 20 ms)</th>"
         "<th>Really in flight (mean)</th><th>Requests/s</th><th>Server timer p99</th></tr></thead><tbody>"]
    for c in CLIENTS:
        for n in LEVELS:
            r = R[(c, n)]
            h.append("<tr><td>%s</td><td class='n'>%d</td><td class='n'>%s</td><td class='n'>%s</td>"
                     "<td class='n %s'>+%s</td><td class='n'>+%s</td><td class='n'>%s ms</td><td class='n %s'>%s</td>"
                     "<td class='n'>%s</td><td class='n'>&le;%s ms%s</td></tr>" % (
                         html.escape(SHORT[c]), n, ms(r["tool_ttft_p50"]), ms(r["server_ttft_p50"]),
                         cls_added(r["added_ttft_p50"]), ms(r["added_ttft_p50"]), ms(r["added_ttft_p99"]),
                         f1(r["tool_tpot_p50"]), cls_ach(r["achieved"]), f0(r["server_mean_inflight"]),
                         f0(r["server_req_s"]), ("%g" % r["server_late_p99_le_max"]),
                         " &dagger;" if r["server_disturbed"] else ""))
    h.append("</tbody></table></div>")
    return "".join(h)


def table_burst():
    ns = sorted({r["n"] for r in data["burst"]})
    order = [c for c in ["aiohttp", "openai-3.62.2-aiohttp", "openai-3.62.2", "openai-2.46.0", "httpx"]
             if any((c, n) in B for n in ns)]
    h = ["<div class='tw'><table id='t-burst'><thead><tr><th>Client</th>"]
    for n in ns:
        h.append("<th>%d at once: all sent after</th><th>%d: done after</th>" % (n, n))
    h.append("</tr></thead><tbody>")
    for c in order:
        h.append("<tr><td>%s</td>" % html.escape(LABEL[c]))
        for n in ns:
            r = B.get((c, n))
            if not r:
                h.append("<td>–</td><td>–</td>")
                continue
            if r["failed_runs"] == r["reps"] and not r["finished"]:
                h.append("<td class='n bad' colspan='2'>no request reached the server within 900 s (%d of %d runs)</td>"
                         % (r["failed_runs"], r["reps"]))
                continue
            fail = " (%d of %d runs timed out)" % (r["failed_runs"], r["reps"]) if r["failed_runs"] else ""
            if r["finished"] is not None and r["finished"] < n:
                fail += "<br>only %d of %d completed" % (r["finished"], n)
            spread = r["arrival_spread_s"]
            cls = "ok" if r["wall_s"] < 5 else ("warn" if r["wall_s"] < 30 else "bad")
            h.append("<td class='n'>%s</td><td class='n %s'>%s%s</td>" % (
                "–" if spread is None else "%.2f s" % spread, cls, "%.1f s" % r["wall_s"], fail))
        h.append("</tr>")
    h.append("</tbody></table></div>")
    return "".join(h)


# ---------------------------------------------------------------- numbers for prose
def P(c, n, k="added_ttft_p50"):
    return ms(g(c, n, k))


lim = data["limits"]
vb, oa3, oa2 = "vllm-bench-0.34.0", "openai-3.62.2", "openai-2.46.0"
lede = (
    "<strong>Yes, earlier than most people assume.</strong> On one client CPU core, against a mock server that "
    "always answers with a 50&nbsp;ms time to first token (TTFT) and 20&nbsp;ms between tokens, "
    "<code>vllm bench serve</code> 0.34.0 added %s to the median TTFT at concurrency 64 and %s at 1024, "
    "and kept only %d%% of the 1024 requests it was asked to hold in flight. "
    "An <code>AsyncOpenAI</code> loop (openai 3.62.2) added %s at 64 and %s at 256; "
    "bare <code>httpx</code> with httpcore 1.x never held more than about %d requests in flight. "
    "Bare <code>aiohttp</code> stayed within %s up to 256. "
    "The tell-tale pattern: TTFT rises with concurrency while inter-token latency stays at the true value, "
    "and the server sees fewer requests in flight than you asked for. "
    "To check your own setup, run any tool against <a href='#check'><code>clientcheck.py</code></a>, a mock server "
    "that reports the TTFT and concurrency it really delivered."
) % (P(vb, 64), P(vb, 1024), round(100 * ACH(vb, 1024)), P(oa3, 64), P(oa3, 256),
     round(max(g("httpx", n, "server_mean_inflight") for n in LEVELS)),
     ms(max(g("aiohttp", n, "added_ttft_p50") for n in LEVELS if n <= 256)))

faq = [
    ("How do I know if my LLM benchmark client is the bottleneck?",
     "Point the benchmark at a mock server with a fixed, known latency, such as clientcheck.py on this page. "
     "If the tool reports a higher TTFT than the server delivered, or the server sees fewer requests in flight "
     "than the concurrency you set, the client added the difference. With a real model, a client bottleneck "
     "shows as TTFT that grows with concurrency while inter-token latency stays flat."),
    ("At what concurrency does vllm bench serve stop being accurate?",
     "In our runs on one CPU core, vllm bench serve 0.34.0 added %s to the median TTFT at concurrency 16, "
     "%s at 64, %s at 256 and %s at 1024, where only %d%% of the requested 1024 requests were really in flight. "
     "It is a single asyncio process, so a faster core moves these points but more cores do not." % (
         P(vb, 16), P(vb, 64), P(vb, 256), P(vb, 1024), round(100 * ACH(vb, 1024)))),
    ("Why does AsyncOpenAI get slow with many concurrent requests?",
     "Two separate things. On one core the SDK added more TTFT than a bare aiohttp loop at every concurrency from "
     "16 up (openai 3.62.2: %s at 64, against %s for aiohttp), so per-request SDK work costs CPU. And before "
     "openai 3.0.0 the SDK used httpx with httpcore 1.x, whose connection pool rescans its connections for every "
     "queued request: firing 2,000 requests at once took %.0f s with openai 2.46.0 and %.1f s with openai 3.62.2, "
     "which uses httpx2 and httpcore2 (the pool loop was rewritten in httpcore2 2.3.0). With 4,000 at once, "
     "openai 2.46.0 got no request to the server within 900 s." % (
         P(oa3, 64), P("aiohttp", 64), b2["wall_s"], b3["wall_s"])),
    ("Why does vllm bench serve report \"Peak concurrent requests\" twice my --max-concurrency?",
     "It counts every request that was active at any moment of a one-second bucket, so a request that ends "
     "early in a second and the one that replaces it are both counted. With --max-concurrency 64 it printed "
     "128 in every run while the server never had more than 64 requests open. It is not a bug in the "
     "concurrency limit."),
    ("Why do guidellm and vllm bench serve report different throughput?",
     "First check that both ran at the same concurrency: vllm bench serve sends every request at once unless "
     "you pass --max-concurrency or --request-rate, and guidellm's profiles each choose their own limit. At "
     "equal concurrency on one core, both reported the request rate the server measured within %d%%, but both " % RATE_GAP +
     "under-delivered concurrency from a few hundred streams, so their throughput numbers measure the client there."),
]
for q, a in faq:
    assert "\u3000" not in a

ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle",
     "headline": "Is your LLM benchmark client the bottleneck? Measured client overhead of vllm bench serve, guidellm, aiperf, AsyncOpenAI, httpx and aiohttp",
     "description": "How much time to first token each LLM load generator adds, and how much of the requested concurrency it really delivers, measured on one CPU core against a fixed-latency mock server.",
     "url": URL, "datePublished": TODAY, "dateModified": TODAY, "inLanguage": "en",
     "author": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"},
     "publisher": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"},
     "mainEntityOfPage": URL},
    {"@type": "WebApplication", "name": "LLM benchmark client overhead lookup", "url": URL + "#tool",
     "applicationCategory": "DeveloperApplication", "operatingSystem": "Any (runs in the browser)",
     "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
     "description": "Pick a load generator and a concurrency to see the TTFT it added and the concurrency it delivered, or enter your own tool's numbers and the mock server's to see what your client added."},
    {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q,
                                         "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 2, "name": "Is your benchmark client the bottleneck?", "item": URL}]},
]}

tool_data = {c: {str(n): [round(g(c, n, "tool_ttft_p50"), 2), round(g(c, n, "server_ttft_p50"), 2),
                         round(g(c, n, "added_ttft_p50"), 2), round(g(c, n, "added_ttft_p99"), 2),
                         round(g(c, n, "achieved"), 3), round(g(c, n, "tool_tpot_p50"), 2),
                         1 if g(c, n, "server_disturbed") else 0] for n in LEVELS} for c in CLIENTS}

STYLE = open(os.path.join(HERE, "page.css")).read()
SCRIPT = open(os.path.join(HERE, "page.js")).read()

title = "Is my LLM benchmark client the bottleneck? Measured limits"
desc = ("Measured: how much TTFT vllm bench serve, guidellm, aiperf, AsyncOpenAI and httpx add, and the concurrency "
        "they really reach, plus a mock server to check yours.")
assert len(title) <= 60, len(title)
assert 150 <= len(desc) <= 160, len(desc)

bur_ns = sorted({r["n"] for r in data["burst"]})
doc = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="%(url)s">
<script type="application/ld+json">%(ld)s</script>
<style>
%(style)s
</style>
</head>
<body>
<main>
<p class="meta"><a href="/en/">Answers for LLM inference engineers</a></p>
<h1>Is your LLM benchmark client the bottleneck? Measured client overhead of vllm bench serve, guidellm, aiperf, AsyncOpenAI, httpx and aiohttp</h1>

<p class="lede">%(lede)s</p>
<p class="meta">Published %(today)s &middot; measured 2026-12-02 to 2026-12-03 on a 2-vCPU Linux VM (mock server on core 0, client on core 1), Python 3.13, 3 runs per cell, medians shown</p>

<h2 id="tool">Look up a client, or check your own numbers</h2>
<div class="tool">
<div class="row2">
<div><label for="cl">Load generator or HTTP client</label><select id="cl"></select></div>
<div><label for="cc">Concurrency</label><select id="cc"></select></div>
</div>
<div id="out" aria-live="polite"></div>
</div>
<div class="tool">
<p class="note" style="margin-top:0">Run <code>clientcheck.py serve</code>, point your tool at it with the concurrency below, then copy two numbers from <code>clientcheck.py report</code>.</p>
<div class="row2">
<div><label for="y-ttft">Your tool's reported median TTFT (ms)</label><input id="y-ttft" inputmode="decimal" value="87"></div>
<div><label for="y-conc">Concurrency you set</label><input id="y-conc" inputmode="numeric" value="256"></div>
</div>
<div class="row2">
<div><label for="s-ttft">Server's TTFT p50 from the report (ms)</label><input id="s-ttft" inputmode="decimal" value="50.4"></div>
<div><label for="s-inf">Server's mean in flight</label><input id="s-inf" inputmode="decimal" value="243"></div>
</div>
<div id="out2" aria-live="polite"></div>
<p class="note">Formulas: added TTFT = your tool's TTFT &minus; the server's TTFT. Achieved = server's mean in flight &divide; the concurrency you set. We call a client &ldquo;keeping up&rdquo; when added median TTFT &le; 5&nbsp;ms and achieved &ge; 95%%. A closed-loop client can never hold exactly 100%%: there is a short gap between one request ending and the next starting.</p>
</div>

<h2 id="added">How much time to first token does each client add?</h2>
<p><strong>From a few milliseconds at concurrency 16 to seconds at 1024, depending on the client.</strong> Each cell is the client's median TTFT minus the median TTFT the server actually delivered (about 50.4&nbsp;ms), all on one client core.</p>
%(t_added)s
<p class="note">Green: &le;5&nbsp;ms added; amber: &le;50&nbsp;ms; red: more. &dagger; The mock server itself fell behind in at least one of the three runs (its token timer p99 was over 4&nbsp;ms), so part of that cell may be the server. guidellm had to share the server's core (see <a href="#method">method</a>), which is why its cells from 256 up carry &dagger;.</p>

<h2 id="achieved">Does the benchmark really reach the concurrency I set?</h2>
<p><strong>Not above a few hundred streams on one core: the server saw fewer requests in flight than requested.</strong> Each cell is the time-weighted mean number of requests the server had open. When this drops, the request rate and token throughput the tool reports describe the client, not the server.</p>
%(t_ach)s
<p>aiperf is the clearest case: at concurrency 1024 the server saw about %(ap_inf)s requests in flight, yet aiperf reported a median TTFT of %(ap_ttft)s, which looks healthy. On this 2-vCPU machine aiperf starts one worker process, because its default is <code>max(1, min(int(cpu_count &times; 0.75) &minus; 1, 32))</code> (<code>aiperf/workers/worker_manager.py</code>, <code>CPU_UTILIZATION_FACTOR</code> 0.75); on a 32-core machine the same formula gives 23 workers. guidellm starts up to 10 worker processes (<code>max_worker_processes</code>). <code>vllm bench serve</code> is one asyncio process whatever the machine.</p>

<h2 id="tpot">Why does TTFT go up while TPOT and ITL look normal?</h2>
<p><strong>Because a busy client is late to read the first chunk, and by then the following chunks are already waiting in the socket.</strong> Every tool here still reported a TPOT close to the true 20&nbsp;ms at concurrency 1024 (vllm bench serve %(vb_tpot)s&nbsp;ms, guidellm %(gl_tpot)s&nbsp;ms, aiperf %(ap_tpot)s&nbsp;ms) while its TTFT was inflated. When the client falls far enough behind, the buffered chunks are read in one go and TPOT collapses: AsyncOpenAI with DefaultAioHttpClient reported a TPOT of %(oa_tpot)s&nbsp;ms at 1024. If your benchmark shows TTFT climbing with concurrency and a flat or improving TPOT, test the client before blaming prefill.</p>

<h2 id="asyncopenai">Why does AsyncOpenAI or httpx hang with thousands of concurrent requests?</h2>
<p><strong>httpcore 1.x, which httpx and openai before 3.0.0 use, rescans the whole connection pool for each queued request; openai 3.0.0 (2026-08-12) moved to httpx2, whose pool loop was rewritten.</strong> In httpcore 1.0.9 (still the latest 1.x, and what httpx 0.29.0 requires) <code>_assign_requests_to_connections</code> builds the list of available and idle connections inside the loop over queued requests. httpcore2 2.3.0 (2026-06-01) builds it once per call, with a comment saying this &ldquo;brings the loop from O(N*M) to O(N+M) in the common case&rdquo;; we checked the source of every httpcore2 release on PyPI, and 2.0.0&ndash;2.2.0 still had the old loop. openai 3.x requires <code>httpx2&gt;=2.7.0</code>.</p>
<p>The queue only builds up when you submit more requests than the pool's <code>max_connections</code> (1000 in the openai SDK). So we fired N streaming requests at once with no limit in the script; the mock held each one for 1&nbsp;s and sent 2 tokens:</p>
%(t_burst)s
<p class="note">%(burst_extra)s&ldquo;All sent after&rdquo; is when the last request reached the server, counted from the first; &ldquo;done after&rdquo; is the client's wall time. Medians of 3 runs on one client core. With openai 2.46.0 the server never saw more than 1,000 requests at once (the SDK's <code>max_connections</code>), so the rest waited in httpcore's pool, which is where the per-request rescans happen. At 4,000, openai 2.46.0 did not get a single request to the server within 900&nbsp;s in any run, while openai 3.62.2 finished in %(b4_3)s. Bare httpx with an unlimited pool gets every request to the server within a fraction of a second but then takes far longer than aiohttp to finish them; we did not profile where that time goes. NVIDIA's NeMo Gym team describes the same httpcore loop and a 40-minute stall at about 16,000 queued requests in their <a href="https://docs.nvidia.com/nemo/gym/infrastructure/engineering-notes/aiohttp-vs-httpx">engineering note</a>.</p>
<p><strong>What to do:</strong> upgrade to openai 3.x; or pass <code>http_client=DefaultAioHttpClient()</code> (install <code>openai[aiohttp]</code>), which was the fastest AsyncOpenAI variant here up to concurrency 256; or keep your own <code>asyncio.Semaphore</code> below the pool's <code>max_connections</code>; or, for load generation, use several processes. On one core, no AsyncOpenAI variant held 256 streams without adding more than 100&nbsp;ms.</p>

<h2 id="guidellm-vs-vllm">Why do guidellm and vllm bench serve give different throughput?</h2>
<p><strong>Usually because they did not run at the same concurrency; at equal concurrency both reported what the server measured, until the client saturated.</strong> <code>vllm bench serve</code> sends every prompt at time 0 when <code>--request-rate</code> is <code>inf</code> (the default) and no <code>--max-concurrency</code> is set. In guidellm 0.8.1 the <code>throughput</code> profile has no default concurrency limit (it falls back to <code>max_concurrency</code> = 10,240 in <code>settings.py</code>), and the <code>sweep</code> profile defaults to 512. In <a href="https://github.com/vllm-project/guidellm/issues/470">guidellm issue #470</a> (guidellm 0.3.1, about 6%% lower throughput than vllm bench serve at 1,000 requests) the maintainer pointed to exactly this difference. With both set to the same closed-loop concurrency here, each tool's own request rate was within %(rate_gap)s%% of the server's count, but both delivered less concurrency than asked from a few hundred streams up (table above), so a gap between them at high load can be two different client limits.</p>

<h2 id="check">How do I check my own benchmark client?</h2>
<p><strong>Run <code>clientcheck.py</code> as the server, point your tool at it, and compare.</strong> It is one Python file with no dependencies for the server: an OpenAI-compatible <code>/v1/completions</code> and <code>/v1/chat/completions</code> endpoint (streaming and not, <code>stream_options.include_usage</code>, <code>/v1/models</code>) that sends each token on a timer and records, per request, the TTFT it delivered and how many requests were open.</p>
<pre><code># terminal 1: the mock server on its own core
taskset -c 0 python3 clientcheck.py serve --port 8765 --ttft-ms 50 --itl-ms 20 --tokens 64

# terminal 2: your tool, on other cores, e.g.
vllm bench serve --backend openai --base-url http://127.0.0.1:8765 --endpoint /v1/completions \\
  --model mock --tokenizer &lt;any local tokenizer&gt; --dataset-name random \\
  --random-input-len 32 --random-output-len 64 --ignore-eos --num-prompts 1024 --max-concurrency 256

# then: what the server really delivered (and reset)
python3 clientcheck.py report --port 8765</code></pre>
<p>The report prints the server-side TTFT percentiles, the mean and maximum number of requests in flight, requests and tokens per second, and the server's own timer lateness. If that lateness p99 is above about 2&ndash;4&nbsp;ms, give the server more CPU or lower the load; the mock is pure Python and on our core it kept up to roughly %(srv_ok)s concurrent streams at 50 tokens/s each. <code>clientcheck.py probe --client aiohttp|httpx|openai|openai-aiohttp --concurrency 1,64,256</code> runs the built-in clients from the tables. Benchmark tools need a tokenizer to build prompts; <code>make_tokenizer.py</code> in the <a href="https://github.com/erimaki-kobo/erimaki-kobo.github.io/tree/main/.github/bench-client">source folder</a> writes a small one offline.</p>
<p><a href="clientcheck.py" download>Download clientcheck.py</a> &middot; <a href="data.json">all medians as JSON</a></p>

<h2 id="detail">All measurements</h2>
%(t_detail)s

<h2 id="method">How this was measured</h2>
<ul>
<li>Server: <code>clientcheck.py serve --ttft-ms 50 --itl-ms 20 --tokens 64</code> on CPU core 0 (<code>taskset -c 0</code>). Prompts of 32 tokens, 64 output tokens, streaming <code>/v1/completions</code>.</li>
<li>Clients on CPU core 1 (<code>taskset -c 1</code>), closed loop at concurrency 1, 16, 64, 128, 256, 512, 1024, with 4 &times; concurrency requests (at least 32), no warm-up, 3 runs each, medians shown. Tools: vllm 0.34.0 (<code>vllm bench serve --request-rate inf --max-concurrency N --ignore-eos</code>), guidellm 0.8.1 (<code>--profile kind=concurrent,streams=N</code>), aiperf 0.14.0 (<code>--concurrency N --streaming</code>, default worker count), openai 3.62.2 and 2.46.0, aiohttp 3.14.5, httpx 0.29.0.</li>
<li><strong>Exception:</strong> guidellm 0.8.1 sent no request within 120&nbsp;s whenever it was restricted to one core (also with <code>GUIDELLM__MAX_WORKER_PROCESSES=1</code>), so it ran on both cores and shared core 0 with the server. Its rows above 128 are marked &dagger; and are not a fair comparison.</li>
<li>Added TTFT = the tool's own reported median (or p99) TTFT minus the server's median (or p99) for the same run. In-flight count and request rate are the server's.</li>
<li>One machine, one CPU model: a faster core moves every limit up, and the multi-process tools (aiperf, guidellm) get more workers on bigger machines. The orderings and the failure patterns are what carries over; measure your own box with <code>clientcheck.py</code>. No GPU or real model was involved, so these numbers do not include tokenizer or network costs of a real deployment.</li>
<li>Rebuild: <code>run_matrix.py</code> (about 70 minutes), <code>run_burst.sh</code>, <code>aggregate.py</code>, <code>build_page.py</code>; see the README in the source folder.</li>
</ul>

<h2 id="faq">FAQ</h2>
<dl>
%(faq_html)s
</dl>

<h2 id="related">Related</h2>
<ul>
<li><a href="/en/vllm-kv-concurrency-planner/">How many concurrent requests fit in vLLM's KV cache</a></li>
<li><a href="/en/spec-decode-lossless-check/">Does speculative decoding change temperature-0 output?</a></li>
<li><a href="/en/context-overflow-error-status-check/">What each engine returns when the prompt exceeds the context</a></li>
</ul>

<h2 id="sources">Sources</h2>
<ul>
<li>vLLM 0.34.0 <code>vllm/benchmarks/serve.py</code> (aiohttp session, <code>--request-rate</code> default, &ldquo;Peak concurrent requests&rdquo; per-second buckets): read from the <a href="https://pypi.org/project/vllm/0.34.0/">vllm 0.34.0 wheel</a> &middot; <a href="https://docs.vllm.ai/en/stable/benchmarking/cli/">vLLM benchmark CLI docs</a></li>
<li>guidellm 0.8.1 <code>guidellm/backends/openai/http.py</code> (httpx client), <code>scheduler/worker_group.py</code>, <code>settings.py</code>, <code>schemas/benchmark/profiles/</code>: <a href="https://pypi.org/project/guidellm/0.8.1/">PyPI</a> &middot; <a href="https://github.com/vllm-project/guidellm/issues/470">issue #470</a></li>
<li>aiperf 0.14.0 <code>aiperf/workers/worker_manager.py</code>, <code>aiperf/common/environment.py</code>, <code>aiperf/transports/aiohttp_client.py</code>: <a href="https://pypi.org/project/aiperf/0.14.0/">PyPI</a> &middot; NVIDIA, <a href="https://developer.nvidia.com/blog/benchmarking-llm-inference-at-scale-with-aiperf">Benchmarking LLM Inference at Scale with AIPerf</a></li>
<li>httpcore 1.0.9 and httpcore2 2.0.0&ndash;2.17.0 <code>_async/connection_pool.py</code>, read from the PyPI wheels: <a href="https://pypi.org/project/httpcore/1.0.9/">httpcore 1.0.9</a> &middot; <a href="https://pypi.org/project/httpcore2/2.3.0/">httpcore2 2.3.0</a> &middot; <a href="https://pypi.org/project/httpx/0.29.0/">httpx 0.29.0</a></li>
<li>openai-python dependency metadata (httpx2 required from 3.0.0, aiohttp extra): <a href="https://pypi.org/project/openai/3.0.0/">openai 3.0.0</a> &middot; <a href="https://pypi.org/project/openai/2.54.0/">openai 2.54.0</a> &middot; <a href="https://pypi.org/project/openai/3.62.2/">openai 3.62.2</a></li>
<li>NVIDIA NeMo Gym, <a href="https://docs.nvidia.com/nemo/gym/infrastructure/engineering-notes/aiohttp-vs-httpx">aiohttp vs httpx</a></li>
<li>&ldquo;Identifying and Mitigating Systemic Measurement Bias in Production LLM Inference Benchmarks&rdquo;, <a href="https://arxiv.org/abs/2605.24217">arXiv:2605.24217</a> (single-process clients add 8&nbsp;ms to 58&nbsp;s at 1,000 QPS against a zero-delay simulator, on a 144-vCPU host)</li>
</ul>
</main>
<script>
var D = %(tool_data)s;
var LABEL = %(labels)s;
var LEVELS = %(levels)s;
%(script)s
</script>
</body>
</html>
""" % {
    "title": html.escape(title), "desc": html.escape(desc), "url": URL,
    "ld": json.dumps(ld, ensure_ascii=True).replace("</", "<\\/"),
    "style": STYLE, "lede": lede, "today": TODAY,
    "t_added": table_added(), "t_ach": table_ach(), "t_detail": table_detail(), "t_burst": table_burst(),
    "ap_inf": f0(g("aiperf-0.14.0", 1024, "server_mean_inflight")), "ap_ttft": ms(g("aiperf-0.14.0", 1024, "tool_ttft_p50")),
    "vb_tpot": f1(g(vb, 1024, "tool_tpot_p50")), "gl_tpot": f1(g("guidellm-0.8.1", 1024, "tool_tpot_p50")),
    "ap_tpot": f1(g("aiperf-0.14.0", 1024, "tool_tpot_p50")),
    "oa_tpot": "%.2f" % g("openai-3.62.2-aiohttp", 1024, "tool_tpot_p50"),
    "srv_ok": max(n for n in LEVELS if not R[("aiohttp", n)]["server_disturbed"]),
    "faq_html": "\n".join("<dt>%s</dt>\n<dd>%s</dd>" % (html.escape(q), html.escape(a)) for q, a in faq),
    "tool_data": json.dumps(tool_data, separators=(",", ":")),
    "labels": json.dumps({c: LABEL[c] for c in CLIENTS}), "levels": json.dumps(LEVELS),
    "b4_3": "%.0f s" % B[("openai-3.62.2", 4000)]["wall_s"],
    "script": SCRIPT, "rate_gap": RATE_GAP, "burst_extra": BURST_EXTRA,
}
os.makedirs(out_dir, exist_ok=True)
open(os.path.join(out_dir, "index.html"), "w").write(doc)
shutil.copy(os.path.join(HERE, "clientcheck.py"), os.path.join(out_dir, "clientcheck.py"))
shutil.copy(sys.argv[1], os.path.join(out_dir, "data.json"))
print("wrote", os.path.join(out_dir, "index.html"), len(doc), "bytes")
