// node .github/py-wheels/test_page.js en/python-version-ml-wheel-lookup
// Runs the page's script with a stub DOM and checks the lookup against measured answers.
const fs = require("fs"), path = require("path");
const dir = process.argv[2];
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");
const script = html.slice(html.lastIndexOf("<script>") + 8, html.lastIndexOf("</script>"));
const els = {};
function el(id) { return els[id] || (els[id] = {id, value: "", innerHTML: "", addEventListener(ev, f) { this.f = f; }}); }
global.document = {getElementById: el};
global.window = global;
global.fetch = (u) => Promise.resolve({json: () => JSON.parse(fs.readFileSync(path.join(dir, u), "utf8"))});
el("py").value = "3.15"; el("glibc").value = "35";
eval(script);
let fail = 0;
function check(name, cond) { if (!cond) { fail++; console.log("FAIL", name); } else console.log("ok  ", name); }
setTimeout(() => {
  const L = window.__wheelLookup.lookup;
  check("loaded", window.__wheelLookup.ready());
  const out = el("out").innerHTML;
  check("vllm 3.15 says pip fails", /fails building <code>numba<\/code>/.test(out) && /plain <code>pip install vllm<\/code> on 3.15 fails/.test(out));
  check("vllm 3.15 no pin suggestion", !/to install/.test(out));
  let r = L("vllm", "3.14", 35); check("vllm 3.14 newest 0.34.0", r.newest[0] === "0.34.0");
  r = L("torch", "3.15t", 28); check("torch 3.15t 2.15.0", r.newest[0] === "2.15.0");
  r = L("torch", "3.15t", 17); check("torch 3.15t glibc 2.17 none since 2.28 tag", !r.newest || r.newest[0] !== "2.15.0");
  r = L("orjson", "3.15", 35); check("orjson 3.15 glibc 2.35 not newest", r.newest === null || r.newest[0] !== "3.13.0");
  r = L("orjson", "3.15", 39); check("orjson 3.15 glibc 2.39 newest", r.newest[0] === "3.13.0");
  r = L("tensorflow", "3.15", 39); check("tensorflow 3.15 none", r.newest === null);
  r = L("tokenizers", "3.15t", 39); check("tokenizers 3.15t not newest", !r.newest || r.newest[0] !== "0.23.3");
  // an unmeasured package with no wheel for the newest release shows the pin and the caveat
  const Dx = JSON.parse(fs.readFileSync(path.join(dir, "data.json"))), Mx = JSON.parse(fs.readFileSync(path.join(dir, "measured.json")));
  let found = null;
  for (const p of Object.keys(Dx.pkgs)) { if (Mx.t[p]) continue; for (const y of Dx.pys) { const rr = L(p, y, 35); if (rr.newest && rr.newest !== rr.latest) { found = [p, y, rr.newest[0]]; break; } } if (found) break; }
  check("found an unmeasured package whose newest release lacks a wheel: " + found, !!found);
  el("pkg").value = found[0]; el("py").value = found[1]; el("glibc").value = "35"; el("pkg").f();
  check("pin + caveat", el("out").innerHTML.includes("==" + found[2] + "&quot;") && /checks the package's own wheels only/.test(el("out").innerHTML));
  // every package x python x glibc renders without throwing
  const D = JSON.parse(fs.readFileSync(path.join(dir, "data.json")));
  let n = 0;
  for (const p of Object.keys(D.pkgs)) for (const y of D.pys) for (const g of ["17", "28", "35", "39"]) {
    el("pkg").value = p; el("py").value = y; el("glibc").value = g; el("pkg").f(); n++;
    if (!/<table>/.test(el("out").innerHTML)) { fail++; console.log("FAIL render", p, y, g); }
  }
  console.log("rendered", n, "combinations;", fail ? fail + " failures" : "0 failures");
  process.exit(fail ? 1 : 0);
}, 50);
