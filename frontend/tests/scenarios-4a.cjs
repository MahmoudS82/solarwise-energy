const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
(async () => {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'chrome', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } });
    const errors = []; page.on('pageerror', e => errors.push(e.message));
    await page.goto((process.env.OVERVIEW_URL || 'http://127.0.0.1:4173') + '/#scenarios');
    await page.getByRole('heading', { name: 'Create from a protected baseline' }).waitFor();
    const name = `Browser QA 4A ${Date.now()}`;
    await page.getByLabel('New scenario name', { exact: true }).fill(name);
    await page.getByRole('button', { name: 'Create custom scenario', exact: true }).click();
    await page.getByText('Custom scenario created. Save edits before recalculating.', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Recalculate saved scenario', exact: true }).click();
    await page.getByText('Saved revision recalculated.', { exact: true }).waitFor();
    const firstBill = await page.locator('.scenario-totals strong').first().innerText();
    await page.getByLabel('Added rooftop sizing mode', { exact: true }).selectOption('capacity');
    await page.getByLabel('Added rooftop capacity override (kWp)', { exact: true }).fill('140');
    assert(await page.getByRole('button', { name: 'Recalculate saved scenario', exact: true }).isDisabled());
    await page.getByRole('button', { name: 'Save revision', exact: true }).click();
    await page.getByText('New revision saved. Previous results are stale until recalculated.', { exact: true }).waitFor();
    assert((await page.locator('.custom-results').innerText()).includes('Stale'));
    await page.getByRole('button', { name: 'Recalculate saved scenario', exact: true }).click();
    await page.getByText('Saved revision recalculated.', { exact: true }).waitFor();
    assert.notEqual(await page.locator('.scenario-totals strong').first().innerText(), firstBill);
    await page.reload();
    await page.getByRole('button').filter({ hasText: name }).click();
    await page.getByLabel('Scenario name', { exact: true }).waitFor();
    assert.equal(await page.getByLabel('Added rooftop capacity override (kWp)', { exact: true }).inputValue(), '140');
    assert((await page.locator('.custom-results').innerText()).includes('Current saved revision'));
    fs.mkdirSync(path.join(__dirname, '../test-results'), { recursive: true });
    await page.screenshot({ path: path.join(__dirname, '../test-results/scenarios-4a.png'), fullPage: true });
    assert.deepEqual(errors, []);
    console.log('4A browser PASS: create, edit, version/save, stale, recalculate, page reload/reopen, no runtime errors');
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
