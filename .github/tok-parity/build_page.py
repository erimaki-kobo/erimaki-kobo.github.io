#!/usr/bin/env python3
"""Build en/gguf-tokenizer-parity-check/index.html from the measured results.

  python build_page.py <page dir>      # reads <page dir>/tokcheck.py and <page dir>/repro/*, writes <page dir>/index.html

Every number in the text comes from the files, and the sentences that depend on a result
are guarded by an assert: if a rerun changes the result, this script stops instead of
publishing a sentence that is no longer true.
"""
import html, importlib.util, json, os, re, sys

page = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
DATE = "2026-12-01"
SLUG = "gguf-tokenizer-parity-check"
URL = "https://erimaki-kobo.github.io/en/%s/" % SLUG
NEW, OLD = "b12899", "b12738"
E = html.escape

spec = importlib.util.spec_from_file_location("tokcheck", os.path.join(page, "tokcheck.py"))
tc = importlib.util.module_from_spec(spec); spec.loader.exec_module(tc)

# ---- data
rows = [json.loads(l) for l in open(os.path.join(page, "repro", "results.jsonl"))]
by = {(r["build"], r["case"]): r for r in rows}
cases = [r["case"] for r in rows if r["build"] == NEW]
assert len(cases) == 14 and len(rows) == 28
for c in cases:  # the two builds agree on every case
    a, b = by[(NEW, c)], by[(OLD, c)]
    assert a["causes"] == b["causes"] and a["categories"] == b["categories"], c

io = {}
for l in open(os.path.join(page, "repro", "inp_out.txt")):
    m = re.match(r"(b\d+) (\S+) bin: (\d+)/(\d+) same as \.out", l)
    assert m, l
    io[(m.group(1), m.group(2))] = (int(m.group(3)), int(m.group(4)))
vocabs = sorted({k[1] for k in io})
n_vocab = len(vocabs)
n_ref = sum(io[(NEW, v)][1] for v in vocabs)
assert n_vocab == 15 and all(io[(b, v)][0] == io[(b, v)][1] for b in (NEW, OLD) for v in vocabs)
assert n_ref == 708

R = lambda c: by[(NEW, c)]
n_plain = len(tc.PLAIN)
assert n_plain == 37 and len(tc.SPECIAL_SHAPES) == 8
# claims used in the prose
assert R("llama3-as-shipped")["causes"] == [] and R("llama3-add-bos")["causes"] == [] and R("spm-as-shipped")["causes"] == []
assert R("qwen-clean")["causes"] == ["unicode-normalization"] and R("qwen-clean")["categories"]["unicode"] == [10, 1]
assert R("qwen-no-pre")["causes"][0] == "pre-missing" and R("qwen-no-pre")["categories"]["code"] == [5, 5]
assert R("qwen-pre-default")["categories"] == R("qwen-no-pre")["categories"]
assert R("qwen-pre-llama-bpe")["causes"] == ["unicode-normalization", "bos-eos"]
assert R("qwen-pre-llama-bpe")["categories"]["digits"][1] == 0
assert R("qwen-im-start-normal")["categories"]["special"] == [40, 8]
assert R("qwen-think-normal")["categories"]["special"] == [48, 16]
assert R("qwen-add-bos")["categories"]["bos-eos"] == [2, 2]
assert R("qwen-vocab-edit")["causes"] == ["vocab"]
assert R("llama3-pre-smaug")["causes"] == []
assert R("llama3-pre-qwen2")["causes"] == ["pre-tokenizer"] and R("llama3-pre-qwen2")["categories"]["digits"] == [5, 4]
assert R("llama3-pre-qwen2")["first"]["llama_cpp"] == [16, 17, 18, 19, 20, 21, 22] and R("llama3-pre-qwen2")["first"]["hf"] == [4513, 10961, 22]
assert R("spm-no-space-prefix")["causes"][0] == "normalizer"
n_strings = [sum(v[0] for v in r["categories"].values()) for r in rows]
assert (min(n_strings), max(n_strings)) == (63, 87)
assert len(MATRIX_IDS := ["qwen-clean", "qwen-no-pre", "qwen-pre-default", "qwen-pre-llama-bpe", "qwen-im-start-normal",
                          "qwen-think-normal", "qwen-add-bos", "qwen-vocab-edit", "llama3-as-shipped", "llama3-add-bos",
                          "llama3-pre-smaug", "llama3-pre-qwen2", "spm-as-shipped", "spm-no-space-prefix"]) == len(cases)
assert sorted(MATRIX_IDS) == sorted(cases)

sample = open(os.path.join(page, "repro", "sample_output.txt")).read().rstrip()
assert "looks like: special-type" in sample
css = open(os.path.join(here, "style.css")).read().strip()

# ---- pieces
GH = "https://github.com/ggml-org/llama.cpp/"
def iss(n, kind="issues"):
    return '<a href="%s%s/%d">#%d</a>' % (GH, kind, n, n)

CAUSES = [
    ("vocab", "The vocabulary is not the same",
     "Different vocabulary size, or a different token text at the same id. Everything after it differs.",
     "The GGUF was converted from another revision, or from a fine-tune or merge that added tokens.",
     "Reconvert from the exact model directory you compare against."),
    ("special-type", "A special token is typed NORMAL",
     "The token's text is split into pieces (<code>&lt;</code>, <code>|</code>, <code>im</code>, <code>_start</code> ...) even with special-token parsing on. Chat prompts reach the model as fragments, with no error.",
     "llama.cpp only matches a token as a whole when its <code>tokenizer.ggml.token_type</code> is CONTROL (3), USER_DEFINED (4) or UNKNOWN (2). The converter writes NORMAL (1) when the token is missing from the added tokens of the directory it reads.",
     "Reconvert from a directory whose <code>tokenizer.json</code> / <code>tokenizer_config.json</code> still list the token as an added token, or rewrite the type entries."),
    ("pre-missing", "No <code>tokenizer.ggml.pre</code>",
     "Contractions, runs of spaces, digits and punctuation split differently. The log says <code>missing pre-tokenizer type, using: 'default'</code> and <code>GENERATION QUALITY WILL BE DEGRADED!</code>.",
     "A BPE GGUF made by an old or third-party converter. llama.cpp falls back to the <code>default</code> rule.",
     "Reconvert, or write the name into a copy: <code>gguf-new-metadata in.gguf out.gguf --pre-tokenizer NAME</code>."),
    ("pre-tokenizer", "Wrong pre-tokenizer name, or a rule that differs in this build",
     "Plain text without special tokens differs, usually only one kind: digits (<code>1234567</code>), whitespace before punctuation, or letters with combining marks.",
     "The converter picks the name from a hash of the Hugging Face tokenizer's output (<code>chkhsh</code>). A hand-mapped hash, a newer <code>transformers</code> that tokenizes the probe text differently, or a regex bug in llama.cpp all end here.",
     "Look up the <code>chkhsh</code> that tokcheck prints, fix the name in a copy, and update llama.cpp (see the table of fixes below)."),
    ("unicode-normalization", "NFC normalization is skipped",
     "Only text with decomposed characters differs: <code>e</code> + U+0301 stays two tokens where Hugging Face first composes it to <code>&eacute;</code>.",
     "The tokenizer.json has an NFC normalizer. llama.cpp reads <code>tokenizer.ggml.normalizer.nfc</code> for Unigram vocabularies only. BPE text is tokenized as given, except <code>pre = raon</code>, where NFC is hard-coded (b12758 and later).",
     "Normalize prompts before sending: <code>unicodedata.normalize(\"NFC\", text)</code>."),
    ("bos-eos", "BOS / EOS are added differently",
     "The ids differ only at the start or the end.",
     "<code>tokenizer.ggml.add_bos_token</code> is missing or wrong, or the pre-tokenizer name brings its own default: <code>llama-bpe</code> turns BOS on.",
     "Set <code>add_bos_token</code> in the header; do not add BOS in the template as well."),
    ("space-after-special / normalizer", "Whitespace around special tokens, or the SentencePiece space prefix",
     "Ids differ right after a special token, or every string differs in its first token.",
     "Hugging Face decides per token (<code>lstrip</code> / <code>rstrip</code>) and per tokenizer (<code>legacy</code>, slow or fast). GGUF has no field for the per-token flags; llama.cpp hard-codes them for a few model families and uses <code>tokenizer.ggml.add_space_prefix</code> for the prefix.",
     "Compare with the chat template applied, against the Hugging Face variant the model was trained with (<code>--slow</code>)."),
]

def case_row(cid, label):
    r = R(cid)
    diff = ", ".join("%s %d of %d" % (k, v[1], v[0]) for k, v in r["categories"].items() if v[1]) or "none"
    f = r["first"]
    ids = lambda l: E(str(l[:8])[1:-1]) + (", &hellip;" if len(l) > 8 else "")
    ex = "" if not f else "<code>%s</code><br>llama.cpp <code>%s</code><br>HF <code>%s</code>" % (
        E(ascii(f["text"])[1:-1]), ids(f["llama_cpp"]), ids(f["hf"]))
    cls = "ok" if not r["causes"] else "bad"
    return '<tr><td>%s</td><td class="%s">%s</td><td>%s</td><td>%s</td></tr>' % (
        label, cls, diff, ex, ", ".join("<code>%s</code>" % c for c in r["causes"]) or "same ids")

MATRIX = [
    ("qwen-clean", "Qwen2 vocabulary, nothing changed"),
    ("qwen-no-pre", "Qwen2, <code>tokenizer.ggml.pre</code> removed"),
    ("qwen-pre-default", "Qwen2, <code>pre = default</code>"),
    ("qwen-pre-llama-bpe", "Qwen2, <code>pre = llama-bpe</code>"),
    ("qwen-im-start-normal", "Qwen2, <code>&lt;|im_start|&gt;</code> typed NORMAL"),
    ("qwen-think-normal", "Qwen2, <code>&lt;think&gt;</code> and <code>&lt;/think&gt;</code> typed NORMAL"),
    ("qwen-add-bos", "Qwen2, <code>add_bos_token = true</code>"),
    ("qwen-vocab-edit", "Qwen2, text of one token changed"),
    ("llama3-as-shipped", "Llama 3 vocabulary, nothing changed"),
    ("llama3-add-bos", "Llama 3, <code>add_bos_token = true</code>"),
    ("llama3-pre-smaug", "Llama 3, <code>add_bos_token = true</code> and <code>pre = smaug-bpe</code>"),
    ("llama3-pre-qwen2", "Llama 3, <code>add_bos_token = true</code> and <code>pre = qwen2</code>"),
    ("spm-as-shipped", "Llama 2 SentencePiece vocabulary, nothing changed"),
    ("spm-no-space-prefix", "Llama 2 SentencePiece, <code>add_space_prefix = false</code>"),
]

KNOWN = [
    ("Gemma 4", "<code>\\n\\n</code> became two tokens (107, 107); Hugging Face gives one (108)",
     "PR %s" % iss(21343, "pull"), "Fixed in b8648 (2026-04-03). The GGUF does not change; update llama.cpp."),
    ("gpt-oss, Mistral NeMo and others (<code>pre</code> = gpt-4o, tekken, llama4, kanana2, talkie, minimax-m2)",
     "Combining marks are split off their letters: Hindi <code>&#2342;&#2368;</code> gives [2587, 840] on gpt-oss, Hugging Face [25589]. The report counts 271 of 7,248 test strings.",
     iss(30787), "The issue is still open, but commit d8d92973c (PR %s) is in b11753 (2026-10-20) and later. Update llama.cpp and test again." % iss(30845, "pull")),
    ("Inkling 2", "<code>def f(*args, **kwargs):</code> differs because <code>ignore_merges</code> was off",
     iss(32798), "Fixed in b12641 (2026-11-22) by PR %s." % iss(32799, "pull")),
    ("Falcon-H1 (<code>pre = falcon-h1</code>)", "Whitespace runs before punctuation: <code>a&nbsp;&nbsp;#</code> gives [588, 731, 731, 526], Hugging Face [588, 767, 526]. The report counts 190 of 676 non-empty lines.",
     iss(32953), "Not fixed in b12899: the fix, PR %s, is not in the history yet." % iss(33223, "pull")),
    ("Gemma 3 exported by Unsloth", "<code>&lt;start_of_turn&gt;</code> and <code>&lt;end_of_turn&gt;</code> (ids 105, 106) written as NORMAL, so the chat markers are split into pieces",
     '<a href="https://github.com/unslothai/unsloth/issues/5070">unsloth #5070</a>', "Reported with unsloth 2026.4.5 and transformers 5.5.0; the maintainers prepared a fix on a branch. Re-export with a version that includes it, or set the two types to 3."),
    ("BitNet b1.58 2B4T official GGUF", "No <code>tokenizer.ggml.pre</code>: a test sentence is 31 tokens instead of 29",
     '<a href="https://github.com/microsoft/BitNet/issues/684">BitNet #684</a>', "Open. The report's fix is <code>tokenizer.ggml.pre = llama-bpe</code>."),
    ("DeepSeek and R1-Distill models converted with <code>transformers</code> 5.x", "The pre-tokenizer hash changes, so the converter crashes or picks another name (R1-Distill-Llama as <code>smaug-bpe</code>, DeepSeek-V3 as <code>joyai-llm</code>)",
     "PR %s (draft)" % iss(31576, "pull"), "Not merged as of b12899. llama.cpp's requirements pin <code>transformers==4.57.6</code>; convert with that version."),
    ("Llama 2 / TinyLlama / Mistral 7B (SentencePiece)", "One space after a special token: <code>&lt;/s&gt; XML</code> reported as [2, 259, 9165], Hugging Face [2, 29871, 6560]",
     iss(23840), "We could not reproduce it with llama.cpp's own Llama 2 vocabulary file: b12738 and b12899 both give [2, 29871, 6560]. The report used a 2024 TinyLlama GGUF that we could not download here."),
]

FAQ = [
    ("Why does my GGUF give different token ids than Hugging Face transformers?",
     "A correct conversion normally gives the same ids: llama.cpp %s matched the Hugging Face ids on all %d reference strings of the %d vocabularies in its test set. When yours differ, the usual causes are a special token typed NORMAL in the GGUF, a missing or wrong tokenizer.ggml.pre, a BOS setting that differs, NFC normalization that llama.cpp does not apply to BPE vocabularies, or a llama.cpp build older than a tokenizer fix." % (NEW, n_ref, n_vocab)),
    ("How do I compare llama.cpp tokenization with the Hugging Face tokenizer?",
     "Tokenize the same strings on both sides with special-token parsing on and BOS handled the same way, then find the first id that differs. tokcheck.py does this through llama-tokenize, llama-server /tokenize or llama-cpp-python (only the llama-tokenize path was tested against real llama.cpp), reads the GGUF header, and names the likely cause. By hand, use llama-tokenize -m model.gguf -f text.txt --ids --no-bos --no-escape and tokenizer.encode(text, add_special_tokens=False)."),
    ("Why is <|im_start|> or <start_of_turn> split into several tokens in llama.cpp?",
     "Its token type in the GGUF is NORMAL. llama.cpp matches a token as a whole only when tokenizer.ggml.token_type is CONTROL, USER_DEFINED or UNKNOWN. In our test, changing <|im_start|> to NORMAL split it into six tokens in every prompt that contained it, with no warning. Reconvert from a model directory that still lists the token among its added tokens."),
    ("Does --override-kv tokenizer.ggml.pre work with llama-tokenize?",
     "No. In %s llama-tokenize accepts --override-kv but loads the model with default parameters, so the override is ignored and the ids do not change. To test another pre-tokenizer name, write it into a copy of the file with gguf-new-metadata in.gguf out.gguf --pre-tokenizer NAME; in our test that restored the Hugging Face ids." % NEW),
    ("Does llama.cpp apply the tokenizer's NFC normalizer?",
     "Only for Unigram vocabularies, through the tokenizer.ggml.normalizer.nfc key (b11612 and later), and for the BPE pre-tokenizer raon, where it is hard-coded (b12758 and later). Other BPE vocabularies are tokenized as given. With the Qwen2 vocabulary, e followed by U+0301 gave [68, 53839] in llama.cpp and [963] on the Hugging Face side, where Qwen2Tokenizer applies NFC; after normalizing the input to NFC, llama.cpp gave the same ids."),
    ("Does a tokenizer mismatch change output quality?",
     "It can. Two reports measured it: with the BitNet b1.58 2B4T GGUF that lacks tokenizer.ggml.pre, WikiText-2 perplexity was 16.74 against 14.963 with the pre-tokenizer set (BitNet issue 684), and llama.cpp issue 7476 measured about 15.5 against 6.2 on an old TinyLlama GGUF. We did not measure quality ourselves."),
]

TITLE = "GGUF Token IDs Differ from Hugging Face? Find the Cause"
DESC = ("GGUF tokenizes differently from transformers? Seven causes, the llama.cpp builds that fixed known mismatches, "
        "and a script that finds the first differing token.")
H1 = "GGUF token ids differ from Hugging Face transformers? Find the cause"
assert len(TITLE) <= 60, len(TITLE)
assert 150 <= len(DESC) <= 160, len(DESC)

org = {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"}
ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle", "@id": URL + "#article", "headline": H1, "description": DESC, "url": URL,
     "datePublished": DATE, "dateModified": DATE, "inLanguage": "en", "author": org, "publisher": org, "mainEntityOfPage": URL},
    {"@type": "SoftwareSourceCode", "@id": URL + "#code", "name": "tokcheck.py",
     "description": "Tokenizes the same strings with llama.cpp and with the Hugging Face tokenizer, reads the GGUF header, "
                    "reports the first differing token and names the likely cause.",
     "programmingLanguage": "Python", "url": URL + "tokcheck.py", "version": tc.VERSION,
     "license": "https://opensource.org/licenses/MIT", "isAccessibleForFree": True},
    {"@type": "FAQPage", "@id": URL + "#faq", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Erimaki Kobo", "item": "https://erimaki-kobo.github.io/"},
        {"@type": "ListItem", "position": 2, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 3, "name": H1, "item": URL}]},
]}

P = []
w = P.append
w("""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
<meta name="description" content="%s">
<link rel="canonical" href="%s">
<meta property="og:type" content="article">
<meta property="og:title" content="%s">
<meta property="og:description" content="%s">
<meta property="og:url" content="%s">
<script type="application/ld+json">%s</script>
<style>
%s
</style>
</head>
<body>
<main>
<p class="meta"><a href="/en/">Answers for LLM inference engineers</a></p>
<h1>%s</h1>""" % (E(TITLE), E(DESC), URL, E(H1), E(DESC), URL, json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"), css, E(H1)))

w("""<p class="lede"><strong>A correctly converted GGUF normally gives the same token ids as the Hugging Face tokenizer.</strong> llama.cpp %s gave the Hugging Face ids on all %d reference strings of the %d vocabularies in its own test set. When your ids differ, the cause is in the GGUF header or in the build, and it is usually one of seven things: a different vocabulary, a special token typed NORMAL, a missing <code>tokenizer.ggml.pre</code>, a wrong pre-tokenizer rule, NFC normalization that llama.cpp skips for BPE, a different BOS setting, or whitespace handling around special tokens. <a href="tokcheck.py">tokcheck.py</a> tokenizes the same strings on both sides, shows the first token that differs, and names the cause.</p>""" % (NEW, n_ref, n_vocab))
w("""<p class="meta">Published %s &middot; llama-tokenize built from llama.cpp %s (2026-12-01) and %s (2026-11-25), CPU. References: <code>tokenizers</code> 0.23.3 with <code>transformers</code> 5.24.1, and the slow SentencePiece tokenizer of <code>transformers</code> 4.57.6. The Hugging Face tokenizers were rebuilt from llama.cpp's vocabulary files, because the machine could not reach huggingface.co (details under <a href="#method">How this was measured</a>). Issue states were read on %s &middot; tokcheck.py %s</p>""" % (DATE, NEW, OLD, DATE, tc.VERSION))

w("""<h2 id="causes">Why does a GGUF tokenize differently from the Hugging Face tokenizer?</h2>
<p>Because the GGUF header says something different from the tokenizer files, or because the llama.cpp build implements one rule differently. The table lists the seven causes in the order to rule them out; the first column is the name tokcheck.py prints.</p>
<div class="tw"><table>
<thead><tr><th>Cause</th><th>What you see</th><th>Why</th><th>Fix</th></tr></thead><tbody>""")
for code, name, see, why, fix in CAUSES:
    w("<tr><td><code>%s</code><br>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (code, name, see, why, fix))
w("</tbody></table></div>")

w("""<h2 id="check">How do I check whether my GGUF tokenizes like the original model?</h2>
<p>Run tokcheck.py with the GGUF, the original tokenizer and one way to reach llama.cpp. It exits 0 when every string gives the same ids, 1 on a mismatch, 2 when it could not run.</p>
<pre><code>pip install transformers        # or only: pip install tokenizers, when --hf is a tokenizer.json
curl -O %stokcheck.py

# with the llama-tokenize binary from your llama.cpp build
python tokcheck.py --gguf model.gguf --hf ./original-model --llama-tokenize ./build/bin/llama-tokenize

# with a running llama-server that has the GGUF loaded
python tokcheck.py --gguf model.gguf --hf Qwen/Qwen3-0.6B --server http://127.0.0.1:8080

# header only (no llama.cpp needed): vocabulary, token types, chkhsh
python tokcheck.py --gguf model.gguf --hf ./original-model --static</code></pre>
<p>It tokenizes %d fixed strings (words, whitespace runs, digits, code, non-Latin scripts and emoji), up to six of the model's own added tokens in %d positions each (alone, glued to text, followed by one space, two spaces, a newline), and two strings with BOS/EOS enabled. Add your own prompts with <code>--text-file</code>. The GGUF reader is built in; the script only needs <code>transformers</code> or <code>tokenizers</code>. This is the output for a Qwen2 vocabulary whose <code>&lt;|im_start|&gt;</code> was changed to NORMAL:</p>
<pre><code>%s</code></pre>
<p class="note">Tested here with <code>--llama-tokenize</code> (all results on this page). The <code>--server</code> path was run against a small relay that answers <code>/tokenize</code> with llama-tokenize's ids, not against llama-server itself; the request fields (<code>content</code>, <code>add_special</code>, <code>parse_special</code>) were checked against the server source in %s. The llama-cpp-python path was not run. <code>--slow</code> loads the slow SentencePiece tokenizer and needs <code>transformers</code> 4.x.</p>""" % (URL, n_plain, len(tc.SPECIAL_SHAPES), E(sample), NEW))

w("""<h2 id="faults">What does each cause look like in the token ids?</h2>
<p>We injected one fault at a time into copies of llama.cpp's vocabulary files and ran tokcheck.py. Each fault moves a different group of strings, which is how the script tells them apart. %s and %s gave the same result in all %d cases. In every Qwen2 case four placeholder ids (151665 to 151668) carry the names Qwen3 gives them, so that the vocabulary has added tokens that are not special.</p>
<div class="tw"><table>
<thead><tr><th>GGUF header</th><th>Strings that differ</th><th>First difference with the main cause</th><th>tokcheck.py says</th></tr></thead><tbody>""" % (NEW, OLD, len(cases)))
for cid, label in MATRIX:
    w(case_row(cid, label))
w("""</tbody></table></div>
<p>Four things in this table are easy to miss:</p>
<ul>
<li><strong>The unchanged Qwen2 file already differs on one string.</strong> The Hugging Face side normalizes to NFC (<code>Qwen2Tokenizer</code> in <code>transformers</code> sets an NFC normalizer) and llama.cpp does not: <code>e</code> + U+0301 is [68, 53839] in llama.cpp and [963] in Hugging Face. llama.cpp gave [963] once the input was NFC.</li>
<li><strong>A wrong pre-tokenizer name can pass most tests.</strong> With BOS kept on by <code>add_bos_token</code>, <code>qwen2</code> on a Llama 3 vocabulary only changed strings with digits (<code>1234567</code>: seven tokens instead of three), and <code>smaug-bpe</code> changed none of our strings.</li>
<li><strong>The pre-tokenizer name also sets defaults.</strong> <code>llama-bpe</code> on the Qwen2 vocabulary left the plain strings alone but turned BOS on, because that name sets <code>add_bos</code> and <code>ignore_merges</code> in llama.cpp.</li>
<li><strong>A NORMAL-typed <code>&lt;think&gt;</code> fails only in prompts that contain it.</strong> The plain strings behave exactly as in the unchanged file, so a test without the tag does not see it.</li>
</ul>""")

w("""<h2 id="fixes">Which llama.cpp builds fixed known tokenizer mismatches?</h2>
<p>Three of the reports below are fixed in current builds and one fix is not merged yet. Three more are in the GGUF or in the converter's environment, so updating llama.cpp does not help, and one we could not reproduce. Build numbers were read from the llama.cpp git history (first tag that contains the fix commit).</p>
<div class="tw"><table>
<thead><tr><th>Model or tokenizer</th><th>Mismatch</th><th>Report</th><th>Status on %s</th></tr></thead><tbody>""" % DATE)
for m, what, rep, st in KNOWN:
    w("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (m, what, rep, st))
w("""</tbody></table></div>
<p class="note">Token ids in this table are quoted from the reports; we did not have those models. For a pre-tokenizer hash the converter does not know (<code>BPE pre-tokenizer was not recognized</code>), see the <a href="/en/llama-cpp-pre-tokenizer-lookup/">chkhsh and pre-tokenizer lookup</a>.</p>""")

w("""<h2 id="byhand">How do I compare the two tokenizers by hand?</h2>
<p>Give both sides the same bytes, switch BOS off on both, and keep special-token parsing on. These four details produce false mismatches (measured on %s):</p>
<ul>
<li><code>llama-tokenize</code> processes escapes by default, also in files read with <code>-f</code>. A file with a literal backslash and <code>n</code> gave [64, 198, 65] (a newline); with <code>--no-escape</code> it gave [64, 1699, 65].</li>
<li><code>llama-tokenize</code> adds BOS when the model asks for it. Use <code>--no-bos</code> and compare with <code>tokenizer.encode(text, add_special_tokens=False)</code>.</li>
<li><code>llama-tokenize</code> ignores <code>--override-kv</code>. With <code>tokenizer.ggml.pre</code> removed, the ids were identical with and without <code>--override-kv tokenizer.ggml.pre=str:qwen2</code>. Writing the name into a copy with <code>gguf-new-metadata in.gguf out.gguf --pre-tokenizer qwen2</code> restored the Hugging Face ids.</li>
<li>llama-server's <code>/tokenize</code> defaults to <code>add_special: false</code> and <code>parse_special: true</code> (server source, %s).</li>
</ul>
<pre><code>printf '%%s' "&lt;|im_start|&gt;user" &gt; t.txt
llama-tokenize -m model.gguf -f t.txt --ids --no-bos --no-escape --log-disable
python -c "from transformers import AutoTokenizer as A; print(A.from_pretrained('./original-model').encode(open('t.txt').read(), add_special_tokens=False))"</code></pre>""" % (NEW, NEW))

w("""<h2 id="method">How was this measured?</h2>
<p>Everything ran on CPU with the real llama.cpp tokenizer code, and no model weights were involved. The method has three parts.</p>
<ul>
<li><strong>Reference set.</strong> llama.cpp ships %d vocabulary-only GGUFs with input strings and the ids the original Hugging Face tokenizer produced for them (<code>models/ggml-vocab-*.gguf.inp</code> and <code>.out</code>). We ran llama-tokenize from %s and %s over all of them: %d of %d strings matched in each build.</li>
<li><strong>Hugging Face side.</strong> The machine could not reach huggingface.co, so the reference tokenizers were rebuilt from those vocabulary files: Qwen2 and Llama 3 as <code>tokenizers</code> BPE pipelines (the vocabulary and merges are the real ones, the split regex was written by hand), Llama 2 as a SentencePiece model loaded by the slow <code>LlamaTokenizer</code> of <code>transformers</code> 4.57.6. Each rebuild reproduced all 47 lines of its <code>.out</code> file, and the two BPE rebuilds also reproduce the converter's hash for that tokenizer (<code>chkhsh</code> e636dc30&hellip; for qwen2 and 0ef9807a&hellip; for llama-bpe). The fast Llama 2 tokenizer rebuilt this way did not reproduce the <code>.out</code> file, so it was not used.</li>
<li><strong>Fault injection.</strong> %d header variants, each run once per build with tokcheck.py (%d runs of %d to %d strings; the number depends on how many added tokens the vocabulary has). One run is enough: tokenization is deterministic.</li>
</ul>
<p class="note">Not measured: real model files from the Hub, llama-server itself, llama-cpp-python, Ollama, and any effect on output quality. Scripts: <a href="repro/make_refs.py">make_refs.py</a>, <a href="repro/check_refs.py">check_refs.py</a>, <a href="repro/gguf_patch.py">gguf_patch.py</a>, <a href="repro/run_matrix.py">run_matrix.py</a>. Raw results: <a href="repro/results.jsonl">results.jsonl</a>, <a href="repro/inp_out.txt">inp_out.txt</a>.</p>""" % (n_vocab, NEW, OLD, n_ref, n_ref, len(cases), len(rows), min(n_strings), max(n_strings)))

w('<h2 id="faq">Questions people ask about GGUF tokenizer mismatches</h2>\n<dl>')
for q, a in FAQ:
    w("<dt>%s</dt><dd>%s</dd>" % (E(q), E(a)))
w("</dl>")

w("""<h2 id="related">Related</h2>
<ul>
<li><a href="/en/llama-cpp-pre-tokenizer-lookup/">llama.cpp pre-tokenizer lookup</a>: every <code>chkhsh</code> and pre-tokenizer name, and the first build that knows it.</li>
<li><a href="/en/generation-stop-tokens-check/">Why a model does not stop generating</a>: which tokens each engine stops on.</li>
<li><a href="/en/gguf-redownload-check/">Do I need to re-download this GGUF?</a>: what changed between two uploads of the same file.</li>
<li><a href="/en/gguf-embedding-rerank-parity-check/">Embeddings differ from sentence-transformers</a>: the same kind of check for vectors and rerank scores.</li>
</ul>
<h2 id="sources">Sources</h2>
<ul>
<li>llama.cpp %s: <a href="%sblob/%s/src/llama-vocab.cpp">src/llama-vocab.cpp</a> (special-token cache, pre-tokenizer names and their defaults, NFC comment), <a href="%sblob/%s/tools/tokenize/tokenize.cpp">tools/tokenize/tokenize.cpp</a>, <a href="%sblob/%s/tools/server/server-context.cpp">tools/server/server-context.cpp</a>, <a href="%sblob/%s/conversion/base.py">conversion/base.py</a> (<code>get_vocab_base_pre</code>), <a href="%sblob/%s/gguf-py/gguf/scripts/gguf_new_metadata.py">gguf_new_metadata.py</a>, <a href="%stree/%s/models">models/</a> (vocabulary files), <a href="%sblob/%s/requirements/requirements-convert_legacy_llama.txt">requirements</a></li>
<li>llama.cpp commits: <a href="%scommit/b069b10ab">b069b10ab</a> (Gemma 4), <a href="%scommit/d8d92973c">d8d92973c</a> (combining marks), <a href="%scommit/d2bceda3d">d2bceda3d</a> (Inkling 2), <a href="%scommit/10da8c463">10da8c463</a> (NFC for Unigram), <a href="%scommit/98f870c22">98f870c22</a> (SentencePiece prefix, b12751)</li>
<li>transformers v5.24.1: <a href="https://github.com/huggingface/transformers/blob/v5.24.1/src/transformers/models/qwen2/tokenization_qwen2.py">tokenization_qwen2.py</a> (NFC normalizer)</li>
<li>Reports: llama.cpp %s, %s, %s, %s, %s, PR %s, PR %s, PR %s; <a href="https://github.com/unslothai/unsloth/issues/5070">unsloth #5070</a>; <a href="https://github.com/microsoft/BitNet/issues/684">BitNet #684</a></li>
</ul>
</main>
</body>
</html>""" % ((NEW,) + (GH, NEW) * 7 + (GH,) * 5 + (iss(23840), iss(30787), iss(32798), iss(32953), iss(7476), iss(21343, "pull"), iss(31576, "pull"), iss(33223, "pull"))))

out = "\n".join(P) + "\n"
assert not re.search(r"[぀-ヿ一-鿿]", out.split("<main>")[1].replace(sample and E(sample), "")), "CJK in body text"
assert out.count("<h1") == 1
open(os.path.join(page, "index.html"), "w", encoding="utf-8").write(out)
print("wrote index.html", len(out), "bytes; title", len(TITLE), "desc", len(DESC))
