// Compare the page's verdict for whole files with what every release did.
// usage: node e2e_check.js <page.js> <data.json> <files dir> <loaded dir> <summary.json>
const fs = require("fs"), path = require("path");
const [pagejs, dataPath, dir, loadedDir, outPath] = process.argv.slice(2);
const data = JSON.parse(fs.readFileSync(dataPath, "utf8")); data.examples = {};
const tk = require("./harness.js")(fs.readFileSync(pagejs, "utf8"), data);
const V = tk.V;
const files = fs.readdirSync(dir).filter((f) => f.endsWith(".json") && !f.endsWith(".truth.json")).map((f) => f.slice(0, -5)).sort();
const loaded = {};
for (const v of V) loaded[v] = JSON.parse(fs.readFileSync(path.join(loadedDir, v + ".json"), "utf8"));
const sum = {files: files.length, loads: 0, state_mismatch: 0, message_mismatch: 0, messages_checked: 0, messages_unpredicted: 0, ok_loads: 0, ok_same_ids: 0, warn_loads: 0, warn_same_ids: 0, untested_components: 0, per_file: {}};
const problems = [];
for (const name of files) {
  const text = fs.readFileSync(path.join(dir, name + ".json"), "utf8");
  const truth = JSON.parse(fs.readFileSync(path.join(dir, name.split("@")[0] + ".truth.json"), "utf8"));
  const a = tk.analyze(text);
  if (a.error) throw new Error(name + ": " + a.error);
  sum.untested_components += a.untested.length;
  const row = {ok: [], warn: [], bad: []};
  V.forEach((v, n) => {
    const act = loaded[v][name], p = a.per[n];
    sum.loads++;
    row[p.s === "untested" ? "bad" : p.s].push(v);
    if (p.s === "untested") { sum.state_mismatch++; problems.push([name, v, "untested component"]); return; }
    if (!p.first && p.s === "bad") { if (act.error) { sum.state_mismatch++; problems.push([name, v, "state", "loads wrongly", act.error]); } else sum.wrong_type_loads = (sum.wrong_type_loads || 0) + 1; return; }
    if ((p.s === "bad") !== !!act.error) { sum.state_mismatch++; problems.push([name, v, "state", p.s, act.error || "loaded"]); return; }
    if (act.error) {
      const msg = tk.message(p.first, a.scan);
      if (n < V.indexOf("0.9.0") || !msg || /…/.test(msg)) { sum.messages_unpredicted++; return; }
      sum.messages_checked++;
      if (msg !== act.error) { sum.message_mismatch++; problems.push([name, v, "message", msg, act.error]); }
      return;
    }
    const same = JSON.stringify(act.ids) === JSON.stringify(truth.ids);
    if (p.s === "ok") { sum.ok_loads++; if (same) sum.ok_same_ids++; else problems.push([name, v, "ids differ in a release the page calls ok"]); }
    else { sum.warn_loads++; if (same) sum.warn_same_ids++; }
  });
  sum.per_file[name] = {made_by: truth.made_by, ok: tk.rangeText(tk.ranges(V.map((v) => row.ok.includes(v)))), warn: tk.rangeText(tk.ranges(V.map((v) => row.warn.includes(v)))), bad: tk.rangeText(tk.ranges(V.map((v) => row.bad.includes(v))))};
}
fs.writeFileSync(outPath, JSON.stringify(sum, null, 1));
for (const p of problems.slice(0, 40)) console.log("PROBLEM", JSON.stringify(p));
console.log(JSON.stringify(sum, null, 1));
process.exit(sum.state_mismatch || sum.message_mismatch ? 1 : 0);
