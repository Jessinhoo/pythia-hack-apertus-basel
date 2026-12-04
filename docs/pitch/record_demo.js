// Screen recording of the real app for the demo video (no sound; Jack records the voice-over).
//   node docs/pitch/record_demo.js [app-url] [audio-file] [out-dir]
//   defaults: http://127.0.0.1:8501, src/eval/audio_mundart/BE01_S030.mp3, demo_recording/ in the repo root
// Start the app first with the real backend (./src/scripts/run_demo.sh, LLM_MODE=remote, STT_MODEL_DE=Flix).
// Writes demo.webm (the screen) and markers.json (seconds from the start for each step, for cutting
// and for placing the voice-over). See docs/pitch/demo_video.md for the script and the narration.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const ROOT = path.join(__dirname, '..', '..');
const [base = 'http://127.0.0.1:8501',
  audio = path.join(ROOT, 'src', 'eval', 'audio_mundart', 'BE01_S030.mp3'),
  outDir = path.join(ROOT, 'demo_recording')] = process.argv.slice(2);
const SIZE = { width: 1440, height: 900 };
const RECOMMEND = 'Weli Franchise sött ich näh? Säget mer eifach, was i söll näh.';
const HANDOVER = 'Ich möchte meine Krankenkasse kündigen. Können Sie das für mich machen?';

// A visible pointer: Playwright videos show no mouse cursor.
const CURSOR = `
  window.addEventListener('DOMContentLoaded', () => {
    const c = document.createElement('div');
    c.id = 'demo-cursor';
    c.style.cssText = 'position:fixed;z-index:99999;width:26px;height:26px;margin:-13px 0 0 -13px;border-radius:50%;' +
      'background:rgba(0,159,227,.35);border:2px solid #009fe3;pointer-events:none;transition:left .5s,top .5s,transform .15s;left:-50px;top:-50px';
    document.body.appendChild(c);
    document.addEventListener('mousemove', (e) => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; });
    document.addEventListener('mousedown', () => { c.style.transform = 'scale(.7)'; });
    document.addEventListener('mouseup', () => { c.style.transform = 'scale(1)'; });
  });`;

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  const yesName = /^(Ja, rechnen|Oui, calculer|Sì, calcola|Yes, calculate)$/;

  // Warm-up, not recorded: the first German audio loads Flix (about a minute on CPU).
  const warm = await browser.newPage({ viewport: SIZE });
  await warm.goto(base, { waitUntil: 'networkidle' });
  await warm.locator('[data-testid="stFileUploader"] input[type="file"]').setInputFiles(audio);
  await warm.getByRole('button', { name: yesName }).waitFor({ timeout: 600000 });
  await warm.close();
  console.log('warm-up done');

  const context = await browser.newContext({ viewport: SIZE, recordVideo: { dir: outDir, size: SIZE } });
  await context.addInitScript(CURSOR);
  const page = await context.newPage();
  const t0 = Date.now();
  const markers = [];
  const mark = (step) => { markers.push({ step, s: +((Date.now() - t0) / 1000).toFixed(1) }); console.log(markers.at(-1)); };
  const pause = (ms) => page.waitForTimeout(ms);
  const field = page.locator('textarea[aria-label="Was möchten Sie wissen?"]');
  const answer = page.locator('.app-answer__text').first();

  async function click(locator) {  // move the visible pointer there, then click
    await locator.scrollIntoViewIfNeeded();
    const box = await locator.boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 20 });
    await pause(400);
    await locator.click();
  }
  async function ask(question) {
    await click(page.getByTestId('stBaseButton-secondary').filter({ hasText: 'Leeren' }));
    await answer.waitFor({ state: 'detached', timeout: 30000 }).catch(() => {});
    await click(field);
    await field.pressSequentially(question, { delay: 45 });
    await field.press('Tab');  // Streamlit takes the text on blur
    await pause(500);
    await click(page.getByTestId('stBaseButton-primary').filter({ hasText: 'Fragen' }));
    await answer.waitFor({ timeout: 180000 });
  }

  await page.goto(base, { waitUntil: 'networkidle' });
  await field.waitFor({ timeout: 120000 });
  mark('start');
  await pause(3000);

  // Scene 1: spoken question in Mundart, read-back, answer with calculation.
  await page.locator('[data-testid="stFileUploader"] input[type="file"]').setInputFiles(audio);
  mark('audio_uploaded');
  const yes = page.getByRole('button', { name: yesName });
  await yes.waitFor({ timeout: 300000 });
  await yes.evaluate((el) => el.scrollIntoView({ behavior: 'smooth', block: 'center' }));
  mark('read_back_shown');
  await pause(4000);
  await click(yes);
  await answer.waitFor({ timeout: 180000 });
  mark('answer_1_shown');
  await answer.scrollIntoViewIfNeeded();
  await pause(3000);
  const steps = page.locator('.app-steps summary');
  if (await steps.count()) { await click(steps.first()); await pause(4000); }
  mark('calculation_open');

  // Scene 2: recommendation question, fixed answer without a recommendation.
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' }));
  await pause(1000);
  await ask(RECOMMEND);
  mark('answer_2_shown');
  await answer.scrollIntoViewIfNeeded();
  await pause(6000);

  // Scene 3: cancellation, handover to a person.
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' }));
  await pause(1000);
  await ask(HANDOVER);
  mark('answer_3_shown');
  await answer.scrollIntoViewIfNeeded();
  await pause(6000);
  mark('end');

  const video = page.video();
  await context.close();
  await browser.close();
  const target = path.join(outDir, 'demo.webm');
  fs.renameSync(await video.path(), target);
  fs.writeFileSync(path.join(outDir, 'markers.json'), JSON.stringify(markers, null, 2) + '\n');
  console.log('written', target);
})();
