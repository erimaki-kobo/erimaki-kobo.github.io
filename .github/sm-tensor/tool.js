(function () {
  var D = /*DATA*/null;
  var FIRST = D.first, NEWEST = D.newest, G0 = D.guard_dead[0], G1 = D.guard_dead[1];
  var byName = {};
  D.archs.forEach(function (a) { byName[a.name.toLowerCase()] = a; });
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  function n(b) { return parseInt(String(b).replace(/^b/, ""), 10); }
  function parseBuild(s) {
    var m = /(\d{3,6})/.exec(s || "");
    return m ? parseInt(m[1], 10) : null;
  }
  // which architecture is the input about
  function parseArch(q) {
    var s = (q || "").trim(), m;
    if ((m = /architecture:? '([^']+)'/i.exec(s)) && byName[m[1].toLowerCase()]) return byName[m[1].toLowerCase()];
    if ((m = /general\.architecture\s+(?:str\s*=\s*)?['"]?([A-Za-z0-9_.-]+)/i.exec(s)) && byName[m[1].toLowerCase()]) return byName[m[1].toLowerCase()];
    if (byName[s.toLowerCase()]) return byName[s.toLowerCase()];
    if (s.length <= 60) {
      var t = s.toLowerCase().split(/[^a-z0-9_.-]+/).filter(function (x) { return byName[x]; });
      if (t.length === 1) return byName[t[0]];
    }
    return null;
  }
  function parseMsgs(q) {
    var s = (q || "").toLowerCase();
    return D.msgs.filter(function (m) { return m.keys.some(function (k) { return s.indexOf(k.toLowerCase()) >= 0; }); });
  }
  // status of an architecture at a build number
  function statusAt(a, b) {
    if (b < n(FIRST)) return {k: "pre"};
    var h = a.hist, cur = null, next = null;
    for (var i = 0; i < h.length; i++) {
      if (n(h[i][0]) <= b) cur = h[i]; else if (!next) next = h[i];
    }
    if (!cur) return {k: "unknown", next: next};
    return {k: cur[1], since: cur[0], pr: cur[2], next: next, silent: cur[1] === "refused" && b >= n(G0) && b <= n(G1)};
  }
  function pr(p) { return p ? ' (<a href="https://github.com/ggml-org/llama.cpp/pull/' + p + '">#' + p + "</a>)" : ""; }
  function histList(a) {
    return "<ul>" + a.hist.map(function (h, i) {
      var what = h[1] === "refused" ? "refused" : "accepted";
      var first = i === 0 ? (h[0] === FIRST ? "from the first build with <code>-sm tensor</code>, " + h[0] : "architecture added in " + h[0]) + ": " : "from " + h[0] + ": ";
      return "<li>" + first + "<strong>" + what + "</strong>" + (i === 0 && h[0] === FIRST ? "" : pr(h[2])) + "</li>";
    }).join("") + "</ul>";
  }
  function box(cls, head, body) { return '<div class="verdict ' + cls + '">' + head + "<span>" + body + "</span></div>"; }
  function archHtml(a, b) {
    var name = "<code>" + esc(a.name) + "</code>", out = "";
    if (b === null) {
      out += a.now === "refused"
        ? box("v-bad", "Refused in " + NEWEST, name + " is on the deny list of the newest build read. Load it with <code>-sm layer</code>.")
        : box("v-ok", "Accepted in " + NEWEST, name + " passes the architecture check of the newest build read. The mode is experimental: passing the check is not a promise that every model of this architecture runs.");
    } else {
      var st = statusAt(a, b), later;
      if (b > n(NEWEST)) out += '<p class="note">b' + b + " is newer than the data (" + NEWEST + "); showing the state at " + NEWEST + ".</p>";
      if (st.k === "pre") {
        out += box("v-bad", "b" + b + " has no -sm tensor", "<code>--split-mode tensor</code> was added in " + FIRST + ". Older builds answer <code>invalid value</code>.");
      } else if (st.k === "unknown") {
        out += box("v-bad", "b" + b + " does not know this architecture", name + " was added in " + st.next[0] + pr(st.next[2]) + ". Older builds fail earlier, with <code>unknown model architecture</code>, in any split mode.");
      } else if (st.k === "accepted") {
        later = st.next && st.next[1] === "refused" ? " Newer builds refuse it from " + st.next[0] + pr(st.next[2]) + "." : "";
        out += box("v-ok", "b" + b + " accepts " + esc(a.name), "The architecture check passes (since " + st.since + ")." + later + " Other startup checks still apply: see the message table.");
      } else if (st.silent) {
        later = st.next && st.next[1] === "accepted" ? " It is accepted from " + st.next[0] + pr(st.next[2]) + "." : "";
        out += box("v-load", "b" + b + ": on the deny list, but this build does not print the error", name + " is refused (since " + st.since + "), but in " + G0 + " to " + G1 + " the check runs before the device list exists and never fires. The load continues into code that was not written for this architecture. Use <code>-sm layer</code>." + later);
      } else {
        later = st.next && st.next[1] === "accepted" ? " It is accepted from " + st.next[0] + pr(st.next[2]) + "." : " No build up to " + NEWEST + " accepts it.";
        if (st.next && st.next[1] === "refused") later = "";
        out += box("v-bad", "b" + b + " refuses " + esc(a.name), "<code>LLAMA_SPLIT_MODE_TENSOR not implemented for architecture '" + esc(a.name) + "'</code> (on the deny list since " + st.since + "). Use <code>-sm layer</code>." + later);
      }
    }
    return out + "<p>History of " + name + ":</p>" + histList(a) + (a.note ? '<p class="note">Source comment on the deny-list entry: ' + esc(a.note) + "</p>" : "");
  }
  function msgHtml(m, b) {
    var when = m.gone ? "from " + m.first + " up to, not including, " + m.gone : "from " + m.first, inb = "";
    if (b !== null) {
      var has = b >= n(m.first) && (!m.gone || b < n(m.gone));
      inb = " " + (has ? "Your build b" + b + " contains it." : "Your build b" + b + " does not contain this text.");
    }
    return '<div class="verdict ' + (m.kind === "warning" ? "v-load" : "v-bad") + '"><code>' + esc(m.text) + "</code><span>" + m.kind + ", in the source " + when + "." + inb + " " + m.fix + "</span></div>";
  }
  function run() {
    var q = document.getElementById("q").value, b = parseBuild(document.getElementById("b").value);
    var res = document.getElementById("res"), status = document.getElementById("status");
    var a = parseArch(q), ms = parseMsgs(q), out = "";
    status.innerHTML = "";
    if (!q.trim()) { res.innerHTML = ""; status.innerHTML = "Type an architecture name or paste an error line."; return; }
    if (a) out += archHtml(a, b);
    ms.forEach(function (m) { if (!(a && m.id === "arch")) out += msgHtml(m, b); });
    if (!out) status.innerHTML = "No architecture name or known message found. The name is the value of general.architecture in the GGUF, for example qwen35moe.";
    res.innerHTML = out;
  }
  function filter() {
    var f = document.getElementById("fa").value.trim().toLowerCase(), rows = document.getElementById("at").rows || [], shown = 0;
    for (var i = 1; i < rows.length; i++) {
      var ok = !f || rows[i].getAttribute("data-k").indexOf(f) >= 0;
      rows[i].style.display = ok ? "" : "none";
      if (ok) shown++;
    }
    document.getElementById("fc").innerHTML = shown + " shown";
  }
  document.getElementById("go").addEventListener("click", run);
  document.getElementById("q").addEventListener("input", run);
  document.getElementById("b").addEventListener("input", run);
  document.getElementById("fa").addEventListener("input", filter);
  window.__smTensor = {parseArch: parseArch, parseMsgs: parseMsgs, statusAt: statusAt, parseBuild: parseBuild, run: run, data: D};
})();
