const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1800 }, deviceScaleFactor: 1 });
  await page.goto('https://commonweave.earth/', { waitUntil: 'networkidle', timeout: 60000 });
  await page.screenshot({ path: process.argv[2], fullPage: true });
  const text = await page.locator('body').innerText({ timeout: 10000 });
  console.log(JSON.stringify({
    title: await page.title(),
    hasWorkingDbCaveat: text.includes('149,507 organizations') && text.includes('29,422 mapped rows') && text.includes('158 countries'),
    hasTierCaveat: text.includes('Tier A entries are manually reviewed') && text.includes('Tier B is registry-backed') && text.includes('Tier C is inferred'),
    hasRawX: /\bX\b/.test(text),
    screenshot: process.argv[2]
  }, null, 2));
  await browser.close();
})();
