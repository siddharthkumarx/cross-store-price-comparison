// Media for the README and for sharing, rendered with Playwright (Chromium).
//
//   node scripts/render_media.cjs social <fonts-dir> <out.png>             1280 x 640 preview
//
// Canvas rule (owner decision, 22 Nov 2026): every image's outermost background is
// #F3F8F7; cards inside are #FFFFFF with border #E2EAE8, radius 14px. The social preview
// puts its text in a white card on the canvas. scripts/check_canvas.cjs checks it.
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [cmd, ...args] = process.argv.slice(2);

async function social(fontsDir, out) {
  const font = (f) => "data:font/woff2;base64," + fs.readFileSync(path.join(fontsDir, f)).toString("base64");
  const html = `<!doctype html><html><head><style>
    @font-face{font-family:PJ;font-weight:400;src:url(${font("plus-jakarta-sans-400.woff2")})}
    @font-face{font-family:PJ;font-weight:700;src:url(${font("plus-jakarta-sans-700.woff2")})}
    @font-face{font-family:PJ;font-weight:800;src:url(${font("plus-jakarta-sans-800.woff2")})}
    body{margin:0;width:1280px;height:640px;background:#F3F8F7;color:#0B1416;font-family:PJ;position:relative}
    .card{position:absolute;left:40px;top:40px;right:40px;bottom:40px;background:#FFFFFF;border:1px solid #E2EAE8;border-radius:14px}
    .wrap{position:absolute;left:40px;top:40px;right:40px;bottom:40px;padding:56px 72px;box-sizing:border-box;display:flex;flex-direction:column;justify-content:center;gap:24px}
    .kicker{font-weight:700;font-size:30px;color:#0B7468}
    h1{font-size:84px;line-height:1.02;margin:0;font-weight:800;letter-spacing:-.02em}
    p{font-size:36px;color:#3D4B49;margin:0;max-width:1000px;line-height:1.3}
    .foot{margin-top:18px;font-size:28px;color:#5F716E;display:flex;gap:22px}
    .bar{position:absolute;left:112px;top:84px;width:120px;height:8px;border-radius:4px;background:#0B7468}
  </style></head><body><div class="card"></div><div class="bar"></div><div class="wrap">
    <div class="kicker">Four store chains · one barcode · every day</div>
    <h1>Same product, different price</h1>
    <p>Thousands of everyday products compared across store chains: who is cheapest, and by how much.</p>
    <div class="foot"><span>SteadyData</span><span>·</span><span>steadydata.co</span></div>
  </div></body></html>`;
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 640 }, deviceScaleFactor: 1 })).newPage();
  await page.setContent(html);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: out });
  await browser.close();
}

(async () => {
  if (cmd === "social") await social(...args);
  else { console.error("usage: social"); process.exit(2); }
})();
