// node test_page.js <page dir> <expected.json from validate.py>
// Runs the page's script with a stub DOM: the lookup must agree with the source of every sampled tag,
// known inputs must give known answers, and every architecture x build must render without throwing.
const fs = require("fs"), path = require("path");
const dir = process.argv[2], expected = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");
const script = html.slice(html.lastIndexOf("<script>") + 8, html.lastIndexOf("</script>"));
const els = {};
function el(id) { return els[id] || (els[id] = {id, value: "", innerHTML: "", rows: [], addEventListener(ev, f) { this.f = f; }}); }
global.document = {getElementById: el};
global.window = global;
eval(script);
const T = window.__smTensor;
let fail = 0;
function check(name, cond) { if (!cond) { fail++; console.log("FAIL", name); } else console.log("ok  ", name); }
function ask(q, b) { el("q").value = q; el("b").value = b || ""; T.run(); return el("res").innerHTML; }

let bad = 0;
for (const [tag, name, got] of expected) {
  const a = T.parseArch(name);
  const st = a ? T.statusAt(a, parseInt(tag.slice(1), 10)).k : "missing";
  if (st !== got) { bad++; if (bad < 10) console.log("MISMATCH", tag, name, "page:", st, "source:", got); }
}
check("statusAt agrees with the source for " + expected.length + " (tag, architecture) pairs", bad === 0);

let r = ask("LLAMA_SPLIT_MODE_TENSOR not implemented for architecture 'deepseek2'", "b12000");
check("deepseek2 b12000 refused, no enabling build", /b12000 refuses deepseek2/.test(r) && /No build up to b12997 accepts it/.test(r));
r = ask("llama_model_load: error loading model: LLAMA_SPLIT_MODE_TENSOR not implemented for architecture 'lfm2'", "10548");
check("lfm2 b10548 refused, accepted from b10549", /b10548 refuses lfm2/.test(r) && /accepted from b10549/.test(r));
r = ask("lfm2", "b10549"); check("lfm2 b10549 accepted", /b10549 accepts lfm2/.test(r));
r = ask("qwen4exp", "b10736"); check("qwen4exp b10736 accepted, refused later", /b10736 accepts qwen4exp/.test(r) && /refuse it from b10737/.test(r));
r = ask("qwen4exp", "b11000"); check("qwen4exp b11000 refused, accepted from b11313", /b11000 refuses qwen4exp/.test(r) && /accepted from b11313/.test(r));
r = ask("qwen4exp", "b11313"); check("qwen4exp b11313 accepted", /b11313 accepts qwen4exp/.test(r));
r = ask("laguna", "b11912"); check("laguna b11912 refused", /b11912 refuses laguna/.test(r));
r = ask("laguna", "b11911"); check("laguna b11911 accepted", /b11911 accepts laguna/.test(r));
r = ask("deepseek2", "b9500"); check("deepseek2 b9500: listed but silent", /does not print the error/.test(r) && /b9019 to b9975/.test(r));
r = ask("deepseek2", "b9976"); check("deepseek2 b9976: error printed again", /b9976 refuses deepseek2/.test(r));
r = ask("deepseek2", "b9018"); check("deepseek2 b9018: error printed", /b9018 refuses deepseek2/.test(r));
r = ask("qwen35moe", "b9500"); check("qwen35moe b9500 accepted (silent window does not matter)", /b9500 accepts qwen35moe/.test(r));
r = ask("qwen35", "b8700"); check("b8700 has no -sm tensor", /has no -sm tensor/.test(r));
r = ask("kimi-k3", "b10000"); check("kimi-k3 unknown to b10000, added b10448", /does not know this architecture/.test(r) && /b10448/.test(r));
r = ask("general.architecture str = bloom", ""); check("bloom refused now, history shown", /Refused in b12997/.test(r) && /from b12818/.test(r));
r = ask("gemma4", ""); check("gemma4 accepted now", /Accepted in b12997/.test(r));
r = ask("LLAMA_SPLIT_MODE_TENSOR not implemented for architecture 'apertus'", "b12898"); check("apertus b12898 refused (2026-12-05)", /b12898 refuses apertus/.test(r));
r = ask("apertus", "b12897"); check("apertus b12897 accepted", /b12897 accepts apertus/.test(r));
r = ask("common_fit_params: failed to fit params to free device memory: llama_params_fit is not implemented for SPLIT_MODE_TENSOR, abort", "b12000");
check("fit message recognised as a warning", /warning, in the source from b8738/.test(r) && /contains it/.test(r));
r = ask("simultaneous use of SPLIT_MODE_TENSOR and KV cache quantization not implemented", "b9455");
check("kv quant message: not in b9455", /up to, not including, b9455/.test(r) && /does not contain this text/.test(r));
r = ask("simultaneous use of SPLIT_MODE_TENSOR and KV cache quantization not implemented", "b9453");
check("kv quant message: in b9453", /Your build b9453 contains it/.test(r));
r = ask("ggml-backend-meta.cpp:1156: multi buffers are not supported by the meta backend", "");
check("multi buffer message", /abort, in the source from b9877/.test(r));
r = ask("hello world", ""); check("unknown input gives a hint, no result", r === "" && /No architecture name/.test(el("status").innerHTML));
r = ask("", ""); check("empty input", r === "");

let nrun = 0;
for (const a of T.data.archs) for (const b of ["", "8000", "b8738", "9019", "9500", "9975", "9976", "b10604", "12860", "99999", "abc"]) {
  const out = ask(a.name, b); nrun++;
  if (!/class="verdict/.test(out)) { fail++; console.log("FAIL render", a.name, b); }
}
for (const m of T.data.msgs) for (const b of ["", "8738", "9455", "12860"]) {
  const out = ask(m.text, b); nrun++;
  if (!/class="verdict/.test(out)) { fail++; console.log("FAIL render msg", m.id, b); }
}
console.log("rendered", nrun, "inputs;", fail ? fail + " failures" : "0 failures");
process.exit(fail ? 1 : 0);
