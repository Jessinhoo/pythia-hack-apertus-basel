// Export the pitch deck to PDF (1920x1080 per slide).
//   node docs/pitch/export.js [out.pdf] [--png]   default: Pythia_Pitch.pdf in the repo root
// Needs Playwright with Chromium (npm i -D playwright && npx playwright install chromium).
const path = require('path');
const { chromium } = require('playwright');

(async () => {
  const args = process.argv.slice(2).filter((a) => !a.startsWith('--'));
  const out = args[0] || path.join(__dirname, '..', '..', 'Pythia_Pitch.pdf');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  await page.goto('file://' + path.join(__dirname, 'deck.html'), { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({ path: out, width: '1920px', height: '1080px', printBackground: true, preferCSSPageSize: true });
  if (process.argv.includes('--png')) {  // one PNG per slide, for a quick look
    const slides = await page.$$('.slide');
    for (let i = 0; i < slides.length; i++) await slides[i].screenshot({ path: out.replace(/\.pdf$/, `_${i + 1}.png`) });
  }
  await browser.close();
  console.log('written', out);
})();
