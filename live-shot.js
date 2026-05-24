const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1200 }, deviceScaleFactor: 1 });
  await page.goto('https://commonweave.earth/', { waitUntil: 'networkidle', timeout: 60000 });
  await page.screenshot({ path: 'C:/Users/simon/.openclaw/workspace/commonweave/commonweave-earth-live-2026-05-04.png', fullPage: true });
  const text = await page.locator('body').innerText({ timeout: 10000 });
  console.log(JSON.stringify({
    url: page.url(),
    title: await page.title(),
    hasPublicSnapshot: text.includes('public snapshot'),
    hasTierAReserved: text.includes('Tier A is reserved'),
    hasGeocoded: text.includes('geocoded coordinates'),
    screenshot: 'C:/Users/simon/.openclaw/workspace/commonweave/commonweave-earth-live-2026-05-04.png'
  }, null, 2));
  await browser.close();
})();
