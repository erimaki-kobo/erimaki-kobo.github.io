#!/usr/bin/env python3
"""Build en/llama-cpp-split-mode-tensor-support-lookup/ from the history read by extract.py.

usage: python3 build_page.py <hist.json> <out dir> [YYYY-MM-DD published] [YYYY-MM-DD modified]

Writes index.html and data.json. Every number and build in the prose comes from hist.json; the
sentences that name specific builds are guarded by asserts, so a changed history stops the build
until the text is re-read.
"""
import html, json, re, sys
from pathlib import Path

HERE = Path(__file__).parent
H = json.load(open(sys.argv[1]))
OUT = Path(sys.argv[2])
PUB = sys.argv[3] if len(sys.argv) > 3 else "2026-11-30"
MOD = sys.argv[4] if len(sys.argv) > 4 else PUB
SLUG = "llama-cpp-split-mode-tensor-support-lookup"
URL = "https://erimaki-kobo.github.io/en/%s/" % SLUG
GH = "https://github.com/ggml-org/llama.cpp"
FIRST, NEWEST = H["first_tag"], H["newest_tag"]
DATES = H["dates"]
e = html.escape


def n(b):
    return int(b[1:])


def prnum(subject):
    m = re.search(r"\(#(\d+)\)\s*$", subject)
    return int(m.group(1)) if m else None


def pr(num):
    return '<a href="%s/pull/%d">#%d</a>' % (GH, num, num)


def bd(b):
    return "%s (%s)" % (b, DATES[b])


# ---- architectures ------------------------------------------------------------------------------
archs = []
for a in H["archs"]:
    hist = [[h["build"], h["status"], prnum(h["subject"])] for h in a["hist"]]
    assert all(h[1] in ("accepted", "refused") for h in hist), a   # no architecture name was removed in the range
    archs.append({"name": a["name"], "now": a["now"], "hist": hist, "note": a["note"]})
A = {a["name"]: a for a in archs}
refused = [a for a in archs if a["now"] == "refused"]
flipped = [a for a in archs if len(a["hist"]) > 1]
initial_refused = [a["name"] for a in archs if a["hist"][0] == [FIRST, "refused", prnum("x (#19378)")]]
added_later = [a for a in archs if a["hist"][0][0] != FIRST]
N_ARCH, N_REF = len(archs), len(refused)
arrived_refused = [a for a in added_later if a["hist"][0][1] == "refused"]
ended_on = [a for a in flipped if a["now"] == "accepted"]
ended_off = [a for a in flipped if a["now"] == "refused"]

# ---- the guard ----------------------------------------------------------------------------------
g = H["guard"]
assert [x["form"] for x in g] == ["devices-ok", "devices-empty", "params"], g
G_DEAD_FIRST, G_FIXED = g[1]["build"], g[2]["build"]
tags_sorted = sorted(DATES, key=n)
G_DEAD_LAST = tags_sorted[tags_sorted.index(G_FIXED) - 1]
PR_DEAD, PR_FIX = prnum(g[1]["subject"]), prnum(g[2]["subject"])

# ---- messages -----------------------------------------------------------------------------------
M = H["msgs"]


def span(key):
    sp = M[key]["spans"]
    assert len(sp) == 1, (key, sp)
    return sp[0]


def first(key):
    return span(key)["first"]


MSGS = [
    ("arch", "LLAMA_SPLIT_MODE_TENSOR not implemented for architecture 'X'", ["not implemented for architecture"], "error",
     "The architecture is on the deny list of your build. Load with <code>-sm layer</code>, or use a build that accepts it (lookup above)."),
    ("hadamard", "LLAMA_SPLIT_MODE_TENSOR is not supported for models with Hadamard-folded weights (prism.hadamard), use -sm layer", ["Hadamard-folded"], "error",
     "The GGUF carries <code>prism.hadamard</code> metadata. The check is on the file, not the architecture: use <code>-sm layer</code>."),
    ("fa", "SPLIT_MODE_TENSOR requires flash_attn to be enabled", ["requires flash_attn"], "error",
     "You passed <code>-fa off</code>. Remove it or pass <code>-fa on</code>. With the default <code>auto</code> the mode turns flash attention on by itself."),
    ("kvq", "simultaneous use of SPLIT_MODE_TENSOR and KV cache quantization not implemented", ["KV cache quantization not implemented"], "error",
     "A quantized KV cache (<code>-ctk</code>/<code>-ctv q8_0</code> and similar) on an old build. Use <code>f16</code>, <code>bf16</code> or <code>f32</code> there, or update: the check was removed when quantized KV support landed."),
    ("fit", "llama_params_fit is not implemented for SPLIT_MODE_TENSOR, abort", ["llama_params_fit is not implemented", "failed to fit params"], "warning",
     "<code>--fit</code> (on by default) cannot size this mode. Despite the word abort it is logged as a warning and loading goes on with the values you gave. Set <code>--ctx-size</code> yourself; <code>-fit off</code> removes the line."),
    ("ndev", "LLAMA_SPLIT_MODE_TENSOR needs >= 1 devices", ["needs >= 1 devices"], "error",
     "No GPU device is left to build the meta device from. CPU devices are skipped for this mode, so this is a CPU-only build or a <code>--device</code> list without a GPU. Check <code>--list-devices</code>."),
    ("one", "SPLIT_MODE_TENSOR being used for a single device is not recommended", ["single device is not recommended"], "warning",
     "Only one device is in use. It runs; use <code>-sm none</code> or <code>-sm layer</code> instead."),
    ("sampler", "backend sampling not supported with SPLIT_MODE_TENSOR; using CPU", ["backend sampling not supported"], "warning",
     "Informational: the sampler runs on the CPU in this mode."),
    ("moecache", "MoE cache does not support tensor parallelism", ["MoE cache does not support"], "error",
     "Thrown by the MoE expert cache (<code>--moe-cache-mib</code>, 0 = disabled by default) for a model loaded with <code>-sm tensor</code>. Use one or the other."),
    ("multibuf", "multi buffers are not supported by the meta backend", ["multi buffers are not supported"], "abort",
     "A tensor landed in a buffer that was split into several allocations. Reporters in #22197 avoided it with a smaller <code>--ctx-size</code>; that issue was opened for a segfault, before this text was added."),
    ("mulmat", "unsupported mul_mat split states: node=...", ["unsupported mul_mat split states"], "abort",
     "The graph of this model multiplies two tensors that are split in a combination the meta backend has no rule for. Use <code>-sm layer</code> and report it upstream with the model."),
    ("op", "ggml op not implemented: OP", ["ggml op not implemented"], "abort",
     "The graph uses an operation the meta backend has no split rule for. Use <code>-sm layer</code>."),
    ("permview", "view of permuted tensor not implemented", ["view of permuted tensor"], "abort",
     "Same family: a view the meta backend cannot map back to a split axis. Use <code>-sm layer</code>."),
    ("assert_ne", "GGML_ASSERT(split_state.ne[j] * tensor->src[i]->ne[src_ss[i].axis] == sum * tensor->ne[split_state.axis]) failed", ["split_state.ne[j]", "Split State Failed"], "abort",
     "The split sizes of an input and of the result do not keep the same ratio (issue #22817: Qwen3.6-27B on three GPUs). The assert is gone from the source in newer builds: update."),
    ("assert_axis0", "GGML_ASSERT(tensor_axis_0 != nullptr) failed", ["tensor_axis_0 != nullptr"], "abort",
     "A weight was not found under the name the split rule expects (issue #24309: the NextN draft-head tensors of GLM-4.5 Air). The reporter's workaround was to prune that layer with <code>llama-quantize --prune-layers</code> plus two <code>--override-kv</code> values; otherwise <code>-sm layer</code>."),
    ("nccl_old", "NVIDIA Collective Communications Library (NCCL) is unavailable, multi GPU performance will be suboptimal", ["NCCL) is unavailable"], "warning",
     "The CUDA build has no NCCL. It runs, slower. Rebuild with NCCL installed (<code>-DGGML_CUDA_NCCL=ON</code> is the default) or update."),
    ("nccl_new", "NCCL not compiled in; falling back to internal AllReduce.", ["NCCL not compiled in"], "warning",
     "Same situation on newer builds, which now fall back to llama.cpp's own two-GPU all-reduce instead of the generic one."),
    ("nccl_virtual", "NCCL disabled: virtual devices in use; falling back to internal AllReduce", ["NCCL disabled: virtual devices"], "warning",
     "CUDA virtual devices are configured, which NCCL cannot use. Informational."),
]
msgs = []
for mid, text, keys, kind, fix in MSGS:
    sp = span(mid)
    # the text shown on the page starts with the literal that was tracked in the source
    probe = M[mid]["text"].replace("%s", "").strip()
    assert text.replace("OP", "").startswith(probe[:40]) or mid in ("op",), (mid, text, probe)
    msgs.append({"id": mid, "text": text, "keys": keys, "kind": kind, "fix": fix, "first": sp["first"], "gone": sp.get("gone"),
                 "added_pr": prnum(sp["first_subject"]), "gone_pr": prnum(sp.get("gone_subject", ""))})
MS = {m["id"]: m for m in msgs}
assert H["fit_is_warning"] and all(H["facts"].values())

# ---- claims the prose makes: stop if the history no longer says so ---------------------------------
assert (FIRST, NEWEST) == ("b8738", "b12997"), "re-read the page text: the range moved (%s..%s)" % (FIRST, NEWEST)
assert (N_ARCH, N_REF, len(initial_refused), len(added_later)) == (185, 46, 23, 60), (N_ARCH, N_REF, len(initial_refused), len(added_later))
assert (G_DEAD_FIRST, G_DEAD_LAST, G_FIXED, PR_DEAD, PR_FIX) == ("b9019", "b9975", "b9976", 22004, 24926)
EX = {
    "lfm2": [["b8738", "refused"], ["b10549", "accepted"]], "lfm2moe": [["b8738", "refused"], ["b10549", "accepted"]],
    "deepseek4": [["b9840", "refused"], ["b10604", "accepted"]],
    "qwen4exp": [["b10660", "accepted"], ["b10737", "refused"], ["b11313", "accepted"]],
    "glm5-next": [["b11279", "refused"], ["b12077", "accepted"]], "lfm3": [["b11938", "refused"], ["b12027", "accepted"]],
    "k2-horizon": [["b11454", "refused"], ["b11528", "accepted"]],
    "mellum": [["b9482", "accepted"], ["b11858", "refused"]], "flint": [["b11803", "accepted"], ["b11858", "refused"]],
    "laguna": [["b10087", "accepted"], ["b11912", "refused"]],
    "bloom": [["b8738", "accepted"], ["b12818", "refused"]], "jais": [["b8738", "accepted"], ["b12818", "refused"]],
    "refact": [["b8738", "accepted"], ["b12818", "refused"]], "apertus": [["b8738", "accepted"], ["b12898", "refused"]],
}
assert (len(arrived_refused), len(ended_on), len(ended_off)) == (22, 7, 7), (len(arrived_refused), len(ended_on), len(ended_off))
assert sorted(a["name"] for a in flipped) == sorted(EX), sorted(a["name"] for a in flipped)
for k, v in EX.items():
    assert [h[:2] for h in A[k]["hist"]] == v, (k, A[k]["hist"])
for k in ("qwen35", "qwen35moe", "qwen3next", "gemma4", "llama", "glm4moe", "gpt-oss"):
    assert k in A and A[k]["now"] == "accepted" and len(A[k]["hist"]) == 1, k
for k in ("kimi-k3", "kimi-k31", "deepseek2", "deepseek32", "minimax-m2", "minimax-m3", "mistral4", "mistral-large4", "gemma3n"):
    assert A[k]["now"] == "refused", k
assert (MS["kvq"]["first"], MS["kvq"]["gone"], MS["kvq"]["gone_pr"]) == ("b8738", "b9455", 23792)
assert (MS["assert_ne"]["gone"], MS["assert_ne"]["gone_pr"]) == ("b9455", 23792)
assert (MS["nccl_old"]["gone"], MS["nccl_new"]["first"], MS["nccl_new"]["added_pr"]) == ("b9095", "b9095", 22299)
assert [MS[k]["first"] for k in ("hadamard", "one", "sampler", "moecache", "multibuf", "mulmat", "nccl_virtual")] == ["b12779", "b10863", "b9263", "b11480", "b9877", "b10604", "b10043"]
assert all(MS[k]["first"] == FIRST and MS[k]["gone"] is None for k in ("arch", "fa", "fit", "ndev", "op", "permview", "assert_axis0"))
assert (first("env_p2p"), first("env_allreduce"), first("sycl_comm"), first("vk_comm"), first("rccl")) == ("b8804", "b9095", "b9788", "b12051", "b8738")
assert M["assert_size"]["spans"][0]["first"] == FIRST and M["assert_size"]["spans"][0]["gone"] == "b8940" and prnum(M["assert_size"]["spans"][0]["gone_subject"]) == 22362

# docs/multi-gpu.md at the newest tag: what it still lists
DOC = H["doc_multi_gpu"]
DOC_NAMES = {"Grok": "grok", "MPT": "mpt", "OLMoE": "olmoe", "DeepSeek2": "deepseek2", "GLM-DSA": "glm-dsa", "Nemotron-H": "nemotron_h",
             "Nemotron-H-MoE": "nemotron_h_moe", "Granite-Hybrid": "granitehybrid", "LFM2-MoE": "lfm2moe", "Minimax-M2": "minimax-m2",
             "Mistral4": "mistral4", "Kimi-Linear": "kimi-linear", "Jamba": "jamba", "Falcon-H1": "falcon-h1", "Mamba": "mamba", "Mamba2": "mamba2",
             "PLAMO2": "plamo2", "MiniCPM3": "minicpm3", "Gemma-3n": "gemma3n", "OLMo2": "olmo2", "BitNet": "bitnet", "T5": "t5"}
m = re.search(r"will fail with[^\n]*\n\n((?:\s+- \*\*[^\n]+\n)+)", DOC)
doc_listed = [x.strip() for line in m.group(1).strip().splitlines() for x in line.split(":** ", 1)[1].replace("(and the hybrid Mamba-attention models above)", "").split(",")]
assert sorted(doc_listed) == sorted(DOC_NAMES), doc_listed
doc_still_refused = [d for d in doc_listed if A[DOC_NAMES[d]]["now"] == "refused"]
doc_now_accepted = [d for d in doc_listed if A[DOC_NAMES[d]]["now"] == "accepted"]
N_DOC, N_DOC_MISSING = len(doc_listed), N_REF - len(doc_still_refused)
assert (N_DOC, doc_now_accepted, N_DOC_MISSING) == (22, ["LFM2-MoE"], 25), (N_DOC, doc_now_accepted, N_DOC_MISSING)
assert "KV cache quantization not implemented" in DOC and "NCCL) is unavailable" in DOC and "GGML_CUDA_ALLREDUCE" not in DOC
assert "Support for quantized KV cache is not implemented" in DOC

# issues: number -> (build the fix named in the thread landed in); read from first-parent history by hand, see README
ISSUE_FIX = {23843: "b9434", 29266: "b11125", 25276: "b9877"}
assert MS["multibuf"]["added_pr"] == 25276 and MS["multibuf"]["first"] == ISSUE_FIX[25276]

# ---- data.json -------------------------------------------------------------------------------------
used = {FIRST, NEWEST, G_DEAD_FIRST, G_DEAD_LAST, G_FIXED} | {h[0] for a in archs for h in a["hist"]} | {m["first"] for m in msgs} | {m["gone"] for m in msgs if m["gone"]}
data = {
    "source": GH, "first": FIRST, "newest": NEWEST, "newest_date": DATES[NEWEST], "commits_read": H["n_commits"], "tags": H["n_tags"],
    "guard_dead": [G_DEAD_FIRST, G_DEAD_LAST], "dates": {b: DATES[b] for b in sorted(used, key=n)},
    "archs": archs, "msgs": [{k: m[k] for k in ("id", "text", "kind", "first", "gone", "added_pr", "gone_pr")} for m in msgs],
    "env": {"GGML_CUDA_P2P": first("env_p2p"), "GGML_CUDA_ALLREDUCE": first("env_allreduce"), "GGML_META_DEBUG": first("env_meta_debug")},
}
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "data.json").write_text(json.dumps(data, indent=1) + "\n")
tool_data = {"first": FIRST, "newest": NEWEST, "guard_dead": [G_DEAD_FIRST, G_DEAD_LAST], "archs": archs,
             "msgs": [{k: m[k] for k in ("id", "text", "keys", "kind", "fix", "first", "gone")} for m in msgs]}

# ---- html pieces -----------------------------------------------------------------------------------
def st(s):
    return '<span class="s %s">%s</span>' % ("y" if s == "accepted" else "n", s)


def hist_cell(a):
    parts = []
    for i, (b, s, p) in enumerate(a["hist"]):
        if i == 0 and b == FIRST:
            parts.append("%s since %s" % (s, b))
        elif i == 0:
            parts.append("added in %s as %s%s" % (bd(b), s, " (" + pr(p) + ")" if p else ""))
        else:
            parts.append("%s from %s%s" % (s, bd(b), " (" + pr(p) + ")" if p else ""))
    return "; ".join(parts)


arch_rows = "\n".join(
    '<tr id="a-%s" data-k="%s %s"><td><code>%s</code></td><td>%s</td><td>%s</td></tr>' % (e(a["name"]), e(a["name"].lower()), a["now"], e(a["name"]), st(a["now"]), hist_cell(a))
    for a in sorted(archs, key=lambda a: (a["now"] != "refused", a["name"])))

flip_rows = "\n".join(
    "<tr><td><code>%s</code></td><td>%s</td><td>%s</td></tr>" % (e(a["name"]), st(a["now"]), hist_cell(a))
    for a in sorted(flipped, key=lambda a: n(a["hist"][-1][0])))


def when(m):
    if m["gone"]:
        return "%s up to, not including, %s" % (m["first"], bd(m["gone"]))
    return "all builds" if m["first"] == FIRST else "from %s" % bd(m["first"])


msg_rows = "\n".join(
    '<tr><td class="m"><code>%s</code></td><td>%s</td><td>%s</td><td>%s</td></tr>' % (e(m["text"]), m["kind"], when(m), m["fix"])
    for m in msgs)

refused_names = ", ".join("<code>%s</code>" % e(a["name"]) for a in refused)
missing_in_doc = sorted(a["name"] for a in refused if a["name"] not in {DOC_NAMES[d] for d in doc_listed})
assert len(missing_in_doc) == N_DOC_MISSING

TITLE = "LLAMA_SPLIT_MODE_TENSOR not implemented: llama.cpp lookup"
DESC = ("Which llama.cpp builds accept --split-mode tensor for each of %d architectures, the %d refused in %s, and what every -sm tensor startup error means." % (N_ARCH, N_REF, NEWEST))
H1 = "\"LLAMA_SPLIT_MODE_TENSOR not implemented for architecture\": which llama.cpp builds accept -sm tensor for your model"
assert len(TITLE) <= 60, len(TITLE)
assert 150 <= len(DESC) <= 160, len(DESC)

FAQ = [
    ("How do I fix \"LLAMA_SPLIT_MODE_TENSOR not implemented for architecture\"?",
     "Load the model with -sm layer (the default) instead of -sm tensor. The architecture is on a deny list compiled into llama.cpp and no flag overrides it. Some architectures were enabled later: lfm2 and lfm2moe from b10549, deepseek4 from b10604, qwen4exp from b11313, lfm3 from b12027 and glm5-next from b12077."),
    ("Which architectures does llama.cpp refuse for --split-mode tensor?",
     "As of %s (%s), %d of the %d architecture names: %s." % (NEWEST, DATES[NEWEST], N_REF, N_ARCH, ", ".join(a["name"] for a in refused))),
    ("Which llama.cpp build added --split-mode tensor?",
     "b8738 (2026-04-09, PR #19378). Older builds only know none, layer and row and answer -sm tensor with \"invalid value\"."),
    ("Can I use a quantized KV cache with -sm tensor?",
     "From b9455 (2026-06-01, PR #23792), yes. Builds from b8738 up to, not including, b9455 stop with \"simultaneous use of SPLIT_MODE_TENSOR and KV cache quantization not implemented\"; use -ctk f16 -ctv f16 there. docs/multi-gpu.md in %s still describes the old limit." % NEWEST),
    ("Is \"llama_params_fit is not implemented for SPLIT_MODE_TENSOR, abort\" a fatal error?",
     "No. It is logged as a warning by --fit, which is on by default and cannot size this mode; loading continues with the values you passed. Set --ctx-size yourself, or pass -fit off to remove the line."),
    ("Why did -sm tensor stop working for my model after a llama.cpp update?",
     "Six architectures moved onto the deny list after having been accepted: mellum and flint in b11858, laguna in b11912 (MoE amax rescaling cannot be split across devices), and bloom, jais and refact in b12818. Use -sm layer for those."),
]

faq_html = "\n".join("<dt>%s</dt><dd>%s</dd>" % (e(q), e(a)) for q, a in FAQ)
ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle", "@id": URL + "#article", "headline": H1, "description": DESC, "url": URL, "datePublished": PUB, "dateModified": MOD,
     "inLanguage": "en", "author": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/en/"},
     "publisher": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/en/"},
     "about": ["llama.cpp", "multi-GPU", "tensor parallelism", "GGUF", "--split-mode tensor"], "isBasedOn": URL + "data.json"},
    {"@type": "WebApplication", "@id": URL + "#tool", "name": "llama.cpp -sm tensor architecture lookup", "url": URL + "#lookup",
     "applicationCategory": "DeveloperApplication", "operatingSystem": "Any (runs in the browser)", "isAccessibleForFree": True,
     "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
     "description": "Type a GGUF architecture name or paste a startup error and a llama.cpp build number: whether that build accepts --split-mode tensor, since when, and what the message means."},
    {"@type": "FAQPage", "@id": URL + "#faq", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 2, "name": "llama.cpp -sm tensor lookup", "item": URL}]},
]}

css = (HERE / "style.css").read_text()
js = (HERE / "tool.js").read_text().replace("/*DATA*/null", json.dumps(tool_data, separators=(",", ":")).replace("</", "<\\/"))
assert "/*DATA*/" not in js

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(TITLE)}</title>
<meta name="description" content="{e(DESC)}">
<link rel="canonical" href="{URL}">
<meta property="og:type" content="article">
<meta property="og:title" content="{e(TITLE)}">
<meta property="og:description" content="{e(DESC)}">
<meta property="og:url" content="{URL}">
<script type="application/ld+json">{json.dumps(ld).replace("</", "<\\/")}</script>
<style>
{css}</style>
</head>
<body>
<main>
<p class="meta"><a href="/en/">Answers for LLM inference engineers</a></p>
<h1>{e(H1)}</h1>
<p class="lede"><strong>The error means the model's architecture is on a deny list compiled into llama.cpp for <code>--split-mode tensor</code>. No flag overrides it: load with <code>-sm layer</code> (the default), or use a build in which the architecture has been enabled.</strong> As of {bd(NEWEST)} the list refuses {N_REF} of {N_ARCH} architectures. Several were enabled after first being refused: <code>lfm2</code> and <code>lfm2moe</code> from b10549, <code>deepseek4</code> from b10604, <code>qwen4exp</code> from b11313, <code>lfm3</code> from b12027, <code>glm5-next</code> from b12077. Six went the other way and stopped working after an update: <code>mellum</code> and <code>flint</code> (b11858), <code>laguna</code> (b11912), <code>bloom</code>, <code>jais</code> and <code>refact</code> (b12818). The official <code>docs/multi-gpu.md</code> names {N_DOC} refused architectures; {N_DOC_MISSING} of the {N_REF} in the source are not in it.</p>
<p class="meta">Published {PUB} &middot; llama.cpp {FIRST} ({DATES[FIRST]}) to {NEWEST} ({DATES[NEWEST]}) &middot; read from the source and its git history ({H["n_commits"]:,} first-parent commits), not from test runs &middot; dates are commit dates &middot; Updated {MOD}</p>
<p class="note"><strong>Updated on {MOD}:</strong> extended from b12860 to {NEWEST}. <code>apertus</code> is refused from b12898 ({DATES["b12898"]}, {pr(32880)}), and two architectures were added as accepted (<code>clef-omni</code> in b12920, <code>ergo</code> in b12938): {N_REF} of {N_ARCH} names are refused now.</p>

<h2 id="lookup">Does my llama.cpp build accept -sm tensor for this model?</h2>
<p>Type the architecture (the value of <code>general.architecture</code> in the GGUF, which is also the name inside the error) or paste the error line. Add your build number for a yes or no.</p>
<div class="card">
<label for="q">Architecture name or error line</label>
<textarea id="q" placeholder="LLAMA_SPLIT_MODE_TENSOR not implemented for architecture 'deepseek2'" spellcheck="false"></textarea>
<div class="grid">
<div><label for="b">Your llama.cpp build (optional)</label><input id="b" placeholder="b10500" autocomplete="off"></div>
</div>
<div class="row"><button id="go" type="button">Look up</button><span id="status" role="status"></span></div>
<div id="res" aria-live="polite"></div>
</div>
<p class="note">Runs in your browser on the tables below; nothing is sent anywhere. Build number: <code>llama-server --version</code>. Architecture of a file: <code>gguf-dump --no-tensors model.gguf | grep general.architecture</code> (<code>pip install gguf</code>). &quot;Accepted&quot; means the architecture check passes. The mode is marked experimental upstream, and a model can still fail later in the load.</p>

<h2 id="refused">Which architectures does --split-mode tensor refuse?</h2>
<p>In {NEWEST}, {N_REF} names: {refused_names}. Everything else among the {N_ARCH} names in <code>LLM_ARCH_NAMES</code> passes the check, including <code>llama</code>, <code>qwen35</code>, <code>qwen35moe</code>, <code>qwen3next</code>, <code>gemma4</code>, <code>glm4moe</code> and <code>gpt-oss</code>, which were never refused.</p>
<p>The list lives in <code>llm_arch_supports_sm_tensor()</code> in <code>src/llama-arch.cpp</code>. It started with {len(initial_refused)} names in {FIRST}; {len(added_later)} architectures were added to llama.cpp since then, and {len(arrived_refused)} of them arrived already refused. The table shows every name and every change.</p>
<p><label for="fa">Filter (name, <code>refused</code> or <code>accepted</code>)</label><input id="fa" placeholder="kimi" autocomplete="off"> <span id="fc" class="note"></span></p>
<div class="tw"><table id="at">
<thead><tr><th>general.architecture</th><th>{NEWEST}</th><th>History since {FIRST}</th></tr></thead>
<tbody>
{arch_rows}
</tbody>
</table></div>

<h2 id="changed">Which architectures changed sides?</h2>
<p>Fourteen. Seven are accepted today after a period of refusal, seven are refused today after having been accepted. <code>qwen4exp</code> was accepted, refused and accepted again.</p>
<div class="tw"><table>
<thead><tr><th>general.architecture</th><th>{NEWEST}</th><th>History</th></tr></thead>
<tbody>
{flip_rows}
</tbody>
</table></div>
<p class="note">Source comments give two of the reasons: <code>bloom</code>, <code>jais</code> and <code>refact</code> are marked &quot;ALiBi&quot;, and <code>mellum</code>, <code>flint</code> and <code>laguna</code> use MoE amax rescaling, about which the source says &quot;the amax op cannot be split across devices&quot; ({pr(31081)}).</p>

<h2 id="silent">Why does my build load a refused architecture without printing the error?</h2>
<p><strong>Builds {G_DEAD_FIRST} ({DATES[G_DEAD_FIRST]}) to {G_DEAD_LAST} have the check but it can never fire.</strong> The refactor in {pr(PR_DEAD)} moved the check into <code>llama_model_create()</code>, which runs before the model's device list is filled, while the condition still asked whether the first device is the meta device. With an empty list it is always false. {pr(PR_FIX)} (&quot;Fix conditional to display ... message&quot;) changed the condition to the load parameter in {G_FIXED} ({DATES[G_FIXED]}).</p>
<p>So on those builds a refused architecture goes on into the tensor-split code and fails there, if at all, with one of the asserts below instead of the clear message. This is from reading the three versions of the code; we did not run a refused model on those builds.</p>

<h2 id="messages">What do the other -sm tensor startup messages mean?</h2>
<p>Three kinds: errors stop the load cleanly, aborts kill the process from inside the meta backend, warnings do not stop anything. The build range says which builds contain the text.</p>
<div class="tw"><table id="mt">
<thead><tr><th>Message</th><th>Kind</th><th>Builds</th><th>Cause and fix</th></tr></thead>
<tbody>
{msg_rows}
</tbody>
</table></div>
<p class="note">Before {FIRST}, <code>-sm tensor</code> is rejected by the argument parser with <code>invalid value</code>; the accepted values were none, layer and row.</p>

<h2 id="issues">Which reported crashes are fixed in which build?</h2>
<p>Four reports from the issue tracker, with what the git history says about the fix named in each thread. &quot;In&quot; is the first release tag that contains the commit.</p>
<div class="tw"><table id="it">
<thead><tr><th>Issue</th><th>Reported on</th><th>Symptom</th><th>What the history shows</th></tr></thead>
<tbody>
<tr><td><a href="{GH}/issues/22817">#22817</a></td><td>b9049, Vulkan, three GPUs, Qwen3.6-27B (others in the thread: ROCm, CUDA)</td><td><code>GGML_ASSERT(split_state.ne[j] * ...) failed</code> in <code>ggml-backend-meta.cpp</code></td><td>The fix named in the thread, {pr(23843)} (&quot;fix granularity for Qwen 3.5/3.6 + 3 GPUs&quot;), is in {bd(ISSUE_FIX[23843])}. The assert itself is gone from the source from b9455 ({pr(23792)}).</td></tr>
<tr><td><a href="{GH}/issues/22307">#22307</a></td><td>commit 8bc492e (first tag b8914), ROCm, 2x R9700, Qwen3.6-35B-A3B Q8_K_XL</td><td><code>GGML_ASSERT(size == ggml_nbytes(tensor)) failed</code> in <code>ggml_backend_meta_buffer_get_tensor</code></td><td>That assert line is in <code>ggml-backend-meta.cpp</code> from {FIRST} and gone from b8940 ({pr(22362)}). The thread does not confirm a fix; the reporter ran stably with <code>-sm layer</code>.</td></tr>
<tr><td><a href="{GH}/issues/22197">#22197</a></td><td>build 8863, Vulkan, 2x RX 480, large <code>--ctx-size</code></td><td>Segfault; later builds print <code>multi buffers are not supported by the meta backend</code></td><td>The abort with that text was added in {bd(ISSUE_FIX[25276])} ({pr(25276)}). {pr(29266)} (&quot;resolve multi buffer views&quot;) is in {bd(ISSUE_FIX[29266])}; a commenter says it fixes many cases, not all. The abort is still in {NEWEST}. Reporter's workaround: a smaller <code>-c</code>.</td></tr>
<tr><td><a href="{GH}/issues/24309">#24309</a></td><td>build 9553, CUDA, 4x RTX 3090, GLM-4.5 Air (<code>glm4moe</code> with a NextN draft head)</td><td><code>GGML_ASSERT(tensor_axis_0 != nullptr) failed</code> in <code>llama-model.cpp</code></td><td>The assert is still in {NEWEST} and <code>glm4moe</code> is not on the deny list. No fix is named in the thread. Reporter's workaround: prune the NextN layer with <code>llama-quantize --prune-layers</code> and set <code>glm4moe.block_count</code> and <code>glm4moe.nextn_predict_layers</code> with <code>--override-kv</code>.</td></tr>
</tbody>
</table></div>
<p class="note">Whether a given build fixes a given setup is unverified here: we read the commits, we did not reproduce the crashes (no multi-GPU machine was used for this page).</p>

<h2 id="allreduce">Which all-reduce does my backend use, and which environment variables exist?</h2>
<p>The meta backend asks each backend for its own all-reduce and falls back to a generic one. CUDA has had one since {FIRST} (NCCL), SYCL since {bd(first("sycl_comm"))} ({pr(24152)}) and Vulkan since {bd(first("vk_comm"))} ({pr(25051)}).</p>
<div class="tw"><table>
<thead><tr><th>Variable or option</th><th>Builds</th><th>What it does</th></tr></thead>
<tbody>
<tr><td><code>GGML_CUDA_ALLREDUCE</code></td><td>from {bd(first("env_allreduce"))} ({pr(22299)})</td><td><code>nccl</code>, <code>internal</code> or <code>none</code>. Unset: NCCL on Linux, the internal one elsewhere. The internal all-reduce handles exactly two GPUs; with another count, or with <code>none</code>, the meta backend's own butterfly all-reduce is used. A failed NCCL start falls back to internal with a warning.</td></tr>
<tr><td><code>GGML_CUDA_P2P</code></td><td>from {bd(first("env_p2p"))} ({pr(21910)})</td><td>Set to any value to enable CUDA peer-to-peer copies. Opt-in; upstream warns it can crash or corrupt output on some boards (for example with IOMMU on).</td></tr>
<tr><td><code>GGML_META_DEBUG</code></td><td>all builds</td><td>Integer debug level of the meta backend.</td></tr>
<tr><td><code>-DGGML_CUDA_NCCL</code></td><td>all builds</td><td>CMake option, ON by default. NCCL must be installed for it to be found.</td></tr>
<tr><td><code>-DGGML_HIP_RCCL</code></td><td>all builds</td><td>CMake option for ROCm, OFF by default.</td></tr>
</tbody>
</table></div>

<h2 id="docs">Where does this differ from docs/multi-gpu.md?</h2>
<p>The upstream guide is the right place for how the modes work. Three of its statements lag the code as of {NEWEST}:</p>
<ul>
<li>Its list of refused architectures has {N_DOC} names. {N_DOC_MISSING} refused ones are missing ({", ".join("<code>%s</code>" % e(x) for x in missing_in_doc)}), and LFM2-MoE is listed although <code>lfm2moe</code> has been accepted since b10549.</li>
<li>It says a quantized KV cache is an error with <code>-sm tensor</code>. The check was removed in b9455 ({pr(23792)}, &quot;TP: quantized KV cache support&quot;).</li>
<li>It quotes the warning &quot;NCCL is unavailable, multi GPU performance will be suboptimal&quot;. Since b9095 the text is &quot;NCCL not compiled in; falling back to internal AllReduce&quot;, and <code>GGML_CUDA_ALLREDUCE</code> is not mentioned.</li>
</ul>

<h2 id="method">How was this read?</h2>
<p>From a clone of llama.cpp, the first-parent history from the commit that added <code>LLAMA_SPLIT_MODE_TENSOR</code> ({FIRST}, {pr(19378)}) to {NEWEST}: {H["n_commits"]:,} commits, {H["n_tags"]:,} release tags. For each of the {H["n_arch_file_versions"]} versions of <code>src/llama-arch.cpp</code> a script parses the architecture names and the deny list (the parser stops if the function is not exactly a list of cases returning false). For each message it finds the commits that add or remove the literal text and maps them to the first tag containing them. The unreachable check was established by reading the condition and the order of the calls in each version. Nothing on this page was compiled or run, and no multi-GPU machine was involved; speed and stability of <code>-sm tensor</code> on a given setup are unverified. Data: <a href="data.json">data.json</a>.</p>

<h2 id="faq">FAQ</h2>
<dl>
{faq_html}
</dl>

<h2 id="related">Related</h2>
<ul>
<li><a href="/en/gguf-arch-min-build-lookup/">&quot;unknown model architecture&quot;: which llama.cpp build and Ollama version a GGUF needs</a></li>
<li><a href="/en/llama-cpp-removed-args-lookup/">llama-server and llama-cli arguments removed by build</a></li>
<li><a href="/en/vllm-consumer-multi-gpu-p2p-check/">vLLM tensor parallel on two GeForce cards: the P2P check</a></li>
</ul>

<h2 id="sources">Sources</h2>
<ul>
<li>llama.cpp source: <a href="{GH}/blob/master/src/llama-arch.cpp">src/llama-arch.cpp</a> (<code>llm_arch_supports_sm_tensor</code>), <a href="{GH}/blob/master/src/llama-model.cpp">src/llama-model.cpp</a>, <a href="{GH}/blob/master/src/llama.cpp">src/llama.cpp</a>, <a href="{GH}/blob/master/src/llama-context.cpp">src/llama-context.cpp</a>, <a href="{GH}/blob/master/common/fit.cpp">common/fit.cpp</a>, <a href="{GH}/blob/master/ggml/src/ggml-backend-meta.cpp">ggml/src/ggml-backend-meta.cpp</a>, <a href="{GH}/blob/master/ggml/src/ggml-cuda/ggml-cuda.cu">ggml/src/ggml-cuda/ggml-cuda.cu</a>, <a href="{GH}/blob/master/docs/multi-gpu.md">docs/multi-gpu.md</a>, <a href="{GH}/releases">releases</a></li>
<li>Pull requests: {", ".join(pr(x) for x in (19378, 21910, 22004, 22299, 22362, 23792, 23843, 24152, 24926, 25051, 25276, 29266, 31081, 33080))}</li>
<li>Issues: <a href="{GH}/issues/22817">#22817</a>, <a href="{GH}/issues/22307">#22307</a>, <a href="{GH}/issues/22197">#22197</a>, <a href="{GH}/issues/24309">#24309</a></li>
</ul>
</main>
<script>
{js}</script>
</body>
</html>
"""
assert not re.search(r"[぀-ヿ㐀-鿿＀-￯]", page)
assert page.count("<h1") == 1
(OUT / "index.html").write_text(page)
print("wrote", OUT / "index.html", len(page.encode()), "bytes;", N_ARCH, "architectures,", N_REF, "refused,", len(msgs), "messages")
