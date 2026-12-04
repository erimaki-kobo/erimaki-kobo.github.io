// node check_browser.js <index.html> [screenshot dir]   (Playwright; the page is opened from the file)
const { chromium } = require("playwright");
const path = require("path");
(async () => {
  const file = "file://" + path.resolve(process.argv[2]);
  const shots = process.argv[3];
  const browser = await chromium.launch();
  let fail = 0;
  for (const width of [375, 1280]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    await page.goto(file);
    for (const ex of ["bytelevel-bpe", "legacy-metaspace-unigram", "space-tokens-bpe", "split-ignore-merges-bpe"]) {
      await page.click("button[data-ex='" + ex + "']");
      await page.selectOption("#ver", "0.19.1");
      await page.fill("#err", "Exception: data did not match any variant of untagged enum ModelWrapper at line 757443 column 3");
      const txt = await page.textContent("#out");
      if (!/Which tokenizers releases read this file/.test(txt)) { fail++; console.log("FAIL no result", width, ex); }
      const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (over > 0) { fail++; console.log("FAIL horizontal overflow", width, ex, over); }
      if (shots && ex === "bytelevel-bpe") await page.screenshot({ path: path.join(shots, "w" + width + ".png"), fullPage: false });
    }
    await page.click("button[data-ex='bytelevel-bpe']");
    await page.click("button[data-fix='strings']");
    const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#dl")]);
    const p = await dl.path();
    const conv = JSON.parse(require("fs").readFileSync(p, "utf8"));
    if (typeof conv.model.merges[0] !== "string") { fail++; console.log("FAIL download is not converted"); }
    await page.fill("#src", "");
    await page.selectOption("#ver", "");
    const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (over > 0) { fail++; console.log("FAIL horizontal overflow (static page)", width, over); }
    if (errors.length) { fail++; console.log("FAIL console errors", width, errors.slice(0, 3)); }
    await page.close();
  }
  await browser.close();
  console.log(fail ? fail + " FAILURES" : "browser ok");
  process.exit(fail ? 1 : 0);
})();
