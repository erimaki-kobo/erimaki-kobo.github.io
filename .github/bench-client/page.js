(function () {
  "use strict";
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
  function ms(x) { return Math.abs(x) >= 1000 ? (x / 1000).toFixed(1) + " s" : (Math.abs(x) >= 20 ? x.toFixed(0) : x.toFixed(1)) + " ms"; }
  function verdict(added, ach) {
    if (!(isFinite(added) && isFinite(ach))) return null;
    if (added <= 5 && ach >= 0.95) return ["p-ok", "keeps up"];
    if (ach < 0.8) return ["p-bad", "under-delivers concurrency: throughput and latency describe the client"];
    if (added > 50) return ["p-bad", "adds a lot of TTFT"];
    return ["p-warn", "adds measurable TTFT"];
  }
  function lookup() {
    var c = document.getElementById("cl").value, n = document.getElementById("cc").value, out = document.getElementById("out");
    var r = D[c] && D[c][n];
    if (!r) { out.innerHTML = "<p>No measurement for this combination.</p>"; return; }
    var v = verdict(r[2], r[4]);
    var h = "<p class='verdict'><span class='pill " + v[0] + "'>" + esc(v[1]) + "</span></p>";
    h += "<table class='res'><tbody>" +
      "<tr><td>Tool's median TTFT</td><td>" + ms(r[0]) + "</td></tr>" +
      "<tr><td>Server's median TTFT</td><td>" + ms(r[1]) + " (configured 50 ms)</td></tr>" +
      "<tr><td>Added by the client</td><td>+" + ms(r[2]) + " median, +" + ms(r[3]) + " p99</td></tr>" +
      "<tr><td>Really in flight</td><td>" + Math.round(r[4] * 100) + "% of " + esc(n) + " (" + Math.round(r[4] * n) + ")</td></tr>" +
      "<tr><td>Reported TPOT / ITL</td><td>" + r[5].toFixed(2) + " ms (true value 20 ms)</td></tr>" +
      "</tbody></table>";
    if (r[6]) h += "<p class='det'>The mock server fell behind in at least one run of this cell, so part of the number may be the server.</p>";
    if (c === "guidellm-0.8.1") h += "<p class='det'>guidellm shared the server's CPU core in this test (it sent nothing when pinned to one core).</p>";
    if (c === "aiperf-0.14.0") h += "<p class='det'>aiperf ran with 1 worker process, its default on a 2-vCPU machine; more cores give it more workers.</p>";
    h += "<p class='det'>One client CPU core, 2-vCPU VM, medians of 3 runs. A faster core moves every limit up.</p>";
    out.innerHTML = h;
  }
  function num(id) { var x = parseFloat(String(document.getElementById(id).value).replace(",", ".")); return x; }
  function check() {
    var t = num("y-ttft"), n = num("y-conc"), s = num("s-ttft"), f = num("s-inf"), out = document.getElementById("out2");
    if (!(t >= 0 && s >= 0 && n > 0 && f >= 0)) { out.innerHTML = "<p class='det'>Enter four positive numbers.</p>"; return; }
    var added = t - s, ach = f / n, v = verdict(added, ach);
    out.innerHTML = "<p class='verdict'><span class='pill " + v[0] + "'>" + esc(v[1]) + "</span></p>" +
      "<p>Your client added <strong>" + (added >= 0 ? "+" : "") + ms(added) + "</strong> to the median TTFT and kept <strong>" +
      Math.round(ach * 100) + "%</strong> of the requested concurrency in flight.</p>" +
      (added < -1 ? "<p class='det'>A tool TTFT below the server's usually means the two numbers come from different runs, or the tool starts its clock after sending.</p>" : "");
  }
  var cl = document.getElementById("cl"), cc = document.getElementById("cc");
  Object.keys(D).forEach(function (k) { var o = document.createElement("option"); o.value = k; o.textContent = LABEL[k]; cl.appendChild(o); });
  LEVELS.forEach(function (n) { var o = document.createElement("option"); o.value = String(n); o.textContent = String(n); cc.appendChild(o); });
  cl.value = "vllm-bench-0.34.0"; cc.value = "256";
  cl.addEventListener("change", lookup); cc.addEventListener("change", lookup);
  ["y-ttft", "y-conc", "s-ttft", "s-inf"].forEach(function (k) { document.getElementById(k).addEventListener("input", check); });
  lookup(); check();
  if (typeof module !== "undefined") module.exports = {verdict: verdict, lookup: lookup, check: check};
})();
