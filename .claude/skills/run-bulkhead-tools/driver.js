// Drive the website in headless Chromium. Usage: node driver.js [screenshot-dir]
// Serves site/ itself; exits non-zero on page errors, broken local links or wrong output.
const { chromium } = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");
const assert = require("assert/strict");

const site = path.resolve(__dirname, "../../../site");
const out = path.resolve(process.argv[2] || "/tmp/bulkhead-shots");
const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript" };

const server = http.createServer((req, res) => {
  const name = req.url.split(/[?#]/)[0].slice(1) || "index.html";
  const file = path.join(site, name);
  if (!file.startsWith(site + path.sep) || !fs.existsSync(file)) return res.writeHead(404).end();
  res.writeHead(200, { "content-type": types[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
});

(async () => {
  fs.mkdirSync(out, { recursive: true });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch();
  const errors = [];
  try {
    for (const [name, width] of [["desktop", 1280], ["mobile", 390]]) {
      const page = await browser.newPage({ viewport: { width, height: 800 } });
      page.on("pageerror", (e) => errors.push(String(e)));
      page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
      page.on("response", (r) => r.status() >= 400 && !r.url().endsWith("favicon.ico") && errors.push(`${r.status()} ${r.url()}`));

      await page.goto(base);
      await page.click("summary >> nth=0");
      assert.ok(await page.isVisible("details[open] p"), "FAQ did not open");
      await page.screenshot({ path: `${out}/${name}-home.png`, fullPage: true });

      await page.click('a[href="calculator.html"] >> nth=-1');
      await page.waitForURL("**/calculator.html");
      assert.equal(await page.textContent("#out-baseline"), "$21,600");
      await page.fill("input[name=tasksPerMonth]", "1000");
      assert.equal(await page.textContent("#out-baseline"), "$432");
      await page.screenshot({ path: `${out}/${name}-calculator.png`, fullPage: true });

      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      assert.ok(overflow <= 0, `${name}: page overflows by ${overflow}px`);
      await page.close();
    }
    // A favicon 404 also logs a console error without a URL; real 404s are caught above.
    const real = errors.filter((e) => !e.startsWith("Failed to load resource"));
    assert.deepEqual(real, []);
    console.log(`OK: site. Screenshots in ${out}`);
  } finally {
    await browser.close();
    server.close();
  }
})().catch((e) => { console.error(e.message); process.exit(1); });
