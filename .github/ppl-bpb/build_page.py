"""Build en/perplexity-bits-per-byte-check/index.html from repro/results.json.

usage: python3 -I build_page.py <results.json> <page dir> <today YYYY-MM-DD> <published YYYY-MM-DD>

Every number in the text comes from results.json; the sentences that interpret them are guarded by asserts,
so if a re-run changes a conclusion the build stops and the sentence has to be rewritten with the assert.
The Pile numbers and the OpenAI quotes are copied from their sources by hand (see PILE and OPENAI below).
"""
import html, json, math, os, re, sys

res_path, page_dir, today, published = sys.argv[1:5]
R = json.load(open(res_path))
SLUG = "perplexity-bits-per-byte-check"
URL = "https://erimaki-kobo.github.io/en/%s/" % SLUG
TAG = R["llama_cpp_tag"]
assert re.fullmatch(r"b\d+", TAG), TAG
LN2 = math.log(2)
runs = {(r["model"], r["n_ctx"]): r for r in R["runs"]}
B = R["baselines"]
TK = B["tokenizers"]
NAMES = {"gpt-2": "Toy A (GPT-2 BPE vocabulary)", "llama-spm": "Toy B (Llama 2 SentencePiece vocabulary)", "llama-bpe": "Toy C (Llama 3 BPE vocabulary)"}
SHORT = {"gpt-2": "Toy A", "llama-spm": "Toy B", "llama-bpe": "Toy C"}

# ---------- hand-copied facts ----------
# Gao et al., "The Pile", arXiv 2101.00027, Table 2 (bits per UTF-8 byte, one tenth of the test set). Read 2026-12-02.
PILE_MODELS = ["GPT-2 small", "GPT-2 medium", "GPT-2 large", "GPT-2 xl", "GPT-3 ada", "GPT-3 babbage", "GPT-3 curie", "GPT-3 davinci"]
PILE = {"The Pile (all components)": [1.2253, 1.0928, 1.0828, 1.0468, 0.9631, 0.8718, 0.7980, 0.7177],
        "Github": [1.7912, 1.3180, 1.7909, 1.6486, 0.8761, 0.7335, 0.6415, 0.5635]}
# OpenAI, "Perplexity and Intelligence", 2026-11-22. Values as printed in the post. Read 2026-12-02.
OPENAI_VALUES = [("GPT-3.5", 0.99), ("GPT-4", 0.91), ("&ldquo;losses below 0.8&rdquo;", 0.80), ("the model that &ldquo;started producing groundbreaking results&rdquo;", 0.76)]

# ---------- checks on the measured data ----------
assert len(R["runs"]) == 9
rel = max(abs(r["ppl_llama"] / r["ppl_torch"] - 1) for r in R["runs"])
assert rel < 5e-6, rel                                     # "agree to 5 significant digits"
assert abs(R["partial_run"]["ppl_llama"] / R["partial_run"]["ppl_torch"] - 1) < 2e-5
for r in R["runs"]:
    first = r["n_ctx"] // 2
    assert r["n_chunk"] == r["tokens_in_text"] // r["n_ctx"]
    assert r["tokens_scored"] == r["n_chunk"] * (r["n_ctx"] - 1 - first)
    assert abs(r["bits_per_byte"] - math.log(r["ppl_llama"]) * r["tokens_scored"] / LN2 / r["bytes_covered"]) < 1e-9
a, b, c = runs[("gpt-2", 512)], runs[("llama-spm", 512)], runs[("llama-bpe", 512)]
assert a["ppl_llama"] < b["ppl_llama"] < c["ppl_llama"]     # perplexity order: A best, C worst
assert b["bits_per_byte"] < c["bits_per_byte"] < a["bits_per_byte"]  # bits-per-byte order: B best, A worst
spread = c["ppl_llama"] / a["ppl_llama"]
assert 20 < spread < 40
assert 2.5 < b["ppl_llama"] / a["ppl_llama"] < 3.5                 # "about three times better"
shares = [r["share_of_text_scored"] for r in R["runs"]]
assert 0.49 < min(shares) and max(shares) < 0.50
short_err = [r["bits_per_byte_whole_file_shortcut"] / r["bits_per_byte"] - 1 for r in R["runs"]]
max_short = max(abs(x) for x in short_err)
assert max_short < 0.01
P = R["partial_run"]
p_err = P["bits_per_byte_whole_file_shortcut"] / P["bits_per_byte"] - 1
assert p_err < -0.03
esc_diff = {k: TK[k]["tokens"] - TK[k]["tokens_llama_tokenize_default_escapes"] for k in ("gpt-2", "llama-spm", "llama-bpe")}
assert all(v > 100 for v in esc_diff.values())
gz = B["compressors"]["gzip -9"]["bits_per_byte"]
best_comp = min(B["compressors"].items(), key=lambda kv: kv[1]["bits_per_byte"])
assert all(runs[(k, 512)]["bits_per_byte"] > gz + 0.05 for k in ("gpt-2", "llama-spm", "llama-bpe"))   # "at -c 512 all three are worse than gzip"
for k in ("gpt-2", "llama-spm", "llama-bpe"):
    assert runs[(k, 128)]["ppl_llama"] < runs[(k, 512)]["ppl_llama"] < runs[(k, 1024)]["ppl_llama"]  # toys trained on 128-token windows
o200k = TK["o200k_base"]["bytes_per_token"]
cl100k = TK["cl100k_base"]["bytes_per_token"]
t1 = R["output_type_1_rows"]
assert len(t1) == 8 and all(abs(math.exp(r[2]) / r[1] - 1) < 1e-5 for r in t1)   # third column is ln of the second


def f(x, n=4):
    return ("%." + str(n) + "f") % x


def n0(x):
    return "{:,}".format(int(x))


def pct(x, n=1):
    return ("%." + str(n) + "f%%") % (100 * x)


def spct(x, n=2):
    return ("%+." + str(n) + "f%%") % (100 * x)


# ---------- tables ----------
rows = []
for k in ("gpt-2", "llama-spm", "llama-bpe"):
    for cc in (128, 512, 1024):
        r = runs[(k, cc)]
        rows.append("<tr><td>%s</td><td class='n'>%d</td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%s</td>"
                    "<td class='n'>%s</td><td class='n'>%s</td><td class='n'><strong>%s</strong></td><td class='n'>%s (%s)</td></tr>" % (
                        SHORT[k], cc, n0(r["n_chunk"]), n0(r["tokens_scored"]), n0(r["bytes_covered"]), pct(r["share_of_text_scored"]),
                        f(r["ppl_llama"]), f(r["ppl_torch"]), f(r["bits_per_byte"]), f(r["bits_per_byte_whole_file_shortcut"]),
                        spct(r["bits_per_byte_whole_file_shortcut"] / r["bits_per_byte"] - 1)))
RUNS_TABLE = "\n".join(rows)

order_ppl = sorted(("gpt-2", "llama-spm", "llama-bpe"), key=lambda k: runs[(k, 512)]["ppl_llama"])
order_bpb = sorted(("gpt-2", "llama-spm", "llama-bpe"), key=lambda k: runs[(k, 512)]["bits_per_byte"])
rows = []
for k in ("gpt-2", "llama-spm", "llama-bpe"):
    r = runs[(k, 512)]
    t = R["toys"][k]
    rows.append("<tr><td>%s<br><span class='note'>%s, %d layers, width %d, vocabulary %s</span></td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%d</td>"
                "<td class='n'>%s</td><td class='n'>%s</td><td class='n'><strong>%s</strong></td><td class='n'>%d</td></tr>" % (
                    NAMES[k], t["arch"], t["layers"], t["width"], n0(t["vocab"]), f(r["bytes_per_token"], 3), f(r["ppl_llama"]),
                    order_ppl.index(k) + 1, f(r["nats_per_token"]), f(r["bits_per_token"]), f(r["bits_per_byte"]), order_bpb.index(k) + 1))
TOY_TABLE = "\n".join(rows)

rows = []
for k in ("gpt-2", "llama-spm", "llama-bpe", "cl100k_base", "o200k_base"):
    t = TK[k]
    extra = n0(t["tokens_llama_tokenize_default_escapes"]) + " (" + str(t["tokens_llama_tokenize_default_escapes"] - t["tokens"]) + ")" if "tokens_llama_tokenize_default_escapes" in t else "n/a"
    rows.append("<tr><td>%s</td><td class='n'>%s</td><td class='n'><strong>%s</strong></td><td class='n'>%s</td></tr>" % (html.escape(t["label"]), n0(t["tokens"]), f(t["bytes_per_token"], 3), extra))
TOK_TABLE = "\n".join(rows)

rows = []
for name, v in B["compressors"].items():
    rows.append("<tr><td><code>%s</code> (%s)</td><td class='n'>%s</td><td>measured here, whole text</td></tr>" % (name, "zstandard package" if name.startswith("zstd") else "Python standard library", f(v["bits_per_byte"], 3)))
for k in order_bpb:
    r = runs[(k, 512)]
    rows.append("<tr><td>%s, <code>-c 512</code></td><td class='n'>%s</td><td>measured here, the scored half of the text</td></tr>" % (SHORT[k], f(r["bits_per_byte"], 3)))
COMP_TABLE = "\n".join(rows)
PILE_TABLE = "\n".join("<tr><td>%s</td>%s</tr>" % (k, "".join("<td class='n'>%.4f</td>" % x for x in v)) for k, v in PILE.items())
PILE_HEAD = "".join("<th>%s</th>" % m for m in PILE_MODELS)

rows = []
for label, v in OPENAI_VALUES:
    rows.append("<tr><td>%s</td><td class='n'>%.2f</td><td class='n'>%s</td><td class='n'>%s</td><td class='n'>%s</td></tr>" % (
        label, v, f(v / LN2 / o200k, 3), f(v / o200k, 3), f(v * math.log(10) / LN2 / o200k, 3)))
WHATIF_TABLE = "\n".join(rows)

PRESETS = [{"id": k, "label": TK[k]["label"].split(" (")[0] + ": %.3f bytes per token on Python source" % TK[k]["bytes_per_token"], "bpt": round(TK[k]["bytes_per_token"], 6)}
           for k in ("o200k_base", "cl100k_base", "llama-bpe", "llama-spm", "gpt-2")]
EX = {"ppl": b["ppl_llama"], "tokens": b["tokens_scored"], "bytes": b["bytes_covered"], "ttok": b["tokens_in_text"], "fbytes": b["file_bytes"], "bpb": b["bits_per_byte"]}

FAQ = [
    ("How do I convert perplexity to bits per byte?",
     "Bits per byte = ln(perplexity) x tokens scored / (ln 2 x UTF-8 bytes those tokens cover). ln(perplexity) is the average loss in nats per token; multiplying by the token count gives the total, and dividing by ln 2 and by the bytes gives bits per byte. Example from this page: perplexity %s over %s tokens covering %s bytes is %s bits per byte."
     % (f(b["ppl_llama"]), n0(b["tokens_scored"]), n0(b["bytes_covered"]), f(b["bits_per_byte"]))),
    ("Can I compare perplexity between models that use different tokenizers?",
     "No. Perplexity is per token, and tokenizers cut the same text into different numbers of tokens. On the same Python source, three toy models here scored perplexity %s, %s and %s, but %s, %s and %s bits per byte: the model with the lowest perplexity had the worst bits per byte. Compare bits per byte (or total log-likelihood) on the same text instead."
     % (f(a["ppl_llama"], 1), f(b["ppl_llama"], 1), f(c["ppl_llama"], 1), f(a["bits_per_byte"], 2), f(b["bits_per_byte"], 2), f(c["bits_per_byte"], 2))),
    ("Can I compare my llama.cpp perplexity with OpenAI's log-perplexity of 0.8?",
     "No. OpenAI's numbers are a per-token loss on held-out data from its internal codebase, which is not public, and the post states neither the log base nor the tokenizer. Even after converting your own result to bits per byte you would be measuring a different text."),
    ("Does llama-perplexity score every token in the file?",
     "No. In llama.cpp %s it cuts the tokens into chunks of -c tokens (default 512), scores only the second half of each chunk (255 of 512 tokens) and drops the tail that does not fill a chunk. In the nine full runs here the scored tokens covered %s to %s of the bytes of the text."
     % (TAG, pct(min(shares)), pct(max(shares)))),
    ("Why does llama-tokenize report a different token count than llama-perplexity uses?",
     "llama-tokenize processes escape sequences such as \\n in the text and parses special tokens by default; llama-perplexity does neither, and its -f drops one trailing newline. Run llama-tokenize with --no-escape --no-parse-special to get the same tokens. On the Python source used here the default gave %d to %d fewer tokens."
     % (min(esc_diff.values()), max(esc_diff.values()))),
    ("Does lm-eval report bits per byte?",
     "Yes, for tasks with output_type loglikelihood_rolling such as wikitext. It prints word_perplexity, byte_perplexity and bits_per_byte, where bits_per_byte is minus the summed log-likelihood divided by the summed UTF-8 bytes and by ln 2, so no conversion is needed."),
]
assert 4 <= len(FAQ) <= 6
FAQ_HTML = "\n".join("<dt>%s</dt>\n<dd>%s</dd>" % (html.escape(q), html.escape(ans)) for q, ans in FAQ)

TITLE = "Perplexity to bits per byte: converter for llama.cpp"
DESC = ("Convert a llama.cpp perplexity or per-token loss to bits per byte so models with different tokenizers compare. "
        "Calculator, exact script, measured checks.")
assert len(TITLE) <= 60, len(TITLE)
assert 150 <= len(DESC) <= 160, len(DESC)
H1 = "Perplexity to bits per byte: comparing models that use different tokenizers (llama.cpp, lm-eval)"

ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "TechArticle", "headline": H1, "description": DESC, "url": URL, "datePublished": published, "dateModified": today, "inLanguage": "en",
     "author": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"},
     "publisher": {"@type": "Organization", "name": "Erimaki Kobo", "url": "https://erimaki-kobo.github.io/"}, "mainEntityOfPage": URL},
    {"@type": "WebApplication", "name": "Perplexity to bits per byte converter", "url": URL + "#tool", "applicationCategory": "DeveloperApplication",
     "operatingSystem": "Any (runs in the browser)", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
     "description": "Enter a perplexity or a per-token loss and the token and byte counts to get nats per token, bits per token, bits per byte and byte perplexity."},
    {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in FAQ]},
    {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Answers for LLM inference engineers", "item": "https://erimaki-kobo.github.io/en/"},
        {"@type": "ListItem", "position": 2, "name": "Perplexity to bits per byte", "item": URL}]}]}

V = {
    "TITLE": TITLE, "DESC": DESC, "URL": URL, "H1": H1, "LD": json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"),
    "TAG": TAG, "COMMIT": R["llama_cpp_commit"][:9], "PUBLISHED": published, "TODAY": today,
    "BYTES": n0(B["bytes"]), "KB": "%d" % round(B["bytes"] / 1000),
    "A_PPL": f(a["ppl_llama"], 1), "B_PPL": f(b["ppl_llama"], 1), "C_PPL": f(c["ppl_llama"], 1), "SPREAD": "%d" % round(spread),
    "A_BPB": f(a["bits_per_byte"], 2), "B_BPB": f(b["bits_per_byte"], 2), "C_BPB": f(c["bits_per_byte"], 2),
    "SHARE_MIN": pct(min(shares)), "SHARE_MAX": pct(max(shares)), "REL": "%.0e" % rel if rel >= 1e-6 else "1e-06",
    "RELPCT": "%.4f%%" % (100 * rel),
    "EX_PPL": f(EX["ppl"]), "EX_TOK": n0(EX["tokens"]), "EX_BYTES": n0(EX["bytes"]), "EX_BPB": f(EX["bpb"]),
    "EX_NATS": f(b["nats_per_token"], 5), "EX_BITS": f(b["bits_per_token"], 5), "EX_TOTAL": n0(round(b["nats_per_token"] * b["tokens_scored"] / LN2)),
    "RUNS_TABLE": RUNS_TABLE, "TOY_TABLE": TOY_TABLE, "TOK_TABLE": TOK_TABLE, "COMP_TABLE": COMP_TABLE, "PILE_TABLE": PILE_TABLE, "PILE_HEAD": PILE_HEAD,
    "WHATIF_TABLE": WHATIF_TABLE, "FAQ_HTML": FAQ_HTML,
    "MAX_SHORT": pct(max_short, 2), "P_ERR": spct(p_err, 1), "P_SHARE": pct(P["share_of_text_scored"]), "P_EXACT": f(P["bits_per_byte"], 3), "P_SHORT": f(P["bits_per_byte_whole_file_shortcut"], 3),
    "ESC_MIN": str(min(esc_diff.values())), "ESC_MAX": str(max(esc_diff.values())),
    "O200K": f(o200k, 3), "CL100K": f(cl100k, 3), "GPT2_BPT": f(TK["gpt-2"]["bytes_per_token"], 2), "L3_BPT": f(TK["llama-bpe"]["bytes_per_token"], 2),
    "GPT2_TOK": n0(TK["gpt-2"]["tokens"]), "L3_TOK": n0(TK["llama-bpe"]["tokens"]),
    "GZ": f(gz, 2), "BEST_COMP": best_comp[0], "BEST_COMP_BPB": f(best_comp[1]["bits_per_byte"], 2),
    "TOY_MIN": f(min(r["bits_per_byte"] for r in R["runs"]), 2), "TOY_MAX": f(max(r["bits_per_byte"] for r in R["runs"]), 2),
    "A128": f(runs[("gpt-2", 128)]["ppl_llama"], 1), "A1024": f(runs[("gpt-2", 1024)]["ppl_llama"], 1),
    "T1_PPL": f(t1[-1][1]), "T1_NATS": "%.6f" % t1[-1][2], "T1_SE": "%.6f" % t1[-1][3],
    "W08": f(0.8 / LN2 / o200k, 2), "PILE_DAVINCI_GH": "%.4f" % PILE["Github"][-1],
    "PRESETS": json.dumps(PRESETS), "EXJS": json.dumps(EX),
}

T = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "template.html"), encoding="utf-8").read()
out = re.sub(r"\{\{([A-Z0-9_]+)\}\}", lambda m: V[m.group(1)], T)
assert "{{" not in out
assert out.count("<h1") == 1
assert not re.search(r"[぀-ヿ㐀-鿿＀-￯]", out)
os.makedirs(page_dir, exist_ok=True)
open(os.path.join(page_dir, "index.html"), "w", encoding="utf-8").write(out)
print("wrote", os.path.join(page_dir, "index.html"), len(out.encode()), "bytes; title", len(TITLE), "desc", len(DESC))
