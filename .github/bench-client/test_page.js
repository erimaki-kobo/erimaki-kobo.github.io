// node test_page.js <page dir>
// Runs the page's script with a stub DOM, renders every client x concurrency and the
// "check your own numbers" form, and compares what the page prints with data.json.
const fs = require("fs"), path = require("path");
const dir = process.argv[2];
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");
const script = html.slice(html.lastIndexOf("<script>") + 8, html.lastIndexOf("</script>"));
const data = JSON.parse(fs.readFileSync(path.join(dir, "data.json"), "utf8"));
const els = {};
function el(id) {
  return els[id] || (els[id] = {id, value: "", innerHTML: "", options: [], handlers: {},
    addEventListener(ev, f) { this.handlers[ev] = f; }, appendChild(o) { this.options.push(o); }});
}
global.document = {getElementById: el, createElement: () => ({value: "", textContent: ""})};
global.window = global;
el("y-ttft").value = "87"; el("y-conc").value = "256"; el("s-ttft").value = "50.4"; el("s-inf").value = "243";
eval(script);
let fail = 0, n = 0;
function check(name, cond) { if (!cond) { fail++; console.log("FAIL", name); } }
function fmt(x) { return Math.abs(x) >= 1000 ? (x / 1000).toFixed(1) + " s" : (Math.abs(x) >= 20 ? x.toFixed(0) : x.toFixed(1)) + " ms"; }
check("client options", el("cl").options.length === Object.keys(D).length);
check("level options", el("cc").options.length === LEVELS.length);
for (const r of data.rows) {
  el("cl").value = r.client; el("cc").value = String(r.concurrency); el("cl").handlers.change();
  const out = el("out").innerHTML; n++;
  check(r.client + " " + r.concurrency + " added", out.includes("+" + fmt(r.added_ttft_p50) + " median"));
  check(r.client + " " + r.concurrency + " achieved", out.includes(Math.round(r.achieved * 100) + "% of " + r.concurrency));
  const ok = r.added_ttft_p50 <= 5 && r.achieved >= 0.95;
  check(r.client + " " + r.concurrency + " verdict", ok === out.includes("keeps up"));
  check(r.client + " " + r.concurrency + " disturbed note", r.server_disturbed === out.includes("fell behind"));
}
// keeps-up level in the page data agrees with aggregate.py's limits
for (const [c, lim] of Object.entries(data.limits)) {
  let keep = null;
  for (const lv of LEVELS) { const v = D[c][String(lv)]; if (v[2] <= 5 && v[4] >= 0.95) keep = lv; else break; }
  check(c + " keeps_up_to " + lim.keeps_up_to + " vs " + keep, keep === lim.keeps_up_to);
}
// the form: 87 vs 50.4 ms, 243 of 256 in flight
el("y-ttft").handlers.input();
let o = el("out2").innerHTML;
check("form added", o.includes("+37 ms") && o.includes("95%"));
check("form verdict warn", o.includes("p-warn"));
el("y-ttft").value = "51"; el("s-inf").value = "255"; el("y-ttft").handlers.input();
check("form keeps up", el("out2").innerHTML.includes("keeps up"));
el("s-inf").value = "100"; el("y-ttft").handlers.input();
check("form under-delivers", el("out2").innerHTML.includes("under-delivers"));
el("y-conc").value = "abc"; el("y-ttft").handlers.input();
check("form bad input", el("out2").innerHTML.includes("Enter four"));
el("y-conc").value = "0"; el("y-ttft").handlers.input();
check("form zero", el("out2").innerHTML.includes("Enter four"));
// burst table and detail table rows present in the HTML
check("burst table", /id='t-burst'/.test(html) && /id='t-detail'/.test(html));
console.log("rendered", n, "cells;", fail ? fail + " failures" : "0 failures");
process.exit(fail ? 1 : 0);
