(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("data").textContent);
  var V = D.versions.map(function (v) { return v[0]; });
  var NV = V.length;
  var ST = D.status;
  var SEQ_KEY = {normalizer: "normalizers", pre_tokenizer: "pretokenizers", decoder: "decoders", post_processor: "processors"};
  var ENUM_KEYS = {prepend_scheme: 1, behavior: 1, direction: 1, strategy: 1};
  var SECTIONS = ["normalizer", "pre_tokenizer", "post_processor", "decoder", "model"];
  var TOP = ["version", "truncation", "padding", "added_tokens", "normalizer", "pre_tokenizer", "post_processor", "decoder", "model"];
  var HARMLESS = {type: 1, str_rep: 1, add_prefix_space: 1};
  var DEFAULTS = {byte_fallback: false, ignore_merges: false, use_regex: true, direction: "Right"};
  var WRAPPER = {ModelWrapper: "model", ModelUntagged: "model", MergeType: "model", PyPreTokenizerTypeWrapper: "pre_tokenizer", PreTokenizerUntagged: "pre_tokenizer",
    PyNormalizerTypeWrapper: "normalizer", NormalizerUntagged: "normalizer", PyDecoderWrapper: "decoder", PostProcessorWrapper: "post_processor"};

  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function isObj(o) { return o !== null && typeof o === "object" && !Array.isArray(o); }

  // ---- the signature of one component; analyze.py builds the same string for every probed form
  function mergesShape(m) {
    var i, p, sp = false;
    if (!Array.isArray(m)) return "?";
    if (!m.length) return "empty";
    if (m.every(function (x) { return typeof x === "string"; })) {
      for (i = 0; i < m.length; i++) { p = m[i].split(" "); if (p.length !== 2 || !p[0] || !p[1]) return "strings!"; }
      return "strings";
    }
    if (m.every(Array.isArray)) {
      for (i = 0; i < m.length; i++) {
        p = m[i];
        if (p.length !== 2 || typeof p[0] !== "string" || typeof p[1] !== "string") return "pairs!";
        if (p[0].indexOf(" ") >= 0 || p[1].indexOf(" ") >= 0) sp = true;
      }
      return sp ? "pairs+space" : "pairs";
    }
    return "?";
  }
  function cls(k, v, relaxed) {
    var keys;
    if (k === "merges") return mergesShape(v);
    if (relaxed && (v === null || typeof v === "boolean" || typeof v === "number" || typeof v === "string")) return "v";
    if (v === null) return "null";
    if (typeof v === "boolean") return String(v);
    if (typeof v === "number") return "n";
    if (typeof v === "string") return ENUM_KEYS[k] ? v : "s";
    if (Array.isArray(v)) return "a";
    if (isObj(v)) { keys = Object.keys(v); return ((k === "pattern" || k === "strategy") && keys.length === 1) ? keys[0] : "o"; }
    return "?";
  }
  function sig(section, o, relaxed) {
    var t, parts;
    if (o === null) return section + "/null";
    if (!isObj(o)) return section + "/?";
    t = typeof o.type === "string" ? o.type : "(no type)";
    if (section === "truncation" || section === "padding" || section === "added_token") t = "";
    parts = Object.keys(o).sort().filter(function (k) { return !(k === "type" && t); }).map(function (k) { return k + ":" + cls(k, o[k], relaxed); });
    return section + "/" + t + "{" + parts.join(",") + "}";
  }

  // ---- where every top-level value ends (line, column in bytes), the way serde_json counts
  function scan(text) {
    var line = 1, col = 0, depth = 0, inStr = false, escp = false, expectKey = false, keyStart = -1, key = null, i, c;
    var last = [1, 0], ends = {}, order = [], root = null;
    for (i = 0; i < text.length; i++) {
      c = text.charCodeAt(i);
      if (c === 10) { line++; col = 0; continue; }
      col += c < 0x80 ? 1 : c < 0x800 ? 2 : (c >= 0xD800 && c <= 0xDBFF) ? 4 : (c >= 0xDC00 && c <= 0xDFFF) ? 0 : 3;
      if (inStr) {
        if (escp) escp = false;
        else if (c === 92) escp = true;
        else if (c === 34) {
          inStr = false;
          if (keyStart >= 0) { try { key = JSON.parse(text.slice(keyStart, i + 1)); } catch (e) { key = null; } keyStart = -1; }
        }
        last = [line, col];
        continue;
      }
      if (c === 32 || c === 9 || c === 13) continue;
      if (c === 34) { inStr = true; if (depth === 1 && expectKey) { keyStart = i; expectKey = false; } }
      else if (c === 123 || c === 91) { depth++; if (depth === 1) expectKey = true; }
      else if (c === 125 || c === 93) {
        if (depth === 1) { if (key !== null) { ends[key] = last; order.push(key); key = null; } root = [line, col]; }
        depth--;
      } else if (c === 44 && depth === 1) { if (key !== null) { ends[key] = last; order.push(key); key = null; } expectKey = true; continue; }
      last = [line, col];
    }
    return {ends: ends, order: order, root: root, lines: line};
  }

  // ---- look one component up
  function lookup(section, o) {
    var e = D.forms[sig(section, o)], r, t;
    if (e) return {row: e.r, how: "measured", by: e.by};
    r = D.relaxed[sig(section, o, true)];
    if (r) return {row: r, how: "inferred", by: null};
    t = isObj(o) && typeof o.type === "string" ? o.type : null;
    if (t && D.types[section + "/" + t] === undefined && SEQ_KEY[section] !== undefined || (section === "model" && t && D.types["model/" + t] === undefined)) {
      return {row: brokenRow(section, "unknown type name"), how: "unknown-type", by: null};
    }
    return {row: null, how: "untested", by: null, since: t ? D.types[section + "/" + t] : undefined};
  }
  function brokenRow(section, label) {
    var i;
    for (i = 0; i < D.broken.length; i++) if (D.broken[i].section === section && D.broken[i].label === label) return D.broken[i].r;
    return null;
  }

  function describe(section, o) {
    var t, bits = [];
    if (!isObj(o)) return section;
    t = typeof o.type === "string" ? o.type : (section === "model" ? "(no type key)" : "");
    if (section === "model") {
      if ("merges" in o) bits.push("merges as " + ({strings: "strings", "strings!": "strings, at least one line does not split into two tokens", pairs: "pairs", "pairs+space": "pairs, some tokens contain a space", empty: "an empty list"}[mergesShape(o.merges)] || "an unknown shape"));
      if (o.ignore_merges === true) bits.push("ignore_merges: true");
      if (o.byte_fallback === true) bits.push("byte_fallback: true");
    } else {
      Object.keys(o).forEach(function (k) {
        var v = o[k];
        if (k === "type") return;
        if (typeof v === "boolean" || v === null || (typeof v === "string" && ENUM_KEYS[k])) bits.push(k + ": " + JSON.stringify(v));
        else if (k === "pattern" && isObj(v)) bits.push("pattern: " + Object.keys(v)[0]);
      });
    }
    return (t ? t : section) + (bits.length ? " (" + bits.join(", ") + ")" : "");
  }

  // ---- what one status means for this file's values: "ok" | "warn" | "bad"
  function judge(st, o) {
    var lost = [];
    if (st.k === "ok") return {s: "ok"};
    if (st.k === "err" || st.k === "abort") return {s: "bad", st: st};
    if (st.k === "type") return {s: "bad", st: st};
    st.f.forEach(function (f) {
      var name = f.split(".").pop(), v = isObj(o) ? o[name] : undefined, implied;
      if (HARMLESS[name]) return;
      if (name === "prepend_scheme") { implied = (isObj(o) && o.add_prefix_space === false) ? "never" : "always"; if (v === implied) return; }
      else if (name in DEFAULTS && v === DEFAULTS[name]) return;
      lost.push(name);
    });
    return lost.length ? {s: "warn", lost: lost} : {s: "ok"};
  }

  // ---- content checks the signature cannot see
  function contentChecks(model) {
    var out = [], vocab, m, shape, i, a, b, seen, ids, id, k, n;
    if (!isObj(model)) return out;
    vocab = model.vocab; m = model.merges;
    if (!Object.keys(model).length) out.push({label: "the model object is empty", row: brokenRow("model", "empty object"), whole: true});
    if (mergesShape(m) === "pairs!") out.push({label: "BPE: a merges entry is not a pair of two strings", row: brokenRow("model", "BPE, merges as pairs: an entry with three parts"), whole: true});
    if ((model.type === "WordPiece" || model.type === "WordLevel") && isObj(vocab) && typeof model.unk_token === "string" && !Object.prototype.hasOwnProperty.call(vocab, model.unk_token)) {
      out.push({label: model.type + ": unk_token " + JSON.stringify(model.unk_token) + " is not in vocab (loads from 0.9.0; unknown words then fail at encode time)", row: brokenRow("model", model.type + ": unk_token is not in vocab")});
    }
    if (Array.isArray(m)) {
      shape = mergesShape(m);
      if (!isObj(vocab)) {
        out.push({label: "BPE: the model has merges but no vocab object", row: brokenRow("model", "BPE, merges as " + (shape.indexOf("pairs") === 0 ? "pairs" : "strings") + ": no vocab key")});
      } else if ((shape === "strings" || shape === "pairs" || shape === "pairs+space") && !model.continuing_subword_prefix) {
        for (i = 0; i < m.length; i++) {
          if (typeof m[i] === "string") { a = m[i].split(" "); b = a[1]; a = a[0]; } else { a = m[i][0]; b = m[i][1]; }
          if (!Object.prototype.hasOwnProperty.call(vocab, a) || !Object.prototype.hasOwnProperty.call(vocab, b) || !Object.prototype.hasOwnProperty.call(vocab, a + b)) {
            out.push({label: "BPE: merge " + (i + 1) + " (" + JSON.stringify(a) + " + " + JSON.stringify(b) + ") names a token that is not in vocab",
              row: brokenRow("model", "BPE, merges as " + (shape === "strings" ? "strings" : "pairs") + ": a merge names a token that is not in vocab")});
            break;
          }
        }
      }
      if (isObj(vocab)) {
        seen = {}; ids = Object.keys(vocab); n = 0;
        for (i = 0; i < ids.length; i++) { id = vocab[ids[i]]; if (seen[id] !== undefined) { n++; if (n === 1) k = [seen[id], ids[i], id]; } else seen[id] = ids[i]; }
        if (n) out.push({label: "BPE: " + n + " token id(s) are used twice (first: " + JSON.stringify(k[0]) + " and " + JSON.stringify(k[1]) + " both have id " + k[2] + "). Every release that reads the merges loads the file and keeps only one token per id", row: null, warn: true});
      }
    }
    if (model.type === "Unigram" && Array.isArray(vocab)) {
      if (!vocab.length) out.push({label: "Unigram: the vocab is empty", row: brokenRow("model", "Unigram: empty vocab with unk_id 0")});
      else if (typeof model.unk_id === "number" && model.unk_id >= vocab.length) out.push({label: "Unigram: unk_id " + model.unk_id + " is past the end of vocab (" + vocab.length + " entries)", row: brokenRow("model", "Unigram: unk_id past the end of vocab")});
      else {
        for (i = 0; i < vocab.length; i++) if (!Array.isArray(vocab[i]) || typeof vocab[i][1] !== "number") {
          out.push({label: "Unigram: entry " + i + " has a score that is not a number (NaN and Infinity become null in JSON)", row: brokenRow("model", "Unigram: a score is null (what NaN becomes in JSON)")});
          break;
        }
      }
    }
    return out;
  }

  // ---- list the components of a parsed tokenizer.json
  function components(obj) {
    var out = [], seen = {};
    function walk(section, o, path) {
      var key = SEQ_KEY[section], stub;
      if (o === null || o === undefined) return;
      if (isObj(o) && o.type === "Sequence" && Array.isArray(o[key]) && o[key].length) {
        stub = {type: "Sequence"}; stub[key] = [];
        out.push({section: section, path: path, o: stub, name: "Sequence"});
        o[key].forEach(function (c, n) { walk(section, c, path + "[" + n + "]"); });
        return;
      }
      out.push({section: section, path: path, o: o, name: describe(section, o)});
    }
    TOP.forEach(function (k) { if (!(k in obj)) out.push({section: "(missing)", path: k, o: null, name: "no \"" + k + "\" key", sigOverride: "(missing)/" + k}); });
    ["normalizer", "pre_tokenizer", "post_processor", "decoder"].forEach(function (s) { walk(s, obj[s], s); });
    if ("model" in obj) out.push({section: "model", path: "model", o: obj.model, name: describe("model", obj.model)});
    ["truncation", "padding"].forEach(function (s) { if (obj[s] !== null && obj[s] !== undefined) out.push({section: s, path: s, o: obj[s], name: s + " settings"}); });
    if (Array.isArray(obj.added_tokens)) obj.added_tokens.forEach(function (t) {
      var s = sig("added_token", t);
      if (seen[s]) { seen[s].count++; return; }
      seen[s] = {section: "added_token", path: "added_tokens", o: t, name: "added token", count: 1};
      out.push(seen[s]);
    });
    return out;
  }

  function analyze(text) {
    var obj, comps, sc, per = [], n, res = {};
    try { obj = JSON.parse(text); } catch (e) { return {error: "This is not valid JSON: " + e.message}; }
    if (!isObj(obj)) return {error: "A tokenizer.json is a JSON object."};
    if (!("model" in obj) && !("pre_tokenizer" in obj) && !("normalizer" in obj)) {
      return {error: "No model, normalizer or pre_tokenizer key: this does not look like a tokenizer.json (tokenizer_config.json and vocab.json are different files)."};
    }
    comps = components(obj);
    comps.forEach(function (c) {
      var l;
      if (c.sigOverride) { l = D.forms[c.sigOverride]; l = l ? {row: l.r, how: "measured", by: null} : {row: null, how: "untested"}; }
      else l = lookup(c.section, c.o);
      c.row = l.row; c.how = l.how; c.by = l.by; c.since = l.since;
      c.j = c.row ? c.row.map(function (i) { return judge(ST[i], c.o); }) : null;
    });
    contentChecks(obj.model).forEach(function (x) {
      // a check that explains the whole model replaces the model's own row when that form was not run
      if (x.whole && x.row) comps = comps.filter(function (c) { return !(c.section === "model" && !c.content && !c.row); });
      comps.push({section: "model", path: "model", o: obj.model, name: x.label, row: x.row, how: x.row ? "content" : "note", warn: x.warn,
        j: x.row ? x.row.map(function (i) { return judge(ST[i], obj.model); }) : null, content: true});
    });
    sc = scan(text);
    for (n = 0; n < NV; n++) per.push(versionState(comps, n, sc));
    res.obj = obj; res.comps = comps; res.scan = sc; res.per = per;
    res.untested = comps.filter(function (c) { return !c.row && !c.warn; });
    return res;
  }

  function versionState(comps, n, sc) {
    var worst = "ok", bad = [], warn = [], first = null, untested = false;
    comps.forEach(function (c) {
      var j, ord, late;
      if (!c.j) { if (!c.warn) untested = true; return; }
      j = c.j[n];
      if (j.s === "bad") {
        worst = "bad"; bad.push(c);
        if (j.st.k === "type") return;  // loads, as another component: no message
        late = j.st.at === "eof" ? 1 : 0;
        ord = sc.order.indexOf(c.section === "added_token" ? "added_tokens" : c.section === "(missing)" ? "model" : c.section);
        if (!first || late < first.late || (late === first.late && ord < first.ord)) first = {c: c, st: j.st, late: late, ord: ord};
      } else if (j.s === "warn") { if (worst === "ok") worst = "warn"; warn.push({c: c, lost: j.lost}); }
    });
    if (worst !== "bad" && untested) worst = "untested";
    return {s: worst, bad: bad, warn: warn, first: first};
  }

  function message(first, sc) {
    var st = first.st, pos = null, key;
    if (st.k === "abort") return "the interpreter aborts: " + st.m;
    key = first.c.section === "added_token" ? "added_tokens" : first.c.section;
    if (st.at === "section" && sc.ends[key]) pos = sc.ends[key];
    else if (st.at === "eof" && sc.root) pos = sc.root;
    return (/^[A-Za-z]+Exception: /.test(st.m) ? "" : "Exception: ") + st.m + (pos ? " at line " + pos[0] + " column " + pos[1] : (st.at === "none" ? " at line … column …" : ""));
  }

  // ---- version ranges and the transformers pins
  function ranges(flags) {
    var out = [], a = -1, i;
    for (i = 0; i <= flags.length; i++) {
      if (i < flags.length && flags[i]) { if (a < 0) a = i; }
      else if (a >= 0) { out.push([a, i - 1]); a = -1; }
    }
    return out;
  }
  function rangeText(rs) {
    if (!rs.length) return "none";
    return rs.map(function (r) { return r[0] === r[1] ? V[r[0]] : V[r[0]] + (r[1] === NV - 1 ? " and later (tested to " + V[NV - 1] + ")" : " to " + V[r[1]]); }).join(", ");
  }
  function vkey(v) { var m = /^(\d+)(?:\.(\d+))?(?:\.(\d+))?$/.exec(v); return m ? [+m[1], +(m[2] || 0), +(m[3] || 0)] : null; }
  function cmp(a, b) { return a[0] - b[0] || a[1] - b[1] || a[2] - b[2]; }
  function allows(spec, v) {
    var parts = spec.split(","), i, m, k, c, a = vkey(v);
    for (i = 0; i < parts.length; i++) {
      m = /^(==|>=|<=|!=|<|>)(.+)$/.exec(parts[i]);
      if (!m) return null;
      k = vkey(m[2]);
      if (!k) return null;
      c = cmp(a, k);
      if (m[1] === "==" && c !== 0) return false;
      if (m[1] === "!=" && c === 0) return false;
      if (m[1] === ">=" && c < 0) return false;
      if (m[1] === "<=" && c > 0) return false;
      if (m[1] === "<" && c >= 0) return false;
      if (m[1] === ">" && c <= 0) return false;
    }
    return true;
  }
  function transformersFor(okFlags) {
    // per transformers release: "all" (every tokenizers release it allows reads the file), "some", "none", "?" (pin not evaluated)
    var out = [], cur = null;
    D.pins.forEach(function (p) {
      var allowed = [], good = [], n, a, kind, detail = "";
      if (!p[2]) kind = "?";
      else {
        for (n = 0; n < NV; n++) { a = allows(p[2], V[n]); if (a === null) { kind = "?"; break; } if (a && !D.versions[n][2]) { allowed.push(n); if (okFlags[n]) good.push(n); } }
        if (kind !== "?") {
          kind = !allowed.length ? "?" : good.length === allowed.length ? "all" : good.length ? "some" : "none";
          if (kind === "some") detail = rangeText(ranges(V.map(function (v, i) { return okFlags[i] && allows(p[2], v); })));
        }
      }
      if (cur && cur.kind === kind && cur.detail === detail) cur.to = p[0];
      else { cur = {kind: kind, detail: detail, from: p[0], to: p[0], spec: p[2]}; out.push(cur); }
    });
    return out;
  }

  // ---- repairs
  function mergesToStrings(obj) {
    var m = obj.model && obj.model.merges;
    if (!Array.isArray(m) || mergesShape(m) !== "pairs") return null;
    obj.model.merges = m.map(function (p) { return p[0] + " " + p[1]; });
    return m.length;
  }
  function mergesToPairs(obj) {
    var m = obj.model && obj.model.merges, vocab = obj.model && obj.model.vocab, out = [], i, j, line, cand, L, R, shape, has = Object.prototype.hasOwnProperty;
    shape = mergesShape(m);
    if (shape !== "strings" && shape !== "strings!") return {error: "The merges are not a list of strings."};
    if (!isObj(vocab)) return {error: "The model has no vocab object."};
    for (i = 0; i < m.length; i++) {
      line = m[i]; cand = [];
      for (j = line.indexOf(" "); j >= 0; j = line.indexOf(" ", j + 1)) {
        L = line.slice(0, j); R = line.slice(j + 1);
        if (L && R && has.call(vocab, L) && has.call(vocab, R) && has.call(vocab, L + R)) cand.push([L, R]);
      }
      if (cand.length !== 1) return {error: "Merge " + (i + 1) + " (" + JSON.stringify(line) + ") can be split into two vocab tokens in " + cand.length + " ways, so it cannot be converted safely."};
      out.push(cand[0]);
    }
    obj.model.merges = out;
    return {count: out.length};
  }
  function fixMetaspace(obj) {
    var n = 0;
    function walk(section, o) {
      var key = SEQ_KEY[section];
      if (!isObj(o)) return;
      if (o.type === "Sequence" && Array.isArray(o[key])) { o[key].forEach(function (c) { walk(section, c); }); return; }
      if (o.type === "Metaspace" && o.add_prefix_space === false && o.prepend_scheme !== "never") { o.prepend_scheme = "never"; n++; }
    }
    walk("pre_tokenizer", obj.pre_tokenizer); walk("decoder", obj.decoder);
    return n;
  }
  function needsMetaspaceFix(obj) { return fixMetaspace(JSON.parse(JSON.stringify({pre_tokenizer: obj.pre_tokenizer === undefined ? null : obj.pre_tokenizer, decoder: obj.decoder === undefined ? null : obj.decoder}))) > 0; }

  // ---- reading an error message
  function parseError(text) {
    var m = /untagged enum (\w+)/.exec(text), p = /at line (\d+) column (\d+)/.exec(text), out = {};
    if (m) { out.wrapper = m[1]; out.section = WRAPPER[m[1]] || null; }
    if (p) { out.line = +p[1]; out.col = +p[2]; }
    if (/add_prefix_space does not match declared prepend_scheme/.test(text)) { out.section = "pre_tokenizer"; out.metaspace = true; }
    if (/out of vocabulary|Merges text file invalid|Missing vocab\/merges|Unable to load vocab|Model missing/.test(text)) out.section = "model";
    return out;
  }
  function sectionAt(sc, line, col) {
    var k;
    for (k in sc.ends) if (sc.ends[k][0] === line && sc.ends[k][1] === col) return k;
    if (sc.root && sc.root[0] === line && sc.root[1] === col) return "(end of file)";
    return null;
  }

  // ---- rendering
  function whyBad(c, n) {
    var st = ST[c.row[n]];
    if (st.k === "type") return "loads it as a different component";
    if (st.k === "abort") return "aborts the interpreter";
    return "<code>" + esc(st.m.length > 110 ? st.m.slice(0, 110) + "…" : st.m) + "</code>";
  }
  function compRow(c, cur) {
    var okf, wf, bf, cells, note = "", first;
    if (!c.j) {
      if (c.warn) return "<tr><td>" + esc(c.path) + "</td><td>" + esc(c.name) + "</td><td class='warn' colspan='2'>not an error; see the text</td></tr>";
      return "<tr><td>" + esc(c.path) + "</td><td>" + esc(c.name) + "</td><td class='warn' colspan='2'>This combination of fields is not one of the " + Object.keys(D.forms).length + " forms we ran" +
        (c.since !== undefined ? "; the type itself is read from " + V[c.since] : "") + ".</td></tr>";
    }
    okf = c.j.map(function (j) { return j.s === "ok"; }); wf = c.j.map(function (j) { return j.s === "warn"; }); bf = c.j.map(function (j) { return j.s === "bad"; });
    cells = "<td class='" + (cur >= 0 ? {ok: "ok", warn: "warn", bad: "bad"}[c.j[cur].s] : (okf[NV - 1] ? "ok" : "bad")) + "'>" + rangeText(ranges(okf)) + "</td>";
    if (wf.some(Boolean)) {
      first = c.j[wf.indexOf(true)];
      note += "Read but <b>" + esc(first.lost.join(", ")) + "</b> ignored in " + rangeText(ranges(wf)) + ". ";
    }
    if (bf.some(Boolean)) note += "Rejected by " + rangeText(ranges(bf)) + ": " + whyBad(c, cur >= 0 && bf[cur] ? cur : bf.lastIndexOf(true)) + ". ";
    if (c.how === "inferred") note += "Same fields as forms we ran, other values. ";
    if (c.how === "unknown-type") note += "No release we ran knows this type. ";
    if (c.by) note += c.by[0] === c.by[1] ? "Written by " + V[c.by[0]] + ". " : "First written by " + V[c.by[0]] + ", last by " + V[c.by[1]] + ". ";
    if (c.count > 1) note += c.count + " tokens of this form. ";
    return "<tr><td>" + esc(c.path) + "</td><td>" + esc(c.name) + "</td>" + cells + "<td>" + note + "</td></tr>";
  }

  function render(text, cur, errText) {
    var a = analyze(text), h = [], okf, wf, bf, tr, e, sec, minOk, shape, p, list;
    if (a.error) return {html: "<p class='bad-t'>" + esc(a.error) + "</p>", a: a};
    okf = a.per.map(function (x) { return x.s === "ok"; }); wf = a.per.map(function (x) { return x.s === "warn"; }); bf = a.per.map(function (x) { return x.s === "bad"; });
    minOk = okf.indexOf(true);
    h.push("<h3>Which tokenizers releases read this file</h3><table><tbody>");
    h.push("<tr><td>reads it fully</td><td class='ok'>" + rangeText(ranges(okf)) + "</td></tr>");
    if (wf.some(Boolean)) h.push("<tr><td>reads it, ignores a field</td><td class='warn'>" + rangeText(ranges(wf)) + "</td></tr>");
    h.push("<tr><td>rejects it</td><td class='" + (bf.some(Boolean) ? "bad" : "") + "'>" + rangeText(ranges(bf)) + "</td></tr>");
    if (minOk >= 0) {
      tr = transformersFor(okf);
      list = tr.filter(function (t) { return t.kind === "all" || t.kind === "some"; }).map(function (t) {
        return (t.from === t.to ? t.from : t.from + " to " + t.to) + (t.kind === "some" ? " (only with tokenizers " + t.detail + ")" : "");
      });
      h.push("<tr><td>transformers releases whose pin allows such a tokenizers</td><td>" + (list.length ? list.join("; ") : "none of 4.0.0 to " + D.pins[D.pins.length - 1][0]) + "</td></tr>");
    }
    h.push("</tbody></table>");
    if (a.untested.length) h.push("<p class='note'>" + a.untested.length + " component(s) below are not among the forms we ran, so only the rejections above are decided: " + rangeText(ranges(a.per.map(function (x) { return x.s === "untested"; }))) + " is open.</p>");
    if (cur >= 0) {
      p = a.per[cur];
      h.push("<h3>With tokenizers " + V[cur] + "</h3>");
      if (p.s === "ok") h.push("<p><span class='tag ok-t'>loads</span> Every component is read as written.</p>");
      else if (p.s === "warn") h.push("<p><span class='tag warn-t'>loads, differently</span> " + p.warn.map(function (w) { return "<code>" + esc(w.c.path) + "</code> is read but <b>" + esc(w.lost.join(", ")) + "</b> is ignored"; }).join("; ") + ". The tokens can differ from what the author of the file gets.</p>");
      else if (p.s === "untested") h.push("<p><span class='tag warn-t'>not decided</span> Nothing we ran is rejected, but a component below is not among the forms we ran.</p>");
      else if (!p.first) h.push("<p><span class='tag bad-t'>loads wrongly</span> No error, but " + p.bad.map(function (c) { return "<code>" + esc(c.path) + "</code>"; }).join(", ") + " is loaded as a different component.</p>");
      else {
        h.push("<p><span class='tag bad-t'>fails</span> Expected message:</p><pre><code>" + esc(message(p.first, a.scan)) + "</code></pre>");
        h.push("<p>The part it cannot read: " + p.bad.map(function (c) { return "<code>" + esc(c.path) + "</code> (" + esc(c.name) + ")"; }).join("; ") + ".</p>");
      }
    }
    if (errText && errText.trim()) {
      e = parseError(errText);
      if (e.line) {
        sec = sectionAt(a.scan, e.line, e.col);
        h.push("<p><b>Your message</b> points at line " + e.line + " column " + e.col + ": " + (sec ? "in this file that is the end of <code>" + esc(sec) + "</code>" +
          (sec === "(end of file)" ? " (tokenizers 0.20 and later report model errors there)" : "") + "." :
          "no top-level section of this text ends there. If you pasted a re-formatted copy the lines differ; use the file itself.") + "</p>");
      }
    }
    h.push("<h3>Fixes</h3><ul>");
    if (minOk >= 0 && okf[NV - 1]) h.push("<li>Upgrade: <code>pip install -U &quot;tokenizers&gt;=" + V[minOk] + "&quot;</code>" +
      ". With transformers, install a transformers release from the row above; pip will not keep a tokenizers outside the range transformers declares.</li>");
    else if (minOk >= 0) h.push("<li>The newest release does not read this file. Use one from the first row, for example <code>pip install &quot;tokenizers==" + V[okf.lastIndexOf(true)] + "&quot;</code> with a transformers release from the row above, or repair the file:</li>");
    else h.push("<li>No release we ran reads this file as it is.</li>");
    shape = a.obj.model && mergesShape(a.obj.model.merges);
    if (shape === "pairs") h.push("<li>Or keep your old tokenizers and rewrite the file: the merges are pairs (written by 0.20.0 and later) and no token contains a space, so they can be written as strings. <button type='button' data-fix='strings'>Convert merges to strings</button></li>");
    if (shape === "pairs+space") h.push("<li>The merges are pairs and some tokens contain a space, so the file cannot be rewritten for tokenizers before 0.20.0.</li>");
    if (shape === "strings!") h.push("<li>Some merge lines do not split into two tokens at a single space (a token contains a space, written by tokenizers 0.19.1 or earlier). <button type='button' data-fix='pairs'>Rebuild merges as pairs</button> using the vocab; the result needs tokenizers 0.20.0 or later.</li>");
    if (needsMetaspaceFix(a.obj)) h.push("<li>A Metaspace has <code>add_prefix_space: false</code> without <code>prepend_scheme: \"never\"</code>, which 0.19.0 and later reject. <button type='button' data-fix='metaspace'>Set prepend_scheme to never</button> (releases 0.10.2 to 0.15.2 gave the same tokens for both forms in our runs).</li>");
    h.push("</ul>");
    h.push("<h3>Components</h3><div class='tw'><table class='comp'><thead><tr><th>where</th><th>component</th><th>read fully by</th><th>notes</th></tr></thead><tbody>");
    a.comps.forEach(function (c) { h.push(compRow(c, cur)); });
    h.push("</tbody></table></div>");
    h.push("<h3>Where each section ends in this text</h3><p class='note'>An <code>untagged enum</code> error reports the end of the section that failed, not the place of the problem.</p><div class='tw'><table><thead><tr><th>section</th><th>ends at</th></tr></thead><tbody>");
    a.scan.order.forEach(function (k) { h.push("<tr><td>" + esc(k) + "</td><td>line " + a.scan.ends[k][0] + " column " + a.scan.ends[k][1] + "</td></tr>"); });
    if (a.scan.root) h.push("<tr><td>(end of file)</td><td>line " + a.scan.root[0] + " column " + a.scan.root[1] + "</td></tr>");
    h.push("</tbody></table></div>");
    return {html: h.join(""), a: a};
  }

  function renderErrorOnly(errText, cur) {
    var e = parseError(errText), h = [], rows = [], k, m, n;
    if (!e.section) return "<p class='note'>Paste the line that starts with <code>Exception: data did not match any variant of untagged enum</code>, or load the tokenizer.json.</p>";
    h.push("<p>The message names <code>" + esc(e.wrapper || e.section) + "</code>: the <code>" + esc(e.section) + "</code> section of tokenizer.json could not be read" +
      (e.line ? " (line " + e.line + " is where that section ends" + (e.col === 1 ? "; column 1 is the end of the file, which is where tokenizers 0.20 and later report model errors" : "") + ")" : "") + ".</p>");
    if (e.metaspace) h.push("<p>This message comes from tokenizers 0.21.2 or later reading a Metaspace with <code>add_prefix_space: false</code> and no matching <code>prepend_scheme</code>. Load the file to repair it.</p>");
    for (k in D.types) {
      m = k.split("/");
      if (m[0] === e.section && D.types[k] > 0) rows.push([D.types[k], m[1]]);
    }
    rows.sort(function (x, y) { return x[0] - y[0]; });
    if (cur >= 0) {
      n = rows.filter(function (r) { return r[0] > cur; });
      h.push("<p>With tokenizers " + V[cur] + ", " + (n.length ? "these " + esc(e.section) + " types are too new: " + n.map(function (r) { return "<code>" + esc(r[1]) + "</code> (from " + V[r[0]] + ")"; }).join(", ") + "." : "every " + esc(e.section) + " type we ran is known; the cause is a field or the content. See the tables below, or load the file.") + "</p>");
    } else if (rows.length) {
      h.push("<p>Types of this section by first release that reads them: " + rows.map(function (r) { return "<code>" + esc(r[1]) + "</code> " + V[r[0]]; }).join(", ") + ". Pick your version or load the file for an exact answer.</p>");
    }
    return h.join("");
  }

  // ---- wiring
  var state = {text: "", name: "tokenizer.json"};
  function $(id) { return document.getElementById(id); }
  function curIndex() { var v = $("ver").value; return v === "" ? -1 : V.indexOf(v); }
  function update() {
    var out = $("out"), r;
    if (!state.text.trim()) { out.innerHTML = renderErrorOnly($("err").value, curIndex()); return; }
    r = render(state.text, curIndex(), $("err").value);
    out.innerHTML = r.html;
    state.last = r.a;
  }
  function download(name, text) {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], {type: "application/json"}));
    a.download = name;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
  }
  function applyFix(kind) {
    var obj = JSON.parse(state.text), r, msg;
    if (kind === "strings") { r = mergesToStrings(obj); msg = r === null ? "Nothing to convert." : r + " merges rewritten as strings."; }
    else if (kind === "pairs") { r = mergesToPairs(obj); if (r.error) { $("fixmsg").textContent = r.error; return; } msg = r.count + " merges rewritten as pairs."; }
    else { r = fixMetaspace(obj); msg = r + " Metaspace component(s) changed."; }
    state.text = JSON.stringify(obj, null, 2);
    state.name = state.name.replace(/(\.json)?$/, ".converted.json").replace(/(\.converted)+/, ".converted");
    $("fixmsg").innerHTML = esc(msg) + " The result below is for the converted file. <button type='button' id='dl'>Download " + esc(state.name) + "</button>";
    $("src").value = state.text.length < 200000 ? state.text : "";
    update();
  }
  var EXAMPLES = D.examples;
  function init() {
    var sel = $("ver"), i, o;
    for (i = NV - 1; i >= 0; i--) { o = document.createElement("option"); o.value = V[i]; o.textContent = V[i] + " (" + D.versions[i][1] + ")" + (D.versions[i][2] ? " yanked" : ""); sel.appendChild(o); }
    sel.addEventListener("change", update);
    $("err").addEventListener("input", update);
    $("src").addEventListener("input", function () { state.text = $("src").value; state.name = "tokenizer.json"; $("fixmsg").textContent = ""; update(); });
    $("file").addEventListener("change", function () {
      var f = $("file").files[0], rd;
      if (!f) return;
      rd = new FileReader();
      rd.onload = function () { state.text = String(rd.result); state.name = f.name; $("src").value = state.text.length < 200000 ? state.text : ""; $("fixmsg").textContent = f.name + ": " + state.text.length.toLocaleString() + " characters, read in your browser."; update(); };
      rd.readAsText(f);
    });
    $("examples").addEventListener("click", function (ev) {
      var k = ev.target && ev.target.getAttribute && ev.target.getAttribute("data-ex");
      if (!k) return;
      state.text = JSON.stringify(EXAMPLES[k].json, null, 2); state.name = "tokenizer.json"; $("src").value = state.text; $("fixmsg").textContent = ""; update();
    });
    $("out").addEventListener("click", function (ev) { var k = ev.target && ev.target.getAttribute && ev.target.getAttribute("data-fix"); if (k) applyFix(k); });
    $("fixmsg").addEventListener("click", function (ev) { if (ev.target && ev.target.id === "dl") download(state.name, state.text); });
    update();
  }
  if (typeof window !== "undefined") {
    window.__tk = {sig: sig, scan: scan, analyze: analyze, render: render, renderErrorOnly: renderErrorOnly, message: message, mergesToStrings: mergesToStrings, mergesToPairs: mergesToPairs,
      fixMetaspace: fixMetaspace, parseError: parseError, transformersFor: transformersFor, ranges: ranges, rangeText: rangeText, allows: allows, V: V, D: D, state: state, update: update, applyFix: applyFix};
  }
  init();
})();
