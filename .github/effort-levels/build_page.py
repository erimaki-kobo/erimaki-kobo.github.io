#!/usr/bin/env python3
"""Build en/reasoning-effort-level-check/index.html from the measured data.

inputs (this directory): render_results.jsonl (render_templates.py), server_results.jsonl and
server_results_b12966.jsonl (server_matrix.py), effortcheck_*.txt (sample runs)
usage: python3 -I build_page.py <page dir>
Every fact the prose states about the data is asserted below; if new data disagrees, the build stops.
"""
import html, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1]
SLUG = "reasoning-effort-level-check"
URL = "https://erimaki-kobo.github.io/en/%s/" % SLUG
TODAY = "2026-12-05"
LCPP = "4066b9d"           # llama.cpp commit (b13008 + 4 commits), 2026-12-05
LEVELS = ["none", "off", "minimal", "low", "medium", "high", "xhigh", "max"]
VLLM_LITERAL = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]   # vLLM v0.21.0 .. v0.34.0
E = html.escape


def load(name):
    return [json.loads(l) for l in open(os.path.join(HERE, name), encoding="utf-8")]


R = {r["template"]: r for r in load("render_results.jsonl")}
S = {r["template"]: r for r in load("server_results.jsonl")}
S_OLD = {r["template"]: r for r in load("server_results_b12966.jsonl")}

# ---------------------------------------------------------------- facts the prose relies on
n_tpl = len(R)
n_ok = sum(1 for r in R.values() if "compile_error" not in r and r["results"]["unset"]["(unset)"]["kind"] == "base")
READS = sorted(t for t, r in R.items() if "reasoning_effort" in r.get("reads", []))
ONOFF = sorted(t for t, r in R.items() if "reasoning_effort" not in r.get("reads", []) and "enable_thinking" in r.get("reads", []))
assert n_tpl == 86 and n_ok == 80, (n_tpl, n_ok)
assert len(READS) == 13, READS
assert len(ONOFF) == 26, len(ONOFF)


def raw(t, lv):
    return R[t]["results"]["unset"][lv]


def vl(t, lv):
    return R[t]["results"]["vllm"][lv]


def accepted(t):
    return [lv for lv in LEVELS if raw(t, lv)["kind"] != "error"]


Q4 = "Qwen4-35B-A3B.jinja"
assert [lv for lv in LEVELS if raw(Q4, lv)["kind"] == "error"] == ["none", "minimal", "medium", "max"]
assert raw(Q4, "high")["kind"] == "default" and raw(Q4, "low")["kind"] == "level" and raw(Q4, "xhigh")["kind"] == "level"
assert raw(Q4, "off")["kind"] == "level"
assert "Supported efforts are xhigh, high, low and off" in raw(Q4, "medium")["msg"]
GO = "openai-gpt-oss-120b.jinja"
assert raw(GO, "medium")["kind"] == "default"
assert all(raw(GO, lv)["kind"] == "level" and raw(GO, lv)["verbatim"] for lv in ["none", "off", "minimal", "xhigh", "max"])
assert raw(GO, "low")["verbatim"] and raw(GO, "high")["verbatim"]   # the template lists no levels at all
HY = "tencent-Hy3.jinja"
assert [lv for lv in LEVELS if raw(HY, lv)["kind"] != "error"] == ["low", "high"]
IK = "thinkingmachines-Inkling.jinja"
assert raw(IK, "xhigh")["kind"] == "error" and raw(IK, "off")["kind"] == "error" and raw(IK, "high")["kind"] == "default"
IK2 = "thinkingmachines-Inkling-2-Small.jinja"
assert raw(IK2, "xhigh")["kind"] == "level" and raw(IK2, "off")["kind"] == "error"
K2 = "IFM-K2-Horizon.jinja"
assert [lv for lv in LEVELS if raw(K2, lv)["kind"] != "error"] == ["low", "medium", "high"] and raw(K2, "high")["kind"] == "default"
SO = "upstage-Solar-Open-100B.jinja"
assert [lv for lv in LEVELS if raw(SO, lv)["kind"] == "level"] == ["minimal", "low"]
assert raw(SO, "minimal")["same_as"] == ["low"]
MS = "muse-spark.jinja"
assert [lv for lv in LEVELS if raw(MS, lv)["kind"] == "level"] == ["minimal", "low", "medium", "high"]
assert all(raw(MS, lv)["kind"] == "default" for lv in ["none", "off", "xhigh", "max"])
DS4 = "deepseek-ai-DeepSeek-V4.jinja"
assert all(raw(DS4, lv)["kind"] == "default" for lv in LEVELS)          # needs thinking on to read it
assert vl(DS4, "max")["kind"] == "level" and vl(DS4, "max")["same_as"] == []
assert set(vl(DS4, "high")["same_as"]) >= {"low", "medium", "xhigh"}
DSF = "deepseek-ai-DeepSeek-V4-Flash-0731.jinja"
assert vl(DSF, "high")["same_as"] == [] and vl(DSF, "max")["same_as"] == []
GM = "google-gemma-4-31B-it.jinja"
assert vl(GM, "none")["kind"] == "default"
assert all(vl(GM, lv)["kind"] == "level" and len(vl(GM, lv)["same_as"]) == 6 for lv in LEVELS if lv != "none")
for t in ONOFF:      # templates that never read reasoning_effort: the value alone never changes the prompt
    assert all(raw(t, lv)["kind"] == "default" for lv in LEVELS), t
assert R[Q4]["results"]["false"]["(unset)"]["kind"] == "base" and raw(Q4, "off")["kind"] == "level"
assert all(vl(Q4, lv)["kind"] == "error" for lv in ["none", "minimal", "medium", "max"])

# llama-server, measured
def srv(t, lv, d=S):
    return d[t]["results"][lv]
assert srv(Q4, "medium")["apply_status"] == 400 and 'supported levels: low, high, xhigh' in srv(Q4, "medium")["apply_error"]
assert srv(Q4, "bogus")["apply_status"] == 500
assert srv(Q4, "off")["apply_status"] == 200 and srv(Q4, "off")["same_as"] == ["none"]
assert srv(Q4, "high")["same_as_default"] is True
assert srv(HY, "bogus")["apply_status"] == 400 and srv(K2, "bogus")["apply_status"] == 500
assert srv(GO, "max")["apply_status"] == 200 and srv(GO, "max")["same_as_default"] is False
assert srv(IK, "xhigh")["apply_status"] == 400
for t in ["Qwen3.5-4B.jinja", "Qwen-Qwen3-0.6B.jinja", GM, "GLM-4.7-Flash.jinja", "deepseek-ai-DeepSeek-V3.1.jinja"]:
    for lv in ["minimal", "low", "medium", "high", "xhigh", "max", "bogus"]:
        assert srv(t, lv)["apply_status"] == 200 and srv(t, lv)["same_as_default"], (t, lv)
    assert not srv(t, "none")["same_as_default"] and srv(t, "none")["same_as"] == ["off"], t
for t in S:
    for lv, c in S[t]["results"].items():
        if c["apply_status"] != 200:
            assert c["chat_status"] == c["apply_status"], (t, lv)
        elif c["chat_status"] != 200:
            assert "peg-native format" in c["chat_error"], (t, lv, c["chat_error"])
assert srv(Q4, "off", S_OLD)["apply_status"] == 500 and "Conflicting thinking settings" in srv(Q4, "off", S_OLD)["apply_error"]
assert srv(Q4, "medium", S_OLD)["apply_status"] == 400

# ---------------------------------------------------------------- tables
NICE = {
    "Qwen4-35B-A3B.jinja": "Qwen4 (35B-A3B)", "openai-gpt-oss-120b.jinja": "gpt-oss (120b/20b)",
    "deepseek-ai-DeepSeek-V4.jinja": "DeepSeek V4", "deepseek-ai-DeepSeek-V4-Flash-0731.jinja": "DeepSeek V4 Flash 0731",
    "tencent-Hy3.jinja": "Tencent Hunyuan Hy3", "IFM-K2-Horizon.jinja": "IFM K2 Horizon",
    "thinkingmachines-Inkling.jinja": "Inkling", "thinkingmachines-Inkling-2-Small.jinja": "Inkling 2 Small",
    "upstage-Solar-Open-100B.jinja": "Solar Open 100B", "muse-spark.jinja": "Muse Spark",
    "Cohere2MoE.jinja": "Cohere2 MoE", "OVHaiLLM-Olala-v1.0-mini.jinja": "OVHaiLLM Olala v1.0 mini",
    "llm-jp-llm-jp-4.1-8b-thinking.jinja": "llm-jp-4.1-8b-thinking",
    "Qwen3.5-4B.jinja": "Qwen3.5", "Qwen-Qwen3-0.6B.jinja": "Qwen3", "google-gemma-4-31B-it.jinja": "Gemma 4",
    "GLM-4.7-Flash.jinja": "GLM-4.7-Flash", "deepseek-ai-DeepSeek-V3.1.jinja": "DeepSeek V3.1",
}
DEFAULTS = {Q4: "high", GO: "medium", "llm-jp-llm-jp-4.1-8b-thinking.jinja": "medium", "OVHaiLLM-Olala-v1.0-mini.jinja": "medium",
            K2: "high", IK: "high (0.9)", IK2: "high (0.9)", SO: "high", HY: "no_think", MS: "(none: no strength line)",
            "Cohere2MoE.jinja": "thinking on", DS4: "thinking off; level read only with thinking on", DSF: "thinking off; level read only with thinking on"}
for t, d in DEFAULTS.items():
    lv = d.split(" ")[0]
    if lv in LEVELS:
        assert raw(t, lv)["kind"] == "default", (t, lv)
ORDER = [Q4, GO, DS4, DSF, HY, K2, IK, IK2, SO, MS, "Cohere2MoE.jinja", "OVHaiLLM-Olala-v1.0-mini.jinja", "llm-jp-llm-jp-4.1-8b-thinking.jinja"]
assert sorted(ORDER) == READS


def cell(c):
    k = c["kind"]
    if k == "error":
        msg = c["msg"].split(": ", 1)[-1]
        return '<td class="bad" title="%s">error</td>' % E(msg)
    if k == "default":
        return "<td>= default</td>"
    txt = "changes prompt"
    cls = "ok"
    if c.get("verbatim"):
        txt, cls = "printed as-is", "warn"
    if c.get("same_as"):
        txt += " (= %s)" % ", ".join(c["same_as"])
    return '<td class="%s">%s</td>' % (cls, E(txt))


def template_table(rowsel, mode):
    out = ['<div class="tw"><table><thead><tr><th>Model (template)</th><th>Default</th>']
    out += ["<th><code>%s</code></th>" % lv for lv in LEVELS] + ["</tr></thead><tbody>"]
    for t in rowsel:
        out.append("<tr><td>%s</td><td>%s</td>" % (E(NICE[t]), E(DEFAULTS.get(t, ""))))
        for lv in LEVELS:
            if mode == "vllm" and lv not in VLLM_LITERAL:
                out.append('<td class="bad">400 (vLLM)</td>')
            else:
                out.append(cell((raw if mode == "raw" else vl)(t, lv)))
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "\n".join(out)


def server_cell(c):
    if c["apply_status"] != 200:
        m = c["apply_error"].strip().splitlines()[-1]
        return '<td class="bad" title="%s">%d</td>' % (E(m), c["apply_status"])
    if c["same_as_default"]:
        return "<td>= default</td>"
    return '<td class="ok">changes prompt%s</td>' % (" (= %s)" % ", ".join(c["same_as"]) if c.get("same_as") else "")


SROWS = [Q4, GO, DS4, DSF, HY, K2, IK, IK2, SO, MS, "Qwen3.5-4B.jinja", "Qwen-Qwen3-0.6B.jinja", GM, "GLM-4.7-Flash.jinja", "deepseek-ai-DeepSeek-V3.1.jinja"]
SLEV = LEVELS + ["bogus"]
st = ['<div class="tw"><table><thead><tr><th>Model (template)</th>'] + ["<th><code>%s</code></th>" % lv for lv in SLEV] + ["</tr></thead><tbody>"]
for t in SROWS:
    st.append("<tr><td>%s</td>%s</tr>" % (E(NICE[t]), "".join(server_cell(srv(t, lv)) for lv in SLEV)))
st.append("</tbody></table></div>")
SERVER_TABLE = "\n".join(st)

ONOFF_NAMES = ", ".join(E(t[:-6]) for t in ONOFF)

sample = open(os.path.join(HERE, "effortcheck_sample.txt"), encoding="utf-8").read().strip()

# ---------------------------------------------------------------- page
FAQ = [
    ("Why does Qwen4 return \"Unexpected reasoning effort medium\"?",
     "Qwen4's chat template accepts only xhigh, high, low and off, and raises on anything else, including medium, minimal, max and none. "
     "high is the default. On llama-server (b12431 or later) medium is answered with HTTP 400 \"reasoning_effort \\\"medium\\\" is not supported by the chat template, supported levels: low, high, xhigh\". "
     "vLLM answers 400 with the template's own message. Send low, high or xhigh instead."),
    ("How do I turn thinking off for Qwen4?",
     "On llama-server b12969 or later send \"reasoning_effort\": \"none\" or \"off\"; both give the same prompt. On b12968 and earlier, \"off\" fails with HTTP 500 "
     "\"Conflicting thinking settings: enable_thinking=true with reasoning_effort=off\" (measured on b12966). If your vLLM build renders Qwen4 with the Jinja template, \"none\" raises there, "
     "so send \"chat_template_kwargs\": {\"reasoning_effort\": \"off\"} or {\"enable_thinking\": false}; vLLM main (2026-12-05) has its own Qwen4 encoder that maps none to off."),
    ("Does gpt-oss accept reasoning_effort max or xhigh?",
     "Its chat template does not check the value: low, medium (the default) and high are the trained levels, and any other string is printed as-is into the system prompt "
     "(\"Reasoning: max\"), with no error from the template or from llama-server. vLLM renders gpt-oss with Harmony instead and answers 400 "
     "\"reasoning_effort='max' is not supported by Harmony. Supported values are: high, medium, low.\""),
    ("Why does reasoning_effort have no effect on Qwen3, Qwen3.5, Gemma 4 or GLM?",
     "Their chat templates do not read reasoning_effort at all, only enable_thinking. In these templates low, medium, high, xhigh and max give exactly the same prompt as sending nothing. "
     "Only on/off matters: llama-server turns none and off into enable_thinking=false, and vLLM (v0.22.0 and later) and SGLang set enable_thinking to false for none and true for every other value."),
    ("Claude Code sends reasoning_effort high and my server returns 500. How do I map it?",
     "Qwen3.8's template accepts xhigh, medium and low but not high (Qwen3.8-27B discussion #147 reports HTTP 500 on vLLM 0.27.1). "
     "vLLM v0.33.0 and later can rewrite values with --reasoning-effort-map '{\"high\": \"xhigh\"}', which applies to Chat Completions, Responses and Anthropic Messages requests. "
     "On llama-server you can pin a level for all requests with --reasoning-effort LEVEL."),
    ("How do I check which values my own server honors?",
     "Run effortcheck.py from this page against the server. It renders the prompt for each value without generating (llama-server /apply-template, vLLM /tokenize), "
     "sends each value to /v1/chat/completions for the real HTTP status, and labels each value REJECTED, DEFAULT (same prompt as sending nothing) or HONORED, listing values that give identical prompts."),
]

DESC = "reasoning_effort levels aren't standard: Qwen4 takes off/low/high/xhigh, gpt-oss prints any value, Qwen3 ignores it. Per-model table, engine behavior, checker."
assert 150 <= len(DESC) <= 160, len(DESC)
TITLE = "reasoning_effort: which levels each model and engine honor"
assert len(TITLE) <= 60

jsonld = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle", "@id": URL + "#article",
     "headline": "Which reasoning_effort values does each model and engine actually honor?",
     "description": DESC, "url": URL, "datePublished": TODAY, "dateModified": TODAY, "inLanguage": "en",
     "author": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"},
     "publisher": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"},
     "mainEntityOfPage": URL},
    {"@type": "SoftwareSourceCode", "@id": URL + "#code", "name": "effortcheck.py",
     "description": "Checks each reasoning_effort value against a running OpenAI-compatible server and reports whether it is rejected, ignored (same prompt as sending nothing) or honored.",
     "programmingLanguage": "Python", "url": URL + "effortcheck.py", "version": "1.0",
     "license": "https://opensource.org/licenses/MIT", "isAccessibleForFree": True},
    {"@type": "FAQPage", "@id": URL + "#faq", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 2, "name": "reasoning_effort levels by model and engine", "item": URL}]},
]}

STYLE = open(os.path.join(HERE, "style.css"), encoding="utf-8").read()

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(TITLE)}</title>
<meta name="description" content="{E(DESC)}">
<link rel="canonical" href="{URL}">
<meta property="og:type" content="article">
<meta property="og:title" content="{E(TITLE)}">
<meta property="og:description" content="{E(DESC)}">
<meta property="og:url" content="{URL}">
<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>
<style>
{STYLE}
</style>
</head>
<body>
<main>
<p class="meta"><a href="/en/">Answers for LLM inference engineers</a></p>
<h1>Which reasoning_effort values does each model and engine actually honor?</h1>

<p class="lede"><strong>None of the level names are standard: the model's chat template decides, and a value it does not know is either rejected or silently ignored.</strong>
Qwen4 accepts only <code>off</code>, <code>low</code>, <code>high</code> (default) and <code>xhigh</code>, and raises on <code>medium</code>, <code>minimal</code>, <code>max</code> and <code>none</code>.
gpt-oss's template prints any string as-is (<code>Reasoning: max</code>) without an error. Tencent Hy3 takes <code>no_think</code> (its default), <code>low</code> and <code>high</code>.
Qwen3, Qwen3.5, Gemma 4, GLM and DeepSeek V3.x do not read <code>reasoning_effort</code> at all: every level gives the same prompt, and only on/off matters.
The engines then differ: vLLM accepts only <code>none</code>&hellip;<code>max</code> and returns 400 with the template's message;
llama-server returns 400 for standard names the template rejects (b12431+) but usually 500 for other strings; SGLang returns 400; Ollama's Qwen4 renderer turns unknown values, even <code>off</code>, into <code>high</code> without an error.
<a href="effortcheck.py">effortcheck.py</a> tells you which values your own server honors.</p>
<p class="meta">Published {TODAY} &middot; Templates: all {n_tpl} chat templates in llama.cpp's <code>models/templates</code> at commit {LCPP} ({TODAY}), rendered with jinja2 3.1.6 the way transformers' <code>apply_chat_template</code> does &middot;
llama-server measured at {LCPP} (b13008+4) and b12966 on CPU with a tiny random-weight model &middot; vLLM v0.34.0 (and every minor from v0.18.0), SGLang v0.5.23 and Ollama v0.40.22-rc0 read from source, not run</p>

<h2 id="qwen4">Why does Qwen4 reject reasoning_effort "medium"?</h2>
<p>Because its chat template only knows <code>xhigh</code>, <code>high</code>, <code>low</code> and <code>off</code>. Clients built for OpenAI's names (<code>minimal</code>, <code>medium</code>) or for other models (<code>max</code>) hit the template's <code>raise_exception</code>.</p>
<p>The template (lines 94&ndash;113) checks the value and also checks it against <code>enable_thinking</code>:</p>
<pre><code>Unexpected reasoning effort medium. Supported efforts are xhigh, high, low and off.
Conflicting thinking settings: enable_thinking=true with reasoning_effort=off.
Conflicting thinking settings: enable_thinking=false with reasoning_effort=low.</code></pre>
<p>The second line is why <code>off</code> failed on llama-server before b12969: the server passed <code>off</code> to the template with thinking still enabled (HTTP 500, measured on b12966). From b12969 (<a href="https://github.com/ggml-org/llama.cpp/pull/33626">#33626</a>, 2026-12-03) llama-server treats <code>off</code> like <code>none</code>. Each accepted level only changes one line of the system prompt (<code>Reasoning effort is set to low.</code>); <code>off</code> also closes the think block.</p>

<h2 id="templates">Which values does each model's chat template accept?</h2>
<p>{len(READS)} of the {n_tpl} templates read <code>reasoning_effort</code>, and no two agree on the set. The table renders each template with only <code>reasoning_effort</code> set, exactly as transformers (and so vLLM and SGLang) would.</p>
<p class="note">&ldquo;= default&rdquo;: byte-identical to the prompt without <code>reasoning_effort</code>. &ldquo;changes prompt (= x)&rdquo;: a different prompt, identical to the one for x. &ldquo;printed as-is&rdquo;: the template writes whatever string it gets into the prompt without checking it (gpt-oss, llm-jp, Olala), so a misspelled or unknown level reaches the model with no error. For gpt-oss, vLLM's Harmony path accepts only <code>low</code>, <code>medium</code> and <code>high</code>. &ldquo;error&rdquo;: the template raised (hover for the message).</p>
{template_table(ORDER, "raw")}
<p>DeepSeek V4 reads the level only when thinking is on (<code>thinking</code> or <code>enable_thinking</code>). With thinking on, only <code>max</code> adds a prompt block in DeepSeek V4; DeepSeek V4 Flash 0731 adds one for <code>high</code> and a different one for <code>max</code>, and every other value gives one identical prompt. Muse Spark maps <code>minimal</code>/<code>low</code>/<code>medium</code>/<code>high</code> to a &ldquo;Reasoning strength: 1/16/64/256&rdquo; line and ignores the rest.</p>
<p><strong>{len(ONOFF)} templates read only an on/off switch</strong> (<code>enable_thinking</code>) and never <code>reasoning_effort</code>: {ONOFF_NAMES}. For all of them, every value gives the same prompt as sending nothing.</p>

<h2 id="vllm">What does vLLM do with reasoning_effort?</h2>
<p>vLLM v0.34.0 accepts only <code>none</code>, <code>minimal</code>, <code>low</code>, <code>medium</code>, <code>high</code>, <code>xhigh</code>, <code>max</code> (anything else, including <code>off</code>, is a 400 validation error), puts the value into the template as <code>reasoning_effort</code>, and sets <code>enable_thinking</code> to <code>effort != "none"</code> unless your <code>chat_template_kwargs</code> already has it.</p>
<div class="tw"><table><thead><tr><th>vLLM</th><th>What changed for <code>reasoning_effort</code> on <code>/v1/chat/completions</code></th></tr></thead><tbody>
<tr><td class="n">v0.18.0&ndash;v0.20.x</td><td>Accepts <code>none</code>, <code>low</code>, <code>medium</code>, <code>high</code>; passes the value to the template as <code>reasoning_effort</code></td></tr>
<tr><td class="n">v0.21.0</td><td>Also accepts <code>minimal</code>, <code>xhigh</code>, <code>max</code></td></tr>
<tr><td class="n">v0.22.0</td><td>Also sets <code>enable_thinking = (effort != "none")</code> unless the request&rsquo;s <code>chat_template_kwargs</code> has <code>enable_thinking</code></td></tr>
<tr><td class="n">v0.33.0</td><td><code>--reasoning-effort-map</code> rewrites a requested value to one the template supports (e.g. <code>'{{"high": "xhigh"}}'</code>); values not listed pass unchanged</td></tr>
</tbody></table></div>
<p>When the template raises, <code>/v1/chat/completions</code> answers HTTP 400 with the exception text (same in the v0.27.0, v0.29.0 and v0.34.0 source); discussion #147 reports HTTP 500 from the Anthropic-style <code>/v1/messages</code> endpoint of v0.27.1. A top-level <code>reasoning_effort</code> overrides <code>chat_template_kwargs.reasoning_effort</code> (the request fields are merged over your kwargs). Some models are not rendered with the Jinja template at all: gpt-oss goes through Harmony (only <code>low</code>, <code>medium</code>, <code>high</code>; <code>none</code> and others are 400), and DeepSeek V4 has its own encoder in <code>vllm/tokenizers/deepseek_v4.py</code> that maps <code>none</code> to no thinking, <code>minimal</code>/<code>low</code>/<code>medium</code> to <code>low</code>, <code>max</code> to <code>max</code> and anything else to <code>high</code>. Inkling has its own renderer too, and vLLM main (2026-12-05) adds one for Qwen4. For models rendered with the Jinja template, this is what each request value produces on v0.34.0:</p>
{template_table([HY, K2, SO, MS, "OVHaiLLM-Olala-v1.0-mini.jinja", GM], "vllm")}
<p class="note">Gemma 4: <code>none</code> keeps the default (thinking off); every other value turns thinking on and gives one identical prompt, so <code>low</code> and <code>max</code> behave the same.</p>

<h2 id="llama-server">What does llama-server do with reasoning_effort?</h2>
<p>At model load llama-server renders the template with <code>none</code>, <code>minimal</code>, <code>low</code>, <code>medium</code>, <code>high</code>, <code>xhigh</code>, <code>max</code>; a name other than <code>none</code> that the template raises on is answered with 400 and the list of levels it found. Any other string is passed through, and if the template raises on it you get the raw Jinja exception, usually as 500.</p>
<p><code>none</code> and <code>off</code> also set <code>enable_thinking</code> to false; <code>none</code> is passed on only if the probe found it as a level, and <code>off</code> (not probed) never is. Measured with <code>POST /apply-template</code> (the same request parsing as <code>/v1/chat/completions</code>) on llama.cpp {LCPP}; status codes on <code>/v1/chat/completions</code> were the same:</p>
{SERVER_TABLE}
<p class="note">Hover a status for the message. <code>bogus</code> stands for any non-standard string. Whether a template exception becomes 400 or 500 depends on the code path: Hy3 fails while llama-server builds its parser (&ldquo;Unable to generate parser for this template&rdquo;, 400), Qwen4 and K2 Horizon while rendering (500).</p>
<div class="tw"><table><thead><tr><th>llama.cpp build</th><th>Change</th></tr></thead><tbody>
<tr><td class="n">b10121</td><td><code>"none"</code> disables reasoning; other values ignored (<a href="https://github.com/ggml-org/llama.cpp/pull/26045">#26045</a>, 2026-07-24)</td></tr>
<tr><td class="n">b10434</td><td>Other values are passed to the template as <code>reasoning_effort</code> (2026-08-14)</td></tr>
<tr><td class="n">b12431</td><td>Standard names the template rejects are answered with 400 instead of a template exception (<a href="https://github.com/ggml-org/llama.cpp/pull/32332">#32332</a>, 2026-11-16)</td></tr>
<tr><td class="n">b12624</td><td><code>none</code> is also passed to templates that list it as a level (<a href="https://github.com/ggml-org/llama.cpp/pull/32763">#32763</a>, 2026-11-21)</td></tr>
<tr><td class="n">b12969</td><td><code>off</code> disables reasoning like <code>none</code> (<a href="https://github.com/ggml-org/llama.cpp/pull/33626">#33626</a>, 2026-12-03)</td></tr>
</tbody></table></div>
<p><code>--reasoning-effort LEVEL</code> (or <code>LLAMA_ARG_REASONING_EFFORT</code>) sets a default level for requests that do not send one.</p>

<h2 id="sglang-ollama">What do SGLang and Ollama do?</h2>
<p>SGLang passes the value to the template and returns 400 when the template raises; Ollama's built-in Qwen4 renderer never errors and quietly uses <code>high</code> for names it does not list.</p>
<ul>
<li><strong>SGLang v0.5.23</strong> accepts <code>none</code>, <code>minimal</code>, <code>low</code>, <code>medium</code>, <code>high</code>, <code>xhigh</code>, <code>ultra</code>, <code>max</code> or a number from 0.0 to 0.99. It sets <code>thinking</code> and <code>enable_thinking</code> (if you did not) to <code>effort != "none"</code>. Unlike vLLM, <code>chat_template_kwargs.reasoning_effort</code> wins over the top-level field: the kwargs are applied after it. Template exceptions become 400.</li>
<li><strong>Ollama v0.40.22-rc0</strong>, <code>/v1/chat/completions</code>: <code>none</code> turns thinking off. For a model whose renderer lists named levels the requested name is passed on; the Qwen4 renderer (<code>model/renderers/qwen4.go</code>) lists <code>false</code>, <code>low</code>, <code>high</code>, <code>xhigh</code>, and <code>ResolveThinking</code> (<code>model/renderers/thinking.go</code>) replaces any string it does not list with the default <code>high</code>. So <code>none</code> turns thinking off, but the string <code>off</code>, <code>medium</code> and <code>max</code> all return 200 and think at <code>high</code>.</li>
</ul>

<h2 id="check">How do I check which values my server honors?</h2>
<p>Run <a href="effortcheck.py">effortcheck.py</a> (Python 3.8+, standard library only). It renders the prompt for each value without generating tokens where the server allows it (llama-server <code>/apply-template</code>, vLLM <code>/tokenize</code>), sends each value to <code>/v1/chat/completions</code> for the real status, and labels it.</p>
<pre><code>python3 effortcheck.py --base-url http://localhost:8080/v1 --model qwen4
python3 effortcheck.py --base-url http://localhost:8000/v1 --model Qwen/Qwen4-35B-A3B --max-tokens 2048 --levels off,low,high,xhigh</code></pre>
<p>Output against llama-server {LCPP} with the Qwen4 template:</p>
<pre><code>{E(sample)}</code></pre>
<p class="note">DEFAULT means the prompt is identical to sending no <code>reasoning_effort</code>: either the value is the template's default (here <code>high</code>) or the template ignores it. With <code>--max-tokens</code> it also reports reasoning length per value from the real model; in our runs the model was random, so we report no lengths. The vLLM path sends the value inside <code>chat_template_kwargs</code> together with <code>enable_thinking</code>, as vLLM's chat endpoint does, because v0.34.0's <code>/tokenize</code> ignores a top-level <code>reasoning_effort</code>; it was tested against a stand-in that reproduces v0.34.0's validation and rendering, not against vLLM itself.</p>

<h2 id="faq">FAQ</h2>
<dl>
{"".join("<dt>%s</dt><dd>%s</dd>" % (E(q), E(a)) for q, a in FAQ)}
</dl>

<h2 id="method">How was this measured?</h2>
<p>Templates: all {n_tpl} files in llama.cpp's <code>models/templates</code> (copies of the models' Hugging Face chat templates that llama.cpp tests against) at {LCPP}, each rendered for one user message with no <code>reasoning_effort</code> and with each of the 8 values, under <code>enable_thinking</code> unset, true and false, plus the kwargs vLLM v0.34.0 sends; {n_ok} rendered without extra inputs (the other 6 are TTS, translation or function-calling templates that need other fields). The environment matches transformers' (sandboxed jinja2, <code>trim_blocks</code>, <code>lstrip_blocks</code>, <code>loopcontrols</code>, <code>raise_exception</code>, the <code>generation</code> tag). A model's own repository can have a newer template than this copy; Qwen3.8, for example, is not in the set.</p>
<p>llama-server: built from {LCPP} and b12966 (CPU), run with a 2-layer random-weight Qwen3-architecture GGUF and <code>--chat-template-file</code> for 15 templates, 9 values each, on <code>/apply-template</code> and <code>/v1/chat/completions</code> (<code>max_tokens</code> 1); one request per cell, all deterministic. Some chat requests failed with 500 &ldquo;does not match the expected peg-native format&rdquo; because the random model's output does not parse; those are not effort errors and are not shown. Engine histories: the request-handling source of every vLLM minor release v0.18.0&ndash;v0.34.0, llama.cpp commits mapped to their first build tag, SGLang v0.5.23 and Ollama v0.40.22-rc0 source. Scripts and data: <code>render_templates.py</code>, <code>server_matrix.py</code>, <code>build_page.py</code> (it asserts every fact above against the data).</p>
<p>Related: <a href="/en/disable-thinking-request-field-check/">How to turn thinking off per request on each server</a> &middot; <a href="/en/tool-call-parser-conformance-check/">vLLM tool call parser conformance</a> &middot; <a href="/en/generation-stop-tokens-check/">Why a model does not stop generating</a></p>

<h2 id="sources">Sources</h2>
<ul>
<li>llama.cpp <a href="https://github.com/ggml-org/llama.cpp/tree/master/models/templates">models/templates</a>, <a href="https://github.com/ggml-org/llama.cpp/blob/master/tools/server/server-common.cpp">tools/server/server-common.cpp</a>, <a href="https://github.com/ggml-org/llama.cpp/blob/master/common/jinja/caps.cpp">common/jinja/caps.cpp</a>, <a href="https://github.com/ggml-org/llama.cpp/blob/master/common/arg.cpp">common/arg.cpp</a>; PRs <a href="https://github.com/ggml-org/llama.cpp/pull/26045">#26045</a>, <a href="https://github.com/ggml-org/llama.cpp/pull/32332">#32332</a>, <a href="https://github.com/ggml-org/llama.cpp/pull/32763">#32763</a>, <a href="https://github.com/ggml-org/llama.cpp/pull/33626">#33626</a></li>
<li>vLLM <a href="https://github.com/vllm-project/vllm/blob/v0.34.0/vllm/entrypoints/openai/chat_completion/protocol.py">chat_completion/protocol.py</a>, <a href="https://github.com/vllm-project/vllm/blob/v0.34.0/vllm/renderers/hf.py">renderers/hf.py</a>, <a href="https://github.com/vllm-project/vllm/blob/v0.34.0/vllm/entrypoints/common/cli_args.py">entrypoints/common/cli_args.py</a>, <a href="https://github.com/vllm-project/vllm/blob/v0.34.0/vllm/entrypoints/openai/parser/harmony_utils.py">parser/harmony_utils.py</a>, <a href="https://github.com/vllm-project/vllm/blob/v0.34.0/vllm/tokenizers/deepseek_v4.py">tokenizers/deepseek_v4.py</a>, <a href="https://github.com/vllm-project/vllm/blob/main/vllm/renderers/qwen4.py">renderers/qwen4.py (main)</a></li>
<li>SGLang <a href="https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/entrypoints/openai/protocol.py">entrypoints/openai/protocol.py</a>, <a href="https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/entrypoints/openai/serving_chat.py">serving_chat.py</a></li>
<li>Ollama <a href="https://github.com/ollama/ollama/blob/main/openai/openai.go">openai/openai.go</a>, <a href="https://github.com/ollama/ollama/blob/main/model/renderers/qwen4.go">model/renderers/qwen4.go</a></li>
<li>Reports: <a href="https://huggingface.co/Qwen/Qwen3.8-27B/discussions/147">Qwen3.8-27B discussion #147</a>, <a href="https://huggingface.co/Qwen/Qwen3.8-27B/discussions/136">#136</a>, <a href="https://github.com/vllm-project/vllm/issues/38560">vLLM #38560</a>, <a href="https://github.com/mostlygeek/llama-swap/issues/958">llama-swap #958</a>, <a href="https://github.com/CherryHQ/cherry-studio/issues/14981">cherry-studio #14981</a>, <a href="https://forums.developer.nvidia.com/t/deepseek-ai-deepseek-v4-pro-reasoning-effort-parameter-silently-ignored-on-hosted-api/378468">NVIDIA forum 378468</a></li>
</ul>
</main>
</body>
</html>
"""
assert not any(ord(c) > 0x2FFF for c in page), "non-Latin text in page"
os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(page)
print("wrote", os.path.join(OUT, "index.html"), len(page), "bytes")
