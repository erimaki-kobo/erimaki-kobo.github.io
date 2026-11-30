// node check_browser.js <page dir> [screenshot prefix]
// Real browser: no horizontal overflow at 375px and 1280px, no console errors, lookup and filter work.
const { chromium } = require("playwright");
const path = require("path");
(async () => {
  const dir = path.resolve(process.argv[2]), shot = process.argv[3];
  const browser = await chromium.launch();
  let fail = 0;
  for (const width of [375, 1280]) {
    const page = await browser.newPage({ viewport: { width, height: 800 } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    await page.goto("file://" + dir + "/index.html");
    await page.fill("#q", "LLAMA_SPLIT_MODE_TENSOR not implemented for architecture 'qwen4exp'");
    await page.fill("#b", "b11000");
    await page.click("#go");
    const res = await page.innerText("#res");
    if (!/b11000 refuses qwen4exp/.test(res) || !/accepted from b11313/.test(res)) { fail++; console.log("FAIL lookup", width, res.slice(0, 200)); }
    await page.fill("#fa", "kimi");
    const shown = await page.$$eval("#at tbody tr", (rs) => rs.filter((r) => r.style.display !== "none").length);
    if (shown !== 3) { fail++; console.log("FAIL filter kimi", shown); }
    await page.fill("#fa", "");
    const rows = await page.$$eval("#at tbody tr", (rs) => rs.length);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    const ids = await page.$$eval("[id]", (es) => es.map((x) => x.id));
    const dup = ids.filter((x, i) => ids.indexOf(x) !== i);
    if (over > 0) { fail++; console.log("FAIL horizontal overflow", width, over); }
    if (dup.length) { fail++; console.log("FAIL duplicate ids", dup.slice(0, 5)); }
    if (errors.length) { fail++; console.log("FAIL console", errors.slice(0, 3)); }
    console.log("width", width, "rows", rows, "overflow", over, "errors", errors.length);
    if (shot) { await page.screenshot({ path: shot + "-" + width + ".png", fullPage: false }); }
    if (shot && width === 375) { await page.evaluate(() => document.getElementById("messages").scrollIntoView()); await page.screenshot({ path: shot + "-375-msgs.png" }); }
    await page.close();
  }
  await browser.close();
  console.log(fail ? fail + " failures" : "0 failures");
  process.exit(fail ? 1 : 0);
})();
