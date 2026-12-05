// Usage: node .github/structured-output/test_checker.js
// Compares the page's checker (autoPick for v0.34.0, Hugging Face tokenizer) with the backend vLLM 0.34.0's
// own validation code resolved for the same schemas (checker_vs_vllm_0.34.0.json, recorded on CPU).
const fs = require("fs"), path = require("path");
const root = path.join(__dirname, "..", "..");
const html = fs.readFileSync(path.join(root, "en/vllm-structured-output-backend-cost/index.html"), "utf8");
const m = html.match(/<script>(\/\/ Port of vLLM[\s\S]*?)if \(typeof module/);
const SO = new Function(m[1] + "; return SO;")();
const d = JSON.parse(fs.readFileSync(path.join(__dirname, "checker_vs_vllm_0.34.0.json"), "utf8"));
let fail = 0;
for (const [k, s] of Object.entries(d.cases)) {
  const js = SO.autoPick(s, "v0.34.0", "hf").backend, py = d.vllm[k];
  if (js === py) continue;
  if (d.known_differences[k]) { console.log("known", k, "checker=" + js, "vllm=" + py, "-", d.known_differences[k]); continue; }
  fail++; console.log("FAIL", k, "checker=" + js, "vllm=" + py);
}
console.log(Object.keys(d.cases).length + " schemas, " + fail + " unexpected differences");
process.exit(fail ? 1 : 0);
