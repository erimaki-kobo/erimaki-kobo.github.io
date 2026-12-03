// node test_page.js <page dir> <results.json>
// Runs the page's calculator with a stub DOM and checks it against the measured runs and hand-computed values.
const fs = require("fs"), path = require("path");
const dir = process.argv[2], R = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");
const script = html.slice(html.lastIndexOf("<script>") + 8, html.lastIndexOf("</script>"));
const els = {};
function el(id) {
  return els[id] || (els[id] = {id, value: "", innerHTML: "", style: {}, h: {}, kids: [],
    addEventListener(ev, f) { this.h[ev] = f; }, appendChild(c) { this.kids.push(c); }});
}
global.document = {getElementById: el, createElement: () => ({value: "", textContent: ""})};
global.window = global;
const M = {exports: {}};
new Function("module", "document", script)(M, global.document);
const {convert, llamaCounts, num, PRESETS, EX} = M.exports;
let fail = 0, n = 0;
function check(name, cond) { n++; if (!cond) { fail++; console.log("FAIL", name); } }
const close = (a, b, tol) => Math.abs(a - b) <= (tol || 1e-9) * Math.max(1, Math.abs(b));

// 1. hand-computed values (independent of the page): PPL 8 over 1000 tokens / 3000 bytes = 3 bits/token, 1 bit/byte
let r = convert({unit: "ppl", value: 8, size: "counts", tokens: 1000, bytes: 3000});
check("ppl 8", r.ok && close(r.bits_token, 3) && close(r.bpb, 1) && close(r.byte_ppl, 2) && close(r.nats, 3 * Math.LN2) && close(r.ratio, 0.125));
r = convert({unit: "bits", value: 3, size: "counts", tokens: 1000, bytes: 3000}); check("bits 3", close(r.ppl, 8) && close(r.bpb, 1));
r = convert({unit: "nats", value: Math.LN2, size: "bpt", bpt: 4}); check("nats ln2 at 4 bytes/token", close(r.bpb, 0.25) && close(r.ppl, 2));
r = convert({unit: "log10", value: 1, size: "bpt", bpt: 1}); check("log10 1", close(r.ppl, 10) && close(r.bpb, Math.log2(10)));
// 2. every measured run: exact counts reproduce ppl2bpb.py, and the llama mode reproduces the chunk and token counts
for (const x of R.runs.concat([])) {
  r = convert({unit: "ppl", value: x.ppl_llama, size: "counts", tokens: x.tokens_scored, bytes: x.bytes_covered});
  check("exact " + x.model + x.n_ctx, close(r.bpb, x.bits_per_byte, 1e-12) && close(r.nats, x.nats_per_token, 1e-12));
  const k = llamaCounts(x.tokens_in_text, x.n_ctx, -1);
  check("counts " + x.model + x.n_ctx, k.n_chunk === x.n_chunk && k.scored === x.tokens_scored && k.enough);
  r = convert({unit: "ppl", value: x.ppl_llama, size: "llama", total_tokens: x.tokens_in_text, file_bytes: x.file_bytes, n_ctx: x.n_ctx, chunks: NaN});
  check("llama est " + x.model + x.n_ctx, r.tokens === x.tokens_scored && Math.abs(r.bpb / x.bits_per_byte - 1) < 0.01);
}
const P = R.partial_run;
check("partial run counts", llamaCounts(R.runs.find(x => x.model === "llama-spm").tokens_in_text, 256, 40).scored === P.tokens_scored);
// 3. the what-if table in the HTML matches the calculator
const o200k = PRESETS[0].bpt;
check("preset 0 is o200k", /o200k_base/.test(PRESETS[0].label) && close(o200k, R.baselines.tokenizers.o200k_base.bytes_per_token, 1e-6));
for (const v of [0.99, 0.91, 0.80, 0.76]) for (const u of ["nats", "bits", "log10"]) {
  r = convert({unit: u, value: v, size: "bpt", bpt: R.baselines.tokenizers.o200k_base.bytes_per_token});
  check("what-if " + v + u + " in page", html.includes(">" + r.bpb.toFixed(3) + "<"));
}
// 4. errors and partial input
check("ppl < 1 rejected", !convert({unit: "ppl", value: 0.8, size: "bpt", bpt: 4}).ok);
check("negative loss rejected", !convert({unit: "nats", value: -1, size: "bpt", bpt: 4}).ok);
check("empty value", !convert({unit: "ppl", value: NaN, size: "counts"}).ok);
check("too few tokens", !!convert({unit: "ppl", value: 5, size: "llama", total_tokens: 1000, file_bytes: 4000, n_ctx: 512, chunks: NaN}).partial);
check("num parsing", num("1,234") === 1234 && num(" 3.5 ") === 3.5 && isNaN(num("abc")) && isNaN(num("")) && num("1e3") === 1000);
// 5. every combination of unit x size x a grid of inputs renders through the DOM without throwing
let rendered = 0;
const vals = ["", "abc", "0", "0.8", "1", "33.6", "1e9", "-2"], cnt = ["", "0", "1000", "234552", "x"], ctxs = ["", "0", "1", "128", "512", "513"];
for (const u of ["ppl", "nats", "bits", "log10"]) for (const sz of ["counts", "llama", "bpt"]) for (const v of vals) for (const c of cnt) for (const cx of ctxs) for (const ch of ["", "0", "40"]) {
  el("unit").value = u; el("size").value = sz; el("val").value = v; el("tok").value = c; el("byt").value = c === "1000" ? "4000" : c;
  el("ttok").value = c; el("fbyt").value = c === "" ? "" : "807325"; el("nctx").value = cx; el("chunks").value = ch; el("bpt").value = c === "x" ? "" : "4.365";
  try { el("val").h.input(); rendered++; if (!el("out").innerHTML || /NaN|undefined|Infinity/.test(el("out").innerHTML)) { fail++; console.log("FAIL render content", u, sz, v, c, cx, ch, el("out").innerHTML.slice(0, 200)); } }
  catch (e) { fail++; console.log("FAIL throw", u, sz, v, c, cx, ch, e.message); }
}
// 6. the example buttons
el("ex1").h.click(); check("example 1 shows the page's number", el("out").innerHTML.includes(EX.bpb.toFixed(4)));
el("ex2").h.click(); check("example 2", el("out").innerHTML.includes((0.8 / Math.LN2 / o200k).toFixed(4)));
console.log(n + " checks, " + rendered + " renders; " + (fail ? fail + " FAILURES" : "0 failures"));
process.exit(fail ? 1 : 0);
