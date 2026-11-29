"""Build en/python-version-ml-wheel-lookup/index.html from data.json and measured.json.

usage: python3 -I build_page.py data.json measured.json <out_dir> <as_of YYYY-MM-DD> <published YYYY-MM-DD>
"""
import html, json, re, sys, shutil
from pathlib import Path

data_p, meas_p, out_dir, AS_OF, PUB = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5]
D = json.loads(data_p.read_text())
M = json.loads(meas_p.read_text())
PYS = D["pys"]
URL = "https://erimaki-kobo.github.io/en/python-version-ml-wheel-lookup/"
e = html.escape
KIND = M["sdist_kind"]
KIND_TXT = {"pure": "pure Python", "rust": "Rust", "c": "C", "c++": "C++", "cuda": "CUDA"}

# ---------------------------------------------------------------- facts used in the text (asserted, so a rebuild with new data stops if they change)
def latest(p):
    return D["pkgs"][p][-1]


def code(p, v, py):
    for r in D["pkgs"][p]:
        if r[0] == v:
            return r[3][PYS.index(py)]
    raise KeyError((p, v))


def mdef(t, py):
    return M["t"][t]["py"][py]["def"]


def mwo(t, py, g):
    return M["t"][t]["py"][py]["wo" + g]


assert latest("torch")[0] == "2.15.0" and all(isinstance(c, int) for c in latest("torch")[3][1:])
assert latest("vllm")[0] == "0.34.0" and latest("vllm")[2] == "<3.15,>=3.11"
assert mdef("vllm", "3.15")["fail"]["pkg"] == "numba"
assert mdef("vllm", "3.14")["v"] == "0.34.0"
assert mwo("vllm", "3.14", "28")["v"] == "0.21.0" and mwo("vllm", "3.14", "35")["v"] == "0.34.0"
assert latest("tensorflow")[0] == "2.21.0" and mdef("tensorflow", "3.14")["v"] == "2.22.0rc1"
assert mdef("tensorflow", "3.15")["fail"]["kind"] == "nodist"
assert mdef("ray", "3.15")["fail"]["kind"] == "nodist" and mdef("onnxruntime-gpu", "3.15")["fail"]["kind"] == "nodist"
assert mdef("outlines", "3.14")["v"] == "0.1.14" and mwo("outlines", "3.14", "35")["v"] == "0.0.41" and mwo("outlines", "3.14", "35")["uv"] == "1.3.3"
assert mwo("transformers", "3.15t", "35")["v"] == "2.3.0" and mdef("transformers", "3.15t")["src"] == ["hf-xet", "safetensors", "tokenizers"]
assert mwo("gradio", "3.15", "35")["v"] == "2.8.2" and mdef("gradio", "3.15")["v"] == "6.32.0"
assert code("orjson", "3.13.0", "3.15") == 39
assert mdef("sglang", "3.13")["v"] == "0.5.23" and mdef("sglang", "3.14")["v"] == "0.5.10.post1"
N_PKG = len(D["pkgs"])
N_REL = sum(len(v) for v in D["pkgs"].values())
N_T = len(M["t"])
N_RUNS = N_T * len(PYS) * (1 + 2 * 2)  # default + (free, pin) x 2 glibc

# ---------------------------------------------------------------- table 1: what `pip install X` does (measured, default pip, glibc 2.39)
def t1_cell(t, py):
    c = M["t"][t]["py"][py]
    d = c["def"]
    lat = M["t"][t]["latest"]
    if "fail" in d:
        f = d["fail"]
        if f["kind"] == "nodist":
            return "bad", "no wheel: <code>%s</code>" % e(f["pkg"])
        if f["kind"] == "build":
            k = KIND.get(f["pkg"], "")
            return "bad", "fails building <code>%s</code>%s" % (e(f["pkg"]), (" (%s)" % KIND_TXT[k]) if k else "")
        if f["kind"] == "timeout":
            return "bad", "builds <code>%s</code> from source" % e(f["pkg"])
        if f["kind"] == "stub":
            return "bad", "fails (placeholder sdist)"
        return "bad", "fails"
    v = d["v"]
    src = [s for s in d["src"]]
    compiled = [s for s in src if KIND.get(s, "c") != "pure"]
    txt = "<b>%s</b>" % e(v) if v == lat else "%s <span class='mut'>(old)</span>" % e(v)
    cls = "ok" if v == lat else "warn"
    if compiled:
        cls = "warn"
        txt += "<br><span class='mut'>builds %s</span>" % ", ".join("<code>%s</code>" % e(s) for s in compiled)
    return cls, txt


T1_ROWS = []
for t in M["t"]:
    cells = "".join("<td class='%s'>%s</td>" % t1_cell(t, py) for py in PYS)
    T1_ROWS.append("<tr><th scope='row'><code>%s</code> <span class='mut'>%s</span></th>%s</tr>" % (e(t), e(M["t"][t]["latest"]), cells))

# ---------------------------------------------------------------- table 2: wheels of the newest release
def t2_cell(c):
    if isinstance(c, int):
        return ("ok", "any") if c == 0 else ("ok", "2.%d" % c)
    if c.startswith("a"):
        return "ok", "abi3 2.%s" % c[1:]
    return {"p": ("bad", "Requires-Python"), "s": ("warn", "sdist"), "x": ("bad", "none")}[c]


T2_ROWS = []
for p, rels in sorted(D["pkgs"].items()):
    v, d, rp, codes = rels[-1]
    cells = "".join("<td class='%s n'>%s</td>" % t2_cell(c) for c in codes)
    T2_ROWS.append("<tr><th scope='row'><code>%s</code></th><td class='n'>%s</td><td class='n'>%s</td>%s</tr>" % (e(p), e(v), e(d), cells))

FAQ = [
    ("Does vLLM support Python 3.15?",
     "No. vLLM 0.34.0 (2026-11-16) declares <code>Requires-Python &lt;3.15,&gt;=3.11</code>, so pip skips it on 3.15. "
     "A plain <code>pip install vllm</code> on 3.15 then falls back to vLLM 0.8.3 (2025-04-06), the newest release with no upper bound, and fails building "
     "its pinned <code>numba==0.61</code> with &quot;Cannot install on Python version 3.15.2; only versions &gt;=3.10,&lt;3.14 are supported&quot;. Use Python 3.12, 3.13 or 3.14."),
    ("Which Python versions does PyTorch 2.15 support?",
     "Linux x86_64 wheels for CPython 3.11, 3.12, 3.13, 3.14 and 3.15, plus the free-threaded 3.14t and 3.15t builds (all <code>manylinux_2_28</code>). "
     "There is no 3.10 wheel: <code>Requires-Python</code> is <code>&gt;=3.11</code>, so pip on 3.10 installs torch 2.14.1."),
    ("Can I install TensorFlow on Python 3.14 or 3.15?",
     "Not a stable release. TensorFlow 2.21.0 has wheels up to 3.13. On 3.14, <code>pip install tensorflow</code> installs the pre-release 2.22.0rc1 "
     "(2026-11-16) because pip accepts a pre-release when no final release fits. On 3.15 there is no wheel at all: &quot;Could not find a version that satisfies "
     "the requirement tensorflow (from versions: none)&quot;."),
    ("Why does pip install an ancient version instead of failing?",
     "pip walks back through older releases until one fits. A release with no <code>Requires-Python</code> upper bound, or a pure-Python wheel, "
     "looks installable on any new Python. With <code>--only-binary=:all:</code> (or <code>uv pip install --no-build</code>) we measured "
     "transformers 2.3.0 (2019) on 3.15t, gradio 2.8.2 (2022) on 3.15 below glibc 2.39, and outlines 0.0.41 on 3.14. Pin the version you want: "
     "<code>pip install &quot;transformers==5.24.1&quot;</code> then fails with the real reason."),
    ("Which ML packages have no Python 3.15 wheel yet?",
     "Of the 65 packages in the table, the newest release has no cp315 (or abi3) Linux wheel for: ray 2.60.1, onnxruntime and onnxruntime-gpu 1.32.0, "
     "tensorflow 2.21.0, cupy-cuda12x 14.2.0, torchcodec 0.17.0, sglang 0.5.23 (no wheel and no sdist), and xgrammar 0.2.9, outlines-core 0.2.14 and h5py 3.16.0 "
     "(sdist only, so pip compiles them). vLLM excludes 3.15 in <code>Requires-Python</code>."),
    ("Is the free-threaded build (3.14t, 3.15t) supported?",
     "PyTorch 2.15, NumPy 2.5, SciPy 1.18, pandas 3.1, scikit-learn 1.9 and tiktoken have 3.14t and 3.15t wheels. vLLM, ray and TensorFlow do not. "
     "abi3 wheels never install on a free-threaded interpreter, so tokenizers, safetensors and hf-xet are built from Rust source on 3.15t "
     "(on 3.14t safetensors still is)."),
]

def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s))


LD = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle", "@id": URL + "#article",
     "headline": "Which Python version can pip install vLLM, PyTorch, TensorFlow and 62 other ML packages on (3.10 to 3.15, free-threaded)",
     "description": "Measured pip install results on Python 3.10 to 3.15 and 3.14t/3.15t for vLLM, SGLang, PyTorch, TensorFlow, ray and others, plus wheel availability for 65 ML packages and a lookup.",
     "url": URL, "datePublished": PUB, "dateModified": AS_OF, "inLanguage": "en",
     "author": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/en/"},
     "publisher": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/en/"},
     "about": ["Python 3.15", "Python 3.14", "pip", "PyPI wheels", "vLLM", "PyTorch", "TensorFlow"]},
    {"@type": "WebApplication", "@id": URL + "#tool", "name": "Python version wheel lookup for ML packages", "url": URL + "#lookup",
     "applicationCategory": "DeveloperApplication", "operatingSystem": "Any (runs in the browser)", "isAccessibleForFree": True,
     "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
     "description": "Pick a package, a Python version and your glibc: the newest release with a wheel, the first release that had one, and what pip did when we ran it."},
    {"@type": "Dataset", "@id": URL + "#data", "name": "Linux x86_64 wheel availability by Python version for 65 ML packages",
     "description": "For every release since 2021-10 of 65 packages: whether a wheel installs on CPython 3.10 to 3.15 and 3.14t/3.15t, and the glibc it needs. Read from PyPI.",
     "url": URL, "dateModified": AS_OF, "license": "https://creativecommons.org/licenses/by/4.0/",
     "creator": {"@type": "Organization", "name": "Erimaki Kobo"},
     "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": URL + "data.json"},
                      {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": URL + "measured.json"}]},
    {"@type": "FAQPage", "@id": URL + "#faq", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": strip_tags(a)}} for q, a in FAQ]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 2, "name": "Python version wheel lookup", "item": URL}]},
]}
LD_JSON = json.dumps(LD, ensure_ascii=False)
assert "</" not in LD_JSON

OPTS = "".join("<option>%s</option>" % e(p) for p in sorted(D["pkgs"]))
PY_OPTS = "".join("<option%s>%s</option>" % (" selected" if p == "3.15" else "", p) for p in PYS)

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Python 3.15 and 3.14 support: vLLM, PyTorch, TensorFlow, ray</title>
<meta name="description" content="Can you pip install vLLM, PyTorch, TensorFlow or ray on Python 3.15 or 3.14? Measured results for 3.10 to 3.15t, a lookup for 65 packages, and the errors.">
<link rel="canonical" href="@@URL@@">
<script type="application/ld+json">@@LD@@</script>
<style>
:root{--bg:#fbfaf7;--fg:#1d1c1a;--mut:#62605a;--line:#dcd9d1;--card:#fff;--acc:#0b6b5d;--warn:#a4500a;--bad:#a12a2a;--ok:#1d6b34;--code:#f1efe9}
@media (prefers-color-scheme:dark){:root{--bg:#161614;--fg:#eceae4;--mut:#a3a097;--line:#35332e;--card:#1e1e1b;--acc:#58c2b0;--warn:#e0a060;--bad:#ef8a8a;--ok:#7fd096;--code:#262521}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:880px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:1.65rem;line-height:1.25;margin:.2em 0 .4em;overflow-wrap:anywhere}
h2{font-size:1.25rem;margin:2em 0 .5em;padding-top:.6em;border-top:1px solid var(--line)}
h3{font-size:1.05rem;margin:1.4em 0 .3em;overflow-wrap:anywhere}
a{color:var(--acc)}
p,li,dd{max-width:74ch;overflow-wrap:break-word}
.lede{font-size:1.05rem}
.meta,.mut{color:var(--mut)}.meta{font-size:.85rem}
code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em;background:var(--code);border-radius:4px}
code{padding:.1em .35em;overflow-wrap:anywhere}
pre{padding:12px;overflow-x:auto;line-height:1.45;white-space:pre}
pre code{padding:0;background:none}
table{border-collapse:collapse;width:100%;font-size:.82rem;margin:10px 0}
th,td{border-bottom:1px solid var(--line);padding:6px 6px;text-align:left;vertical-align:top}
thead th{color:var(--mut);font-weight:600;font-size:.78rem;white-space:nowrap}
tbody th{font-weight:400;white-space:nowrap}
.tw{overflow-x:auto}
.tw table{min-width:820px}
.note{font-size:.88rem;color:var(--mut)}
td.ok{box-shadow:inset 3px 0 var(--ok)}td.bad{box-shadow:inset 3px 0 var(--bad)}td.warn{box-shadow:inset 3px 0 var(--warn)}
td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.tool{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px;margin:14px 0}
.tool label{display:block;font-weight:600;font-size:.9rem;margin:.6em 0 .2em}
.tool select,.tool input{width:100%;max-width:100%;padding:7px;border:1px solid var(--line);border-radius:5px;background:var(--bg);color:var(--fg);font-size:.95rem}
.row3{display:grid;grid-template-columns:2fr 1fr 1fr;gap:10px}
@media (max-width:560px){.row3{grid-template-columns:1fr}}
#out{margin-top:12px}
#out table{font-size:.88rem}
#out td:first-child{white-space:nowrap;font-weight:600;width:11em}
dt{font-weight:600;margin-top:1em}dd{margin-left:0}
</style>
</head>
<body>
<main>
<p class="meta"><a href="/en/">Answers for LLM inference engineers</a></p>
<h1>Which Python version can you pip install vLLM, PyTorch, TensorFlow and other ML packages on? (3.10 to 3.15, free-threaded)</h1>
<p class="lede"><strong>On Linux x86_64 as of @@ASOF@@: PyTorch 2.15.0 has wheels for Python 3.11 to 3.15 and the free-threaded 3.14t and 3.15t. vLLM 0.34.0 installs on 3.11 to 3.14 only. On 3.15, <code>pip install vllm</code> falls back to vLLM 0.8.3 and fails building numba. TensorFlow, ray and onnxruntime have no 3.15 wheel, and on 3.14 pip gives you the TensorFlow pre-release 2.22.0rc1.</strong> If you need vLLM, SGLang, ray or TensorFlow, use Python 3.12 or 3.13.</p>
<p class="meta">Published @@PUB@@ &middot; Data as of @@ASOF@@ (PyPI) &middot; @@NPKG@@ packages, @@NREL@@ releases &middot; @@NRUNS@@ pip runs with CPython 3.10.20, 3.11.18, 3.12.16, 3.13.18, 3.14.10, 3.15.2 and the 3.14t/3.15t builds, pip 26.3 &middot; Linux x86_64</p>

<h2 id="lookup">Which release of a package can I install on my Python?</h2>
<p>Pick a package, your Python and your glibc (<code>ldd --version</code>: Ubuntu 22.04 is 2.35, 24.04 is 2.39, Debian 12 is 2.36, RHEL 9 is 2.34, RHEL 8 is 2.28). The answer is read from the wheels on PyPI; for the @@NT@@ packages we installed, it also shows what pip did.</p>
<div class="tool">
<div class="row3">
<div><label for="pkg">Package</label><select id="pkg">@@OPTS@@</select></div>
<div><label for="py">Python</label><select id="py">@@PYOPTS@@</select></div>
<div><label for="glibc">glibc</label><select id="glibc"><option value="17">2.17</option><option value="28">2.28</option><option value="31">2.31</option><option value="34">2.34</option><option value="35" selected>2.35</option><option value="36">2.36</option><option value="39">2.39</option></select></div>
</div>
<div id="out" aria-live="polite"><p class="note">Loading the data&hellip;</p></div>
</div>
<p class="note">Runs in your browser on <a href="data.json">data.json</a> and <a href="measured.json">measured.json</a>; nothing is sent anywhere. &ldquo;abi3&rdquo; means a wheel built once for an older Python that pip also accepts on newer ones (not on free-threaded builds).</p>

<h2 id="measured">What <code>pip install &lt;package&gt;</code> does on each Python</h2>
<p><strong>Each cell is what a plain <code>pip install</code> resolved to when we ran it (dry run, glibc 2.39).</strong> Green: the newest release. Orange: an older release, or pip has to compile a dependency from source (the language is named in the errors section). Red: the install fails.</p>
<div class="tw"><table>
<thead><tr><th>package (newest)</th>@@PYHEAD@@</tr></thead>
<tbody>
@@T1@@
</tbody></table></div>
<p class="note">Pure-Python source packages (sqlitedict, rouge-score, word2number for lm-eval) build anywhere in seconds and are not marked. &ldquo;builds <code>vllm</code> from source&rdquo;: on 3.14t pip downloads the vLLM sdist and starts a CUDA build (we stopped it after 5 minutes).</p>

<h2 id="glibc">What changes on an older glibc, or with wheels only?</h2>
<p><strong>With <code>--only-binary=:all:</code> (or <code>uv pip install --no-build</code>), pip does not compile. It silently installs an older release instead, sometimes years old.</strong> We ran every package and Python again this way for glibc 2.28 and 2.35. The differences that matter:</p>
<ul>
<li><strong>vLLM on glibc older than 2.31 (RHEL 8, Rocky 8, Amazon Linux 2): you get vLLM 0.21.0.</strong> From 0.22.0 vLLM requires <code>llguidance&gt;=1.7.0,&lt;1.8.0</code>, and every llguidance wheel needs glibc 2.31 (<code>manylinux_2_31</code>). Without <code>--only-binary</code>, pip instead tries to compile llguidance, which needs Rust.</li>
<li><strong>transformers on 3.15t: 2.3.0, from 2019.</strong> The new releases need tokenizers, safetensors and hf-xet, which have no 3.15t wheel. accelerate becomes 0.9.0 and diffusers 0.18.2 the same way. Plain pip installs transformers 5.24.1 and compiles the three from Rust instead.</li>
<li><strong>gradio on 3.15: 2.8.2, from 2022, below glibc 2.39.</strong> orjson 3.13.0 has a cp315 wheel, but it is tagged <code>manylinux_2_39</code>.</li>
<li><strong>outlines on 3.14: 0.0.41.</strong> outlines 1.3.3 says <code>Requires-Python &lt;3.14</code>. Plain pip lands on 0.1.14 and compiles outlines-core 0.1.26 from Rust. uv 0.13.10 installs outlines 1.3.3 on 3.14 anyway: it was the one place where uv and pip disagreed in our @@NPAIR@@ paired runs.</li>
<li><strong>sglang on glibc below 2.34: 0.5.10.post1 or older.</strong> sglang 0.5.23 ships only <code>manylinux_2_34</code> wheels, for 3.11 to 3.13.</li>
</ul>

<h2 id="wheels">Which Python versions does the newest release of each package have wheels for?</h2>
<p><strong>A number is the glibc the Linux x86_64 wheel needs (2.28 means <code>manylinux_2_28</code>). &ldquo;any&rdquo; is a pure-Python wheel. &ldquo;sdist&rdquo;: no wheel, pip compiles it. &ldquo;Requires-Python&rdquo;: the release excludes that Python, so pip looks at older releases.</strong></p>
<div class="tw"><table>
<thead><tr><th>package</th><th>newest</th><th>date</th>@@PYHEAD@@</tr></thead>
<tbody>
@@T2@@
</tbody></table></div>
<p class="note">Read from the PyPI JSON API on @@ASOF@@: the newest final release (no pre-releases, no yanked files), its <code>Requires-Python</code>, and every wheel's tags. Linux x86_64 glibc only (no musllinux, no aarch64). torchvision 0.29.2 also excludes exactly 3.14.1 (<code>!=3.14.1</code>), which this table does not show.</p>

<h2 id="errors">What the errors mean</h2>
<h3>&ldquo;Cannot install on Python version 3.15.2; only versions &gt;=3.10,&lt;3.14 are supported&rdquo; / &ldquo;Failed to build 'numba' when getting requirements to build wheel&rdquo;</h3>
<p>You ran <code>pip install vllm</code> on Python 3.15. Every vLLM release from 0.8.4 on declares a Python upper bound that excludes 3.15 (0.34.0: <code>&lt;3.15</code>), so pip falls back to <strong>vLLM 0.8.3</strong> (2025-04-06), whose <code>Requires-Python</code> is just <code>&gt;=3.9</code>. It pins <code>numba==0.61</code> and <code>torch==2.6.0</code>. numba 0.61 has no 3.15 wheel, and its <code>setup.py</code> refuses newer Pythons. The fix is a Python vLLM supports (3.11 to 3.14), not numba.</p>
<h3>&ldquo;Ignored the following versions that require a different python version: &hellip; 0.34.0 Requires-Python &lt;3.15,&gt;=3.11&rdquo; / &ldquo;No matching distribution found for vllm==0.34.0&rdquo;</h3>
<p>The same thing when you pin the version. pip lists every release it skipped and the <code>Requires-Python</code> of each. This is the message to look for: it names the Python range the package accepts.</p>
<h3>&ldquo;Could not find a version that satisfies the requirement tensorflow (from versions: none)&rdquo;</h3>
<p>No release has a wheel for your Python and there is no sdist, so there is nothing to fall back to. As of @@ASOF@@ this is TensorFlow on 3.14t, 3.15 and 3.15t, ray on 3.14t, 3.15 and 3.15t, and onnxruntime / onnxruntime-gpu on 3.15 and 3.15t. faster-whisper on 3.15 fails differently: it needs onnxruntime and PyAV, and pip first tries to compile <code>av</code>.</p>
<h3>&ldquo;Cargo, the Rust package manager, is not installed or is not on PATH&rdquo;</h3>
<p>pip is compiling a Rust package because no wheel matches. On the free-threaded builds this is the norm: abi3 wheels never install there, so tokenizers, safetensors and hf-xet (for transformers, peft, trl, sentence-transformers) build from source on 3.15t, and safetensors also on 3.14t. outlines-core 0.1.26, which outlines 0.1.x needs (sglang pins outlines 0.1.11), has no wheel past 3.12, so pip compiles it from Rust for sglang on 3.13 and 3.14 and for outlines on 3.14 and newer. Use the regular build (<code>python3.15</code>, not <code>python3.15t</code>), or install a Rust toolchain.</p>
<h3>pip installed <code>tensorflow-2.22.0rc1</code> on Python 3.14</h3>
<p>pip accepts a pre-release when no final release fits. TensorFlow 2.21.0 stops at cp313; 2.22.0rc1 (2026-11-16) has a cp314 wheel. Pin <code>tensorflow==2.21.0</code> and use 3.13 if you need a stable release.</p>

<h2 id="method">How this was measured</h2>
<ol>
<li>PyPI JSON for @@NPKG@@ packages, read on @@ASOF@@. For every final release since 2021-10-01 (Python 3.10.0 came out on 2021-10-04), each wheel's tags were matched against each CPython: <code>cp3X-cp3X</code> exactly, <code>abi3</code> for that version and newer (not free-threaded), <code>cp3Xt</code> and <code>abi3t</code> for free-threaded, <code>py3-none-any</code> everywhere, all only where the file's <code>Requires-Python</code> allows. A wheel counts on Linux x86_64 if its <code>manylinux</code> tag is at or below your glibc.</li>
<li>For @@NT@@ packages people install as the top of a stack, the real pip 26.3 of CPython 3.10.20, 3.11.18, 3.12.16, 3.13.18, 3.14.10, 3.15.2, 3.14.10t and 3.15.2t ran <code>pip install --dry-run --report</code>: once plainly (sdists allowed, on Ubuntu with glibc 2.39), and with <code>--only-binary=:all:</code> plus every <code>manylinux</code> tag up to glibc 2.28 and 2.35. A second wheels-only run pinned the newest release to find what blocks it. uv 0.13.10 (<code>uv pip install --dry-run --python-platform x86_64-manylinux_2_XX --only-binary :all:</code>) ran on the same interpreters.</li>
<li>Source packages pip would compile were classified by their sdist contents (maturin or Cargo.toml: Rust; .c/.cpp files: C/C++).</li>
</ol>
<p class="note">Two traps if you repeat this with one interpreter: pip's <code>--python-version</code> still evaluates markers such as <code>python_version &gt;= "3.13"</code> against the Python that runs pip, and an explicit <code>--platform manylinux_2_35_x86_64</code> does not include the older <code>manylinux</code> tags. We first got wrong answers both ways, so every run here uses the real interpreter and the full tag list.</p>

<h2 id="limits">What this page does not cover</h2>
<ul>
<li>Windows, macOS and aarch64 wheels, and musl (Alpine).</li>
<li>Whether a compile actually succeeds: we only record that pip starts one. Packages from other indexes (the PyTorch CUDA index, wheels.vllm.ai, conda-forge).</li>
<li>Whether a package works on a Python once installed. Some ship a wheel before their dependencies do; the measured table shows the whole dependency tree only for the @@NT@@ packages we ran.</li>
</ul>

<h2 id="faq">Questions</h2>
<dl>
@@FAQ@@
</dl>

<p class="note">Related: <a href="/en/vllm-torch-cuda-driver-matrix/">vLLM compatibility matrix: which PyTorch, CUDA and NVIDIA driver each release needs</a>; <a href="/en/triton-import-name-version-lookup/">Triton import errors and the Triton each PyTorch pins</a>; <a href="/en/vllm-removed-flags-lookup/">vLLM arguments and environment variables removed by release</a>.</p>

<h2 id="sources">Sources</h2>
<ul>
<li>PyPI JSON API, <code>https://pypi.org/pypi/&lt;package&gt;/json</code>, read @@ASOF@@ (<a href="https://pypi.org/project/vllm/0.34.0/">vllm 0.34.0</a>, <a href="https://pypi.org/project/vllm/0.8.3/">vllm 0.8.3</a>, <a href="https://pypi.org/project/torch/2.15.0/">torch 2.15.0</a>, <a href="https://pypi.org/project/tensorflow/2.22.0rc1/">tensorflow 2.22.0rc1</a>, <a href="https://pypi.org/project/llguidance/1.9.1/">llguidance 1.9.1</a>, <a href="https://pypi.org/project/orjson/3.13.0/">orjson 3.13.0</a>).</li>
<li><a href="https://www.python.org/downloads/release/python-3150/">Python 3.15.0 release</a> (2026-10-09) and <a href="https://peps.python.org/pep-0790/">PEP 790</a>, the 3.15 schedule.</li>
<li><a href="https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/">Platform compatibility tags</a> and <a href="https://peps.python.org/pep-0600/">PEP 600</a> (manylinux_x_y).</li>
<li><a href="https://pip.pypa.io/en/stable/cli/pip_install/">pip install</a> (<code>--only-binary</code>, <code>--platform</code>, <code>--python-version</code>, <code>--report</code>).</li>
</ul>
</main>
<script>
(function () {
  "use strict";
  var PYS = @@PYS@@, D = null, M = null, KT = {pure: "pure Python", rust: "Rust", c: "C", "c++": "C++", cuda: "CUDA"};
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
  // code: integer N = wheel needs glibc 2.N (0 = pure), "aN" = abi3 wheel, "p" Requires-Python excludes, "s" sdist only, "x" nothing
  function fits(c, g) {
    if (typeof c === "number") return c <= g;
    if (c.charAt(0) === "a") return +c.slice(1) <= g;
    return false;
  }
  function describe(c, g) {
    if (typeof c === "number") return c === 0 ? "pure-Python wheel" : (c <= g ? "wheel (needs glibc 2." + c + ")" : "wheel needs glibc 2." + c + ", newer than yours");
    if (c.charAt(0) === "a") { var n = +c.slice(1); return n <= g ? "abi3 wheel (needs glibc 2." + n + ")" : "abi3 wheel needs glibc 2." + n + ", newer than yours"; }
    return {p: "Requires-Python excludes this Python", s: "no wheel: pip compiles the sdist", x: "no wheel and no sdist"}[c];
  }
  function lookup(pkg, py, g) {
    var rels = D.pkgs[pkg], i = PYS.indexOf(py), lat = rels[rels.length - 1], res = {latest: lat, latestCode: lat[3][i], newest: null, first: null};
    for (var k = 0; k < rels.length; k++) {
      if (fits(rels[k][3][i], g)) { if (!res.first) res.first = rels[k]; res.newest = rels[k]; }
    }
    return res;
  }
  function measuredRow(t, py) {
    if (!M || !M.t[t]) return "";
    var c = M.t[t].py[py], d = c.def, out = [];
    if (d.fail) {
      var f = d.fail, k = M.sdist_kind[f.pkg];
      out.push("<tr><td>pip install " + esc(t) + "</td><td>" + (f.kind === "nodist" ? "fails: no wheel for <code>" + esc(f.pkg) + "</code>" :
        f.kind === "build" ? "fails building <code>" + esc(f.pkg) + "</code>" + (k ? " (" + esc(KT[k] || k) + ")" : "") :
        f.kind === "timeout" ? "starts compiling <code>" + esc(f.pkg) + "</code>" : "fails") + " <span class='mut'>(measured, glibc 2.39)</span></td></tr>");
    } else {
      var comp = d.src.filter(function (s) { return M.sdist_kind[s] !== "pure"; });
      out.push("<tr><td>pip install " + esc(t) + "</td><td>" + esc(d.v) + (d.v === M.t[t].latest ? " (newest)" : " (older than " + esc(M.t[t].latest) + ")") +
        (comp.length ? "; compiles " + comp.map(function (s) { return "<code>" + esc(s) + "</code>"; }).join(", ") : "") + " <span class='mut'>(measured, glibc 2.39)</span></td></tr>");
    }
    ["28", "35"].forEach(function (g) {
      var w = c["wo" + g];
      out.push("<tr><td>wheels only, glibc 2." + g + "</td><td>" + (w.v ? esc(w.v) : "nothing installs") +
        (w.latest_ok ? "" : "; newest blocked by <code>" + esc(w.blk === "self" ? t + " itself" : w.blk) + "</code>") + "</td></tr>");
    });
    return out.join("");
  }
  function render() {
    if (!D) return;
    var pkg = document.getElementById("pkg").value, py = document.getElementById("py").value, g = +document.getElementById("glibc").value;
    var r = lookup(pkg, py, g), lat = r.latest, ok = fits(r.latestCode, g), h = [];
    h.push("<p><strong>" + (ok ? "Yes: " + esc(pkg) + " " + esc(lat[0]) + " has a wheel for Python " + esc(py) + "." :
      r.newest ? "Not the newest release. The newest " + esc(pkg) + " with a wheel for Python " + esc(py) + " here is " + esc(r.newest[0]) + " (" + esc(r.newest[1]) + ")." :
      "No " + esc(pkg) + " release since 2021-10 has a wheel for Python " + esc(py) + " here.") + "</strong></p>");
    var mt = M && M.t[pkg] ? M.t[pkg].py[py] : null;
    if (mt) {
      var dd = mt.def, w = mt[g < 35 ? "wo28" : "wo35"];
      if (dd.fail || dd.v !== M.t[pkg].latest || !w.latest_ok)
        h.push("<p>That is the package's own wheel. Its dependencies decide what pip really does: " +
          (dd.fail ? "a plain <code>pip install " + esc(pkg) + "</code> on " + esc(py) + " fails." : "a plain <code>pip install " + esc(pkg) + "</code> on " + esc(py) + " gave " + esc(dd.v) + ".") + " See the measured rows below.</p>");
    } else if (!ok && r.newest) {
      h.push("<p class='note'>This checks the package's own wheels only. A dependency may still have no wheel for your Python; pinning the version makes pip show the real reason.</p>");
    }
    h.push("<table><tbody>");
    h.push("<tr><td>newest release</td><td>" + esc(lat[0]) + " (" + esc(lat[1]) + "): " + esc(describe(r.latestCode, g)) + (lat[2] ? "; Requires-Python <code>" + esc(lat[2]) + "</code>" : "") + "</td></tr>");
    if (r.newest && !ok && !mt) h.push("<tr><td>to install</td><td><code>pip install &quot;" + esc(pkg) + "==" + esc(r.newest[0]) + "&quot;</code></td></tr>");
    if (r.first) h.push("<tr><td>first with a wheel</td><td>" + esc(r.first[0]) + " (" + esc(r.first[1]) + ")</td></tr>");
    h.push(measuredRow(pkg, py));
    h.push("</tbody></table>");
    document.getElementById("out").innerHTML = h.join("");
  }
  ["pkg", "py", "glibc"].forEach(function (k) { document.getElementById(k).addEventListener("change", render); });
  var sel = document.getElementById("pkg"); sel.value = "vllm";
  Promise.all([fetch("data.json").then(function (r) { return r.json(); }), fetch("measured.json").then(function (r) { return r.json(); })]).then(function (a) {
    D = a[0]; M = a[1]; render();
  }).catch(function () { document.getElementById("out").innerHTML = "<p class='note'>Could not load data.json.</p>"; });
  if (typeof window !== "undefined") window.__wheelLookup = {lookup: function (p, y, g) { return lookup(p, y, g); }, ready: function () { return !!D; }};
})();
</script>
</body>
</html>
"""

n_pair = N_T * len(PYS) * 2 * 2
rep = {
    "URL": URL, "LD": LD_JSON, "ASOF": AS_OF, "PUB": PUB, "NPKG": str(N_PKG), "NREL": "{:,}".format(N_REL), "NRUNS": "{:,}".format(N_RUNS),
    "NT": str(N_T), "NPAIR": "{:,}".format(n_pair), "OPTS": OPTS, "PYOPTS": PY_OPTS,
    "PYHEAD": "".join("<th>%s</th>" % p for p in PYS), "T1": "\n".join(T1_ROWS), "T2": "\n".join(T2_ROWS),
    "FAQ": "\n".join("<dt>%s</dt>\n<dd>%s</dd>" % (e(q), a) for q, a in FAQ), "PYS": json.dumps(PYS),
}
out = PAGE
for k, v in rep.items():
    out = out.replace("@@%s@@" % k, v)
assert "@@" not in out
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "index.html").write_text(out)
shutil.copy(data_p, out_dir / "data.json")
shutil.copy(meas_p, out_dir / "measured.json")
print("index.html", len(out.encode()), "bytes;", N_PKG, "packages;", N_REL, "releases;", N_RUNS, "runs")
