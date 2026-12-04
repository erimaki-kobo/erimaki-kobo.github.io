// Usage: node check_browser.js <base url>   (serve the site root, which has en/flask-werkzeug-jinja2-removed-name-lookup/)
// Expected strings were written by hand from the probe output and the projects' deprecation messages, not from the page's script.
const { chromium } = require(process.env.PW || "playwright");
const BASE = process.argv[2], PATH = "/en/flask-werkzeug-jinja2-removed-name-lookup/";
const cases = [
  ["url_quote", "ImportError: cannot import name 'url_quote' from 'werkzeug.urls'", ["werkzeug.urls.url_quote", "Removed in Werkzeug 3.0.0", "urllib.parse.quote", "werkzeug<3.0.0", "0.14 to 2.3.8"]],
  ["escape", "ImportError: cannot import name 'escape' from 'jinja2'", ["Removed in Jinja2 3.1.0", "markupsafe.escape", "Flask 1.1.0 to 1.1.2"]],
  ["soft_unicode", "ImportError: cannot import name 'soft_unicode' from 'markupsafe'", ["Removed in MarkupSafe 2.1.0", "soft_str"]],
  ["json", "ImportError: cannot import name 'json' from 'itsdangerous'", ["Removed in ItsDangerous 2.1.0", "our note"]],
  ["flask Markup", "ImportError: cannot import name 'Markup' from 'flask'", ["Removed in Flask 3.0.0", "markupsafe.Markup", "warns on access"]],
  ["is_xhr", "AttributeError: 'Request' object has no attribute 'is_xhr'", ["Removed in Werkzeug 1.0.0", "X-Requested-With"]],
  ["alive", "ImportError: cannot import name 'ContextVar' from 'werkzeug.local'", ["Not removed", "First in Werkzeug 2.0.0"]],
  ["pins", "flask==1.1.2", ["itsdangerous<2.1, jinja2<3.1, werkzeug<2.1", "On Python 3.13"]],
];
(async () => {
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const errs = []; let fail = 0, n = 0;
  for (const w of [1200, 375]) {
    const p = await b.newPage({ viewport: { width: w, height: 900 } });
    p.on("pageerror", e => errs.push(String(e)));
    p.on("response", r => { if (r.status() >= 400 && !r.url().endsWith("favicon.ico")) errs.push(r.status() + " " + r.url()); });
    await p.goto(BASE + PATH, { waitUntil: "load" });
    await p.waitForFunction(() => window.PALLETS_READY);
    const st = await p.evaluate(() => ({ h1: document.querySelectorAll("h1").length, tables: document.querySelectorAll("table.flt").length,
      ld: JSON.parse(document.querySelector('script[type="application/ld+json"]').textContent)["@graph"].map(x => x["@type"]).join(","),
      over: document.documentElement.scrollWidth - document.documentElement.clientWidth }));
    if (st.h1 !== 1 || st.tables !== 5 || st.ld !== "TechArticle,WebApplication,Dataset,FAQPage,BreadcrumbList" || st.over > 0) { fail++; console.log("FAIL static", w, st); }
    for (const [name, q, want] of cases) {
      n++;
      const prev = await p.evaluate(() => document.getElementById("res").getAttribute("data-done"));
      await p.fill("#q", q); await p.click("#go");
      await p.waitForFunction(x => document.getElementById("res").getAttribute("data-done") !== x, prev);
      const t = (await p.evaluate(() => document.getElementById("res").innerText)).replace(/\s+/g, " ");
      const miss = want.filter(x => !t.includes(x));
      const over = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (miss.length || over > 0) { fail++; console.log("FAIL", w, name, { miss, over }, "|", t.slice(0, 600)); }
    }
    for (const ex of await p.$$("[data-ex]")) {
      const prev = await p.evaluate(() => document.getElementById("res").getAttribute("data-done"));
      await ex.click();
      await p.waitForFunction(x => document.getElementById("res").getAttribute("data-done") !== x, prev);
      if (!/Removed in|Not removed|Pin:/.test(await p.evaluate(() => document.getElementById("res").innerText))) { fail++; console.log("FAIL example", w); }
    }
    await p.evaluate(() => [].forEach.call(document.querySelectorAll("details"), d => { d.open = true; }));
    if (await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth) > 0) { fail++; console.log("FAIL overflow with all tables open", w); }
    await p.close();
  }
  const p = await b.newPage();
  await p.goto(BASE + PATH + "?q=" + encodeURIComponent("from jinja2 import Markup"), { waitUntil: "load" });
  await p.waitForFunction(() => document.getElementById("res").getAttribute("data-done"));
  if (!(await p.evaluate(() => document.getElementById("res").innerText)).includes("markupsafe.Markup")) { fail++; console.log("FAIL deep link"); }
  const j = await p.evaluate(async () => (await fetch("pallets_names.json")).ok);
  if (!j) { fail++; console.log("FAIL pallets_names.json"); }
  await b.close();
  if (errs.length) { fail++; console.log("page errors", errs.slice(0, 5)); }
  console.log(fail ? "FAILED " + fail : "ALL PASS (" + n + " lookups, 2 widths, example buttons, all tables open, deep link)");
  process.exit(fail ? 1 : 0);
})();
