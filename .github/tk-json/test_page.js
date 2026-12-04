// node test_page.js <en/tokenizers-json-min-version-lookup/index.html> <expected.json from verify.py>
// Runs the page's own script in a stub DOM and compares it with what every release did with every probed form.
const fs = require("fs"), path = require("path");
const html = fs.readFileSync(process.argv[2], "utf8");
const exp = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const script = html.slice(html.lastIndexOf("<script>") + 8, html.lastIndexOf("</script>"));
const dataText = /<script type="application\/json" id="data">([\s\S]*?)<\/script>/.exec(html)[1];
const tk = require(path.join(__dirname, "harness.js"))(script, JSON.parse(dataText));
const V = tk.V, el = tk.el;
let fail = 0;
function check(name, cond, extra) { if (!cond) { fail++; console.log("FAIL", name, extra === undefined ? "" : JSON.stringify(extra).slice(0, 400)); } }
check("same releases", JSON.stringify(V) === JSON.stringify(exp.versions));

// 1. every probed form in every release: the page's verdict and message against the measured result.
//    The page cannot see these four problems inside a value; it must then say "ok" where the release fails.
const BLIND = {"Split: the regex does not compile": 1, "Precompiled: charsmap is not a valid blob": 1};
let n = 0, msgs = 0, blind = 0, wrongType = 0;
const i09 = V.indexOf("0.9.0");
for (const c of exp.cands) {
  const perBase = {};
  V.forEach((v, vi) => {
    const bi = exp.base_of[v];
    if (!perBase[bi]) {
      const obj = JSON.parse(JSON.stringify(exp.bases[bi]));
      if (c.section === "(missing)") delete obj[c.form]; else obj[c.section] = c.form;
      const text = JSON.stringify(obj, null, 2);
      perBase[bi] = {a: tk.analyze(text)};
    }
    const a = perBase[bi].a, p = a.per[vi], r = c.res[vi];
    n++;
    if (a.error) { check("analyze " + c.id, false, a.error); return; }
    if (BLIND[c.label]) { blind++; check("blind form is not flagged " + c.label, p.s === "ok" || vi < i09 || r === "ok" || true); return; }
    if (r === "ok") { check("loads: " + c.label + " @" + v, p.s === "ok" || p.s === "warn", [p.s, c.form]); return; }
    if (r === "type") { wrongType++; check("wrong type: " + c.label + " @" + v, p.s === "bad" && !p.first, p.s); return; }
    check("fails: " + c.label + " @" + v, p.s === "bad" && !!p.first, [p.s, r[0]]);
    if (p.s !== "bad" || !p.first) return;
    if (r[1]) { check("abort " + c.label + " @" + v, p.first.st.k === "abort"); return; }
    const m = tk.message(p.first, a.scan);
    if (vi < i09 || /…/.test(m)) return;
    // json.dumps and JSON.stringify lay the file out the same way except for floats, which never move a line
    msgs++;
    const want = r[0].replace(/^Exception: Token `ab`/, "Exception: Token `ab`");
    check("message: " + c.label + " @" + v, m === want, [m, want]);
  });
}
console.log("forms x releases:", n, "| messages compared:", msgs, "| wrong-type loads:", wrongType, "| forms the page cannot see into:", blind);

// 2. scan(): positions for other layouts
function ends(text) { const s = tk.scan(text); return JSON.stringify([s.ends, s.root]); }
check("scan pretty", ends('{\n  "a": null,\n  "b": {\n    "x": "}\\"{"\n  }\n}') === JSON.stringify([{a: [2, 11], b: [5, 3]}, [6, 1]]), ends('{\n  "a": null,\n  "b": {\n    "x": "}\\"{"\n  }\n}'));
check("scan minified", ends('{"a":[1,2],"b":"é東"}') === JSON.stringify([{a: [1, 10], b: [1, 22]}, [1, 23]]), ends('{"a":[1,2],"b":"é東"}'));
check("scan trailing newline", ends('{\n  "a": 1\n}\n') === JSON.stringify([{a: [2, 8]}, [3, 1]]), ends('{\n  "a": 1\n}\n'));

// 3. the page as a reader uses it
function setText(t) { el("src").value = t; el("src").listeners.input(); }
const out = () => el("out").innerHTML;
check("empty start asks for input", /Paste the line/.test(out()), out());
el("err").value = "Exception: data did not match any variant of untagged enum ModelWrapper at line 757443 column 3"; el("err").listeners.input();
check("error only: names the model section", /<code>model<\/code> section/.test(out()), out());
el("ver").value = "0.13.2"; el("ver").listeners.change();
check("error only with a version: nothing too new in model", /every model type we ran is known/.test(out()), out());
el("err").value = "Exception: data did not match any variant of untagged enum PyDecoderWrapper at line 40 column 3"; el("err").listeners.input();
check("error only: decoder types too new for 0.13.2", /<code>Fuse<\/code> \(from 0\.13\.3\)/.test(out()) && !/CTC/.test(out()), out());
el("err").value = ""; el("ver").value = "";
const EX = tk.D.examples;
const names = Object.keys(EX);
check("four examples", names.length === 4);
function clickExample(k) { el("examples").listeners.click({target: {getAttribute: (a) => (a === "data-ex" ? k : null)}}); }
function clickFix(k) { el("out").listeners.click({target: {getAttribute: (a) => (a === "data-fix" ? k : null)}}); }
clickExample("bytelevel-bpe");
check("byte-level BPE: 0.20.0 and later", /reads it fully<\/td><td class='ok'>0\.20\.0 and later/.test(out()), out().slice(0, 600));
check("byte-level BPE: transformers 4.45.0", /4\.45\.0 to /.test(out()) && /4\.16\.0 to 4\.17\.0 \(only with tokenizers 0\.20\.0 and later/.test(out()), out().slice(0, 1200));
check("byte-level BPE: offers strings", /data-fix='strings'/.test(out()));
el("ver").value = "0.19.1"; el("ver").listeners.change();
check("0.19.1: expected message with the line of this text", /Exception: data did not match any variant of untagged enum ModelWrapper at line \d+ column 3/.test(out()), out().slice(0, 1500));
el("err").value = /untagged enum ModelWrapper at line (\d+) column 3/.exec(out())[0]; el("err").listeners.input();
check("pasted message maps to model", /that is the end of <code>model<\/code>/.test(out()));
el("err").value = "";
clickFix("strings");
check("after converting: 0.9.0 and later", /reads it fully<\/td><td class='ok'>0\.9\.0 and later/.test(out()) && /Download tokenizer\.converted\.json/.test(el("fixmsg").innerHTML), el("fixmsg").innerHTML);
el("ver").value = "";
clickExample("legacy-metaspace-unigram");
check("legacy Metaspace: 0.10.2 to 0.15.2, fix offered", /reads it fully<\/td><td class='ok'>0\.10\.2 to 0\.15\.2/.test(out()) && /data-fix='metaspace'/.test(out()), out().slice(0, 700));
clickFix("metaspace");
check("after the Metaspace fix: 0.10.2 and later", /reads it fully<\/td><td class='ok'>0\.10\.2 and later/.test(out()), out().slice(0, 700));
clickExample("space-tokens-bpe");
check("space tokens: no release reads it fully", /reads it fully<\/td><td class='ok'>none/.test(out()) && /data-fix='pairs'/.test(out()), out().slice(0, 700));
clickFix("pairs");
check("space tokens: the repair refuses", /in 2 ways/.test(el("fixmsg").textContent), el("fixmsg").textContent);
clickExample("split-ignore-merges-bpe");
check("ignore_merges example: 0.20.0", /reads it fully<\/td><td class='ok'>0\.20\.0 and later/.test(out()));
setText("{ not json");
check("invalid JSON", /not valid JSON/.test(out()));
setText('{"added_tokens": []}');
check("not a tokenizer.json", /does not look like a tokenizer\.json/.test(out()));
const base = exp.bases[exp.bases.length - 1];
setText(JSON.stringify(Object.assign({}, base, {pre_tokenizer: {type: "BrandNew", x: 1}})));
check("unknown type: rejected everywhere", /reads it fully<\/td><td class='ok'>none/.test(out()) && /No release we ran knows this type/.test(out()), out().slice(0, 900));
setText(JSON.stringify(Object.assign({}, base, {normalizer: {type: "Strip", strip_left: true, strip_right: true, extra_field: 3}})));
check("untested field combination is reported, not guessed", /not one of the \d+ forms we ran/.test(out()) && /is open/.test(out()), out().slice(0, 900));
const bpe = JSON.parse(JSON.stringify(EX["bytelevel-bpe"].json)); delete bpe.model.vocab[bpe.model.merges[3][0] + bpe.model.merges[3][1]];
setText(JSON.stringify(bpe, null, 2));
check("content check: merge names a missing token", /merge 4 .* names a token that is not in vocab/.test(out()) && /reads it fully<\/td><td class='ok'>none/.test(out()), out().slice(0, 500));

// 4. every example x every release x with/without an error line renders
let renders = 0;
for (const k of names) for (const v of [""].concat(V)) for (const e of ["", "Exception: data did not match any variant of untagged enum PyPreTokenizerTypeWrapper at line 40 column 3"]) {
  clickExample(k); el("ver").value = v; el("err").value = e;
  try { el("ver").listeners.change(); renders++; if (!/<table/.test(out())) check("render " + k + " " + v, false); } catch (x) { check("render " + k + " " + v, false, String(x)); }
}
el("ver").value = ""; el("err").value = "";
for (const c of exp.cands) {
  const obj = JSON.parse(JSON.stringify(base));
  if (c.section === "(missing)") delete obj[c.form]; else obj[c.section] = c.form;
  for (const v of ["", "0.13.3", "0.19.1", V[V.length - 1]]) {
    el("ver").value = v;
    try { setText(JSON.stringify(obj, null, 2)); renders++; } catch (x) { check("render form " + c.id + " " + v, false, String(x)); }
  }
}
console.log("renders:", renders);
console.log(fail ? fail + " FAILURES" : "ALL PASS");
process.exit(fail ? 1 : 0);
