// Apply the page's repairs to the trained files. usage: node e2e_convert.js <page.js> <data.json> <files dir>
const fs = require("fs"), path = require("path");
const [pagejs, dataPath, dir] = process.argv.slice(2);
const data = JSON.parse(fs.readFileSync(dataPath, "utf8")); data.examples = {};
const tk = require("./harness.js")(fs.readFileSync(pagejs, "utf8"), data);
function conv(name, tag, fn) {
  const obj = JSON.parse(fs.readFileSync(path.join(dir, name + ".json"), "utf8"));
  const r = fn(obj);
  if (r === null || r === 0 || (r && r.error)) throw new Error(name + " " + tag + ": " + JSON.stringify(r));
  fs.writeFileSync(path.join(dir, name + "@" + tag + ".json"), JSON.stringify(obj, null, 2));
  console.log(name + "@" + tag, JSON.stringify(r));
}
conv("bytelevel-bpe", "strings", tk.mergesToStrings);
conv("split-ignore-merges-bpe", "strings", tk.mergesToStrings);
conv("space-token-small", "pairs", tk.mergesToPairs);
// the trained file has merges that split two ways: the repair must refuse it
const amb = tk.mergesToPairs(JSON.parse(fs.readFileSync(path.join(dir, "space-tokens-bpe.json"), "utf8")));
if (!amb.error || !/in 2 ways/.test(amb.error)) throw new Error("expected a refusal: " + JSON.stringify(amb));
console.log("space-tokens-bpe: refused,", amb.error);
conv("legacy-metaspace-unigram", "metaspace", tk.fixMetaspace);
