// usage: node test_page.js <index.html> <expected.json from verify.py>
// Runs the page's own script in a stub DOM. (1) Every name in the data is looked up in the form its error has ("cannot import name 'n' from 'm'",
// "'C' object has no attribute 'n'") and the verdict is compared with verify.py's independent reading of the probe files; no lookup may throw.
// (2) Every Flask release as "flask==X". (3) Cases written by hand from the probe output and the projects' deprecation messages.
const fs = require("fs");
const html = fs.readFileSync(process.argv[2], "utf8"), EXP = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const data = html.match(/<script type="application\/json" id="data">([\s\S]*?)<\/script>/)[1];
const js = html.slice(html.lastIndexOf("<script>") + 8, html.lastIndexOf("</script>"));
const el = { data: { textContent: data }, q: { value: "" }, res: { innerHTML: "", setAttribute() {} }, go: { addEventListener(_, f) { el.go.f = f; } } };
global.document = { getElementById: id => el[id], querySelectorAll: () => [] };
global.location = { search: "" }; global.window = {};
eval(js);
const D = JSON.parse(data);
const text = q => { el.q.value = q; el.go.f(); return el.res.innerHTML.replace(/<[^>]+>/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " "); };
let fail = 0, n = 0;
const bad = (...a) => { if (++fail <= 15) console.log("FAIL", ...a); };
for (const id of Object.keys(EXP)) {
  const [d, k, name] = id.split("|"), [removed, first, latest] = EXP[id];
  const q = k.includes(":") ? `AttributeError: '${k.split(":")[1]}' object has no attribute '${name}'` : `ImportError: cannot import name '${name}' from '${k}' (/x/site-packages/y.py)`;
  let t; n++;
  try { t = text(q); } catch (e) { bad("throws", id, String(e)); continue; }
  const L = D.label[d], lab = (k.includes(":") ? k.split(":")[1] : k) + "." + name;
  const at = t.indexOf(" " + lab + " " + L), part = at < 0 ? "" : t.slice(at, at + 400);
  if (at < 0) { if (!k.includes(":")) bad("no section", id, t.slice(0, 200)); continue; }   // a class name shared by many classes: only the likeliest are shown
  if (removed) { if (!part.includes(`Removed in ${L} ${removed} `)) bad("removed", id, removed, part.slice(0, 200)); }
  else if (latest === true) { if (!part.includes("Not removed:") || (first !== D.rel[d][0][0] && !part.includes(`First in ${L} ${first} `))) bad("alive", id, first, part.slice(0, 200)); }
  if (!removed && part.includes("Removed in")) bad("false removal", id, part.slice(0, 200));
}
for (const r of D.rel.flask) {
  n++;
  const t = text("flask==" + r[0]);
  if (!t.includes("flask==" + r[0]) || !/Runs as installed|Pin: |No pin fixes/.test(t) || !t.includes("On Python 3.13")) bad("flask", r[0], t.slice(0, 200));
}
const cases = [
  ["ImportError: cannot import name 'url_quote' from 'werkzeug.urls' (/usr/lib/python3.11/site-packages/werkzeug/urls.py)",
   ["Removed in Werkzeug 3.0.0 (2023-09-30; last in 2.3.8)", "Use 'urllib.parse.quote' instead.", 'pip install "werkzeug<3.0.0"', "Flask 0.12 to 0.12.4, 1.0 to 1.0.4, 2.0.0 to 2.2.3 meet this error", "0.14 to 2.3.8 has it", "3.0.0 to 3.1.9 not there"]],
  ["ImportError: cannot import name 'escape' from 'jinja2'", ["Removed in Jinja2 3.1.0 (2022-03-24; last in 3.0.3)", "Import 'markupsafe.escape' instead.", "Flask 1.1.0 to 1.1.2 meet this error", 'pip install "jinja2<3.1.0"']],
  ["ImportError: cannot import name 'Markup' from 'jinja2'", ["Removed in Jinja2 3.1.0", "markupsafe.Markup", "Flask 0.12 to 1.0.4 meet this error"]],
  ["ImportError: cannot import name 'soft_unicode' from 'markupsafe'", ["Removed in MarkupSafe 2.1.0 (2022-02-18; last in 2.0.1)", "renamed to 'soft_str'", 'pip install "markupsafe<2.1.0"', "Flask 1.1.3 to 1.1.4 meet this error"]],
  ["ImportError: cannot import name 'json' from 'itsdangerous'", ["Removed in ItsDangerous 2.1.0 (2022-02-18; last in 2.0.1)", "Use Python's json module", "our note", "Flask 0.12 to 1.1.2 meet this error"]],
  ["ImportError: cannot import name 'Markup' from 'flask'", ["Removed in Flask 3.0.0 (2023-09-30; last in 2.3.3)", "Import 'markupsafe.Markup' instead.", "2.3.1 to 2.3.3 has it, warns on access", 'pip install "flask<3.0.0"']],
  ["ImportError: cannot import name '_request_ctx_stack' from 'flask'", ["Removed in Flask 3.0.0", "2.2.0 to 2.3.3 has it, warns on access"]],
  ["ImportError: cannot import name 'BaseResponse' from 'werkzeug.wrappers'", ["Removed in Werkzeug 2.1.0 (2022-03-28; last in 2.0.3)", "'Response' now includes the functionality directly.", "Flask 1.1.0 to 1.1.2 meet this error"]],
  ["ImportError: cannot import name 'safe_str_cmp' from 'werkzeug.security'", ["Removed in Werkzeug 2.1.0", "Use 'hmac.compare_digest' instead."]],
  ["ImportError: cannot import name 'secure_filename' from 'werkzeug'", ["Removed in Werkzeug 1.0.0 (2020-02-06; last in 0.16.1)", "from werkzeug.utils import secure_filename", "0.16.0 to 0.16.1 has it, warns on access"]],
  ["ImportError: cannot import name 'ContextVar' from 'werkzeug.local'", ["Not removed: Werkzeug 3.1.9 has it.", "First in Werkzeug 2.0.0 (2021-05-11)", 'pip install "werkzeug>=2.0.0"']],
  ["AttributeError: 'Request' object has no attribute 'is_xhr'", ["Request.is_xhr", "Removed in Werkzeug 1.0.0", "X-Requested-With"]],
  ["AttributeError: 'Flask' object has no attribute 'before_first_request'", ["Removed in Flask 2.3.0 (2023-04-25; last in 2.2.5)", "Run setup code while creating the application instead."]],
  ["AttributeError: module 'werkzeug' has no attribute '__version__'", ["Removed in Werkzeug 3.1.0 (2024-10-31; last in 3.0.6)", "importlib.metadata.version"]],
  ["ModuleNotFoundError: No module named 'werkzeug.contrib'", ["werkzeug.contrib", "module", "Removed in Werkzeug 1.0.0", "cachelib"]],
  ["ModuleNotFoundError: No module named 'flask.ext.sqlalchemy'", ["flask.ext", "flask_sqlalchemy"]],
  ["ModuleNotFoundError: No module named 'flask._compat'", ["Removed in Flask 2.0.0 (2021-05-11; last in 1.1.4)", "Python 2 compatibility helpers"]],
  ["from flask import Flask, Markup, escape, jsonify", ["flask.Markup", "flask.escape", "Removed in Flask 3.0.0", "flask.Flask", "Not removed: Flask 3.1.3 has it.", "flask.jsonify"]],
  ["from jinja2 import contextfilter, environmentfilter", ["'contextfilter' is renamed to 'pass_context'", "'environmentfilter' is renamed to 'pass_environment'", "Removed in Jinja2 3.1.0"]],
  ["ImportError: cannot import name 'parse_rule' from 'werkzeug.routing'", ["Removed in Werkzeug 2.2.0 (2022-07-23; last in 2.1.2)", "our note"]],
  ["ImportError: cannot import name 'no_such_thing' from 'flask'", ["No Flask release from 0.12 to 3.1.3 has this name in flask"]],
  ["flask==1.1.2", ["declares click>=5.1, itsdangerous>=0.24, Jinja2>=2.10.1, Werkzeug>=0.15", "cannot import name 'escape' from 'jinja2'", "cannot import name 'json' from 'itsdangerous'", "cannot import name 'BaseResponse' from 'werkzeug.wrappers'", "Pin: itsdangerous<2.1, jinja2<3.1, werkzeug<2.1", "Werkzeug 2.0.3"]],
  ["Flask 2.2.2", ["cannot import name 'url_quote' from 'werkzeug.urls'", "Pin: werkzeug<3.0", "Werkzeug 2.3.8"]],
  ["flask==2.3.2", ["module 'werkzeug' has no attribute '__version__'", "in the test client", "Pin: werkzeug<3.1", "To serve requests only (the test client still fails): no pin needed"]],
  ["flask==3.1.3", ["Runs as installed (click 8.1.8, ItsDangerous 2.2.0, Jinja2 3.1.6, MarkupSafe 3.0.4, Werkzeug 3.1.9)"]],
  ["flask==1.0.2", ["cannot import name 'MutableMapping' from 'collections'", "raised in flask/sessions.py", "No pin fixes the last one"]],
  ["flask==9.9", ["Not one of the releases run"]],
  ["", ["Paste the error line"]],
  ["url_quote", ["werkzeug.urls.url_quote", "Removed in Werkzeug 3.0.0"]],
];
for (const [q, want] of cases) {
  n++;
  const t = text(q), miss = want.filter(x => !t.includes(x));
  if (miss.length) bad("case", q, miss, "|", t.slice(0, 500));
}
console.log(fail ? "FAILED " + fail : "ALL PASS (" + n + " lookups: every name against verify.py, every Flask release, " + cases.length + " hand-written cases)");
process.exit(fail ? 1 : 0);
