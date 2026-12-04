(function () {
  var D = JSON.parse(document.getElementById("data").textContent), q = document.getElementById("q"), res = document.getElementById("res");
  var DISTS = Object.keys(D.rel);
  var LBL = {o: "has it", w: "has it, warns on access", g: "not there", x: "not there (the module or class is not in this release)", "?": "not read (the module did not import in the test environment)", d: "cannot tell: not defined on the class, but the class answers attribute access in __getattr__"};
  var CSSC = {o: "ok", w: "warn", g: "gone", x: "gone", "?": "warn", d: "warn"};
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function unrle(s) { var out = "", m, re = /([owgxd?])(\d*)/g; while ((m = re.exec(s))) { var n = m[2] ? +m[2] : 1; while (n--) out += m[1]; } return out; }
  function distOf(mod) { var t = mod.split(".")[0].toLowerCase(); return DISTS.indexOf(t) >= 0 ? t : null; }
  function seqOf(key, name) { var k = D.keys[key]; if (!k || !(name in k.n)) return null; return unrle(k.n[name] === 0 ? k.e : k.n[name]); }
  function find(t) {
    var out = [], m, any = false;
    var re = /cannot import name ['"]?(\w+)['"]? from ['"]?([\w.]+)['"]?|module ['"]([\w.]+)['"] has no attribute ['"](\w+)['"]|type object ['"](\w+)['"] has no attribute ['"](\w+)['"]|['"](\w+)['"] object has no attribute ['"](\w+)['"]|No module named ['"]?([\w.]+)['"]?|from\s+([\w.]+)\s+import\s+([\w ,()*]+)|\bflask\s*(?:===?|\s)\s*v?(\d+\.\d+(?:\.\d+)?)\b|cannot import name ['"]?(\w+)['"]?|\bimport\s+((?:flask|werkzeug|jinja2|markupsafe|itsdangerous)(?:\.\w+)+)|\b((?:flask|werkzeug|jinja2|markupsafe|itsdangerous)(?:\.\w+)+)/gi;
    while ((m = re.exec(t))) {
      any = true;
      if (m[1]) out.push({mod: m[2], name: m[1]});
      else if (m[3]) out.push({mod: m[3], name: m[4]});
      else if (m[5]) out.push({cls: m[5], name: m[6]});
      else if (m[7]) out.push({cls: m[7], name: m[8]});
      else if (m[9]) { var s9 = m[9].split("."); if (s9.length > 1) out.push({mod: s9.slice(0, -1).join("."), name: s9[s9.length - 1]}); else out.push({word: m[9]}); }
      else if (m[10]) m[11].replace(/[()]/g, " ").split(",").forEach(function (p) { var n = p.trim().split(/\s+as\s+/)[0].trim(); if (n && n !== "*") out.push({mod: m[10], name: n}); });
      else if (m[12]) out.push({flask: m[12]});
      else if (m[13]) out.push({word: m[13]});
      else { var p = (m[14] || m[15]).split("."); out.push({mod: p.slice(0, -1).join("."), name: p[p.length - 1]}); }
    }
    if (!any) (t.match(/[A-Za-z_]\w{2,}/g) || []).slice(0, 6).forEach(function (w) { out.push({word: w}); });
    return out;
  }
  function segs(seq, rel) {
    var out = [], prev = null;
    seq.split("").forEach(function (c, i) { if (c !== prev) { out.push([rel[i][0], c, null]); prev = c; } else out[out.length - 1][2] = rel[i][0]; });
    return out;
  }
  function removal(seq) {
    var rem = -1, i;
    for (i = 1; i < seq.length; i++) if ("gx".indexOf(seq[i]) >= 0 && "ow".indexOf(seq[i - 1]) >= 0) rem = i;
    return rem >= 0 && "gx".indexOf(seq[seq.length - 1]) >= 0 ? rem : -1;
  }
  function flaskUsers(msg) {   // Flask releases whose own import of this name fails with today's dependencies
    var vs = [];
    Object.keys(D.compat).forEach(function (v) {
      var c = D.compat[v].py39;
      if (c.chain.some(function (x) { return x[0] === msg || x[2] === msg; })) vs.push(v);
    });
    return vs;
  }
  function one(key, name, seen) {
    var id = key + "|" + name; if (seen[id]) return ""; seen[id] = 1;
    var d = key.split("|")[0], k = key.split("|")[1], rel = D.rel[d], seq = seqOf(key, name), L = D.label[d];
    var lab = (k.indexOf(":") >= 0 ? k.split(":")[1] : k) + "." + name, isMod = D.mods.indexOf(id) >= 0;
    var h = "<h3><code>" + esc(lab) + "</code> <span class=\"note\">" + esc(L) + (k.indexOf(":") >= 0 ? ", class member" : isMod ? ", module" : "") + "</span></h3>";
    var rem = removal(seq), first = seq.search(/[ow]/), fix = D.fix[id];
    if (rem >= 0) {
      h += "<p><strong>Removed in " + esc(L) + " " + esc(rel[rem][0]) + "</strong> (" + esc(rel[rem][1]) + "; last in " + esc(rel[rem - 1][0]) + ")." + (seq[rem] === "x" ? " The whole " + (k.indexOf(":") >= 0 ? "class" : "module <code>" + esc(k) + "</code>") + " is gone from that release on." : "");
      if (fix) h += " <strong>Instead:</strong> " + esc(fix[0]) + ' <span class="note">(' + esc(fix[1]) + ")</span>";
      h += '</p><p>To keep it: <code>pip install "' + esc(d) + "&lt;" + esc(rel[rem][0]) + '"</code></p>';
      if (k.indexOf(":") < 0) {
        var users = flaskUsers("cannot import name '" + name + "' from '" + k + "'");
        if (users.length) {
          var allv = Object.keys(D.compat), runs = [];
          users.forEach(function (v) { var i = allv.indexOf(v), r = runs[runs.length - 1]; if (r && r[1] === i - 1) r[1] = i; else runs.push([i, i]); });
          h += "<p>Flask " + runs.map(function (r) { return esc(allv[r[0]]) + (r[1] > r[0] ? " to " + esc(allv[r[1]]) : ""); }).join(", ") + " meet this error when installed with today's dependencies; type <code>flask==" + esc(users[users.length - 1]) + "</code> above, or see <a href=\"#pins\">the pins for each Flask release</a>.</p>";
        }
      }
    } else if (first < 0) {
      h += "<p>No release read has it.</p>";
    } else if ("ow".indexOf(seq[seq.length - 1]) >= 0) {
      h += "<p><strong>Not removed:</strong> " + esc(L) + " " + esc(rel[rel.length - 1][0]) + " has it" + (seq[seq.length - 1] === "w" ? ", with a deprecation warning" : "") + "." + (first > 0 ? " <strong>First in " + esc(L) + " " + esc(rel[first][0]) + "</strong> (" + esc(rel[first][1]) + "): on an older release, upgrade with <code>pip install \"" + esc(d) + "&gt;=" + esc(rel[first][0]) + "\"</code>." : "");
      if (fix) h += " " + esc(fix[0]) + ' <span class="note">(' + esc(fix[1]) + ")</span>";
      h += "</p>";
    } else h += "<p>The latest release could not be read for this name; the table shows what each release answered.</p>";
    h += '<div class="tw"><table><thead><tr><th>' + esc(L) + "</th><th>" + esc(lab) + "</th></tr></thead><tbody>";
    segs(seq, rel).forEach(function (s) { h += "<tr><td>" + esc(s[0]) + (s[2] ? " to " + esc(s[2]) : "") + '</td><td class="s-' + CSSC[s[1]] + '">' + LBL[s[1]] + "</td></tr>"; });
    return h + "</tbody></table></div>";
  }
  function compatCell(c) {
    if (!c.chain.length) return "Runs as installed (" + esc(c.first) + ").";
    var h = "<ol>";
    c.chain.forEach(function (x) {
      h += "<li><code>" + esc(x[0]) + "</code>" + (x[2] ? " (while handling <code>" + esc(x[2]) + "</code>)" : "") + ' <span class="note">' + esc(D.stage[x[1]]) + (x[3] && !x[4] ? ", raised in " + esc(x[3]) : "") + "</span></li>";
    });
    h += "</ol>";
    if (c.stop) return h + "<strong>No pin fixes the last one</strong>: it is raised by this release's own code on this Python.";
    h += "<strong>Pin:</strong> <code>" + esc(c.bounds) + '</code> <span class="note">(gives ' + esc(c.pins) + ")</span>";
    if (c.serve) h += "<br>To serve requests only (the test client still fails): " + (c.serve[0] ? "<code>" + esc(c.serve[0]) + "</code>" : "no pin needed");
    return h;
  }
  function flask(v, seen) {
    if (seen["flask==" + v]) return ""; seen["flask==" + v] = 1;
    var c = D.compat[v] || D.compat[v.replace(/\.0$/, "")] || D.compat[v + ".0"];
    if (!c) return "<h3>flask==" + esc(v) + "</h3><p>Not one of the releases run (" + esc(D.rel.flask[0][0]) + " to " + esc(D.rel.flask[D.rel.flask.length - 1][0]) + ").</p>";
    return "<h3>flask==" + esc(v) + ' <span class="note">declares ' + esc(c.req) + "</span></h3><p><strong>Installed today with nothing else pinned, on Python 3.9:</strong></p>" + compatCell(c.py39) +
      "<p><strong>On Python 3.13:</strong></p>" + compatCell(c.py313);
  }
  function show() {
    var h = "", seen = {};
    find(q.value).forEach(function (t) {
      if (t.flask) { h += flask(t.flask, seen); return; }
      var keys = [];
      if (t.mod) {
        var d = distOf(t.mod); if (!d) return;
        var key = d + "|" + t.mod;
        if (D.keys[key] && t.name in D.keys[key].n) keys.push(key);
        else {
          // the module itself may be the thing that is gone: answer for the nearest module that was read
          var parts = t.mod.split("."), shown = false;
          while (parts.length > 1) {
            var leaf = parts.pop(), pk = d + "|" + parts.join(".");
            if (D.keys[pk] && leaf in D.keys[pk].n) { h += one(pk, leaf, seen); shown = true; break; }
          }
          if (!shown && !seen["?" + t.mod + "." + t.name]) {
            seen["?" + t.mod + "." + t.name] = 1;
            h += "<h3><code>" + esc(t.mod + "." + t.name) + "</code></h3><p>No " + esc(D.label[d]) + " release from " + esc(D.rel[d][0][0]) + " to " + esc(D.rel[d][D.rel[d].length - 1][0]) + " has " + (D.keys[key] ? "this name in <code>" + esc(t.mod) + "</code>" : "a module <code>" + esc(t.mod) + "</code>") + ".";
            var where = Object.keys(D.keys).filter(function (k2) { return k2.indexOf(":") < 0 && t.name in D.keys[k2].n && "ow".indexOf(seqOf(k2, t.name).slice(-1)) >= 0 && !/\._/.test(k2); }).map(function (k2) { return k2.split("|")[1]; });
            if (where.length) h += " The latest releases have <code>" + esc(t.name) + "</code> in: " + where.slice(0, 8).map(esc).join(", ") + ".";
            h += "</p>";
          }
          return;
        }
      } else {
        var nm = t.name || t.word, all = Object.keys(D.keys).filter(function (k2) {
          if (!(nm in D.keys[k2].n)) return false;
          return t.cls ? k2.split(":")[1] === t.cls : true;
        });
        if (t.cls && !all.length) all = Object.keys(D.keys).filter(function (k2) { return k2.indexOf(":") >= 0 && nm in D.keys[k2].n; });
        // removed names first, then public modules, shortest path first
        all.sort(function (a, b) {
          var ra = removal(seqOf(a, nm)) >= 0 ? 0 : 1, rb = removal(seqOf(b, nm)) >= 0 ? 0 : 1;
          var fa = D.fix[a + "|" + nm] ? 0 : 1, fb = D.fix[b + "|" + nm] ? 0 : 1;
          return ra - rb || fa - fb || (/\._/.test(a) ? 1 : 0) - (/\._/.test(b) ? 1 : 0) || a.length - b.length;
        });
        keys = all.slice(0, t.cls ? 6 : 5);
        if (!keys.length) {
          if (t.word && DISTS.indexOf(t.word.toLowerCase()) >= 0) return;
          if (!seen["?" + nm]) { seen["?" + nm] = 1; h += "<h3><code>" + esc((t.cls ? t.cls + "." : "") + nm) + "</code></h3><p>No release read has this name" + (t.cls ? " on a class named " + esc(t.cls) : "") + ".</p>"; }
          return;
        }
        if (all.length > keys.length) h += '<p class="note">' + esc(nm) + " is in " + all.length + " places; the " + keys.length + " most likely are shown. Paste the full error (with the module name) to narrow it.</p>";
      }
      keys.forEach(function (k2) { h += one(k2, t.name || t.word, seen); });
    });
    if (!h) h = "<p>Paste the error line, for example ImportError: cannot import name 'url_quote' from 'werkzeug.urls'.</p>";
    res.innerHTML = h; res.setAttribute("data-done", String(Date.now()));
  }
  document.getElementById("go").addEventListener("click", show);
  [].forEach.call(document.querySelectorAll("[data-ex]"), function (b) { b.addEventListener("click", function () { q.value = b.getAttribute("data-ex"); show(); }); });
  var u = new URLSearchParams(location.search); if (u.get("q")) { q.value = u.get("q"); show(); }
  window.PALLETS_READY = true;
})();
