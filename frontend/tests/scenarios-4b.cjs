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
    const name = `Browser QA 4B ${Date.now()}`;
    await page.getByLabel('New scenario name', { exact: true }).fill(name);
    await page.getByRole('button', { name: 'Create custom scenario', exact: true }).click();
    await page.getByText('Custom scenario created. Save edits before recalculating.', { exact: true }).waitFor();
    // Keep this milestone-4 bill regression in its explicit compatibility mode.
    await page.getByLabel('Economics mode', { exact: true }).selectOption('workbook_compatible');
    await page.getByRole('button', { name: 'Load hypothetical design example', exact: true }).click();
    await page.getByLabel('Connection mode', { exact: true }).selectOption('separate_export_meter');
    await page.getByRole('button', { name: 'Generate hypothetical production', exact: true }).click();
    await page.getByText('Hypothetical production — not measured or PVGIS', { exact: true }).waitFor();
    async function saveAndCalculate() {
      await page.getByRole('button', { name: 'Save revision', exact: true }).click();
      await page.getByText('New revision saved. Previous results are stale until recalculated.', { exact: true }).waitFor();
      const response = page.waitForResponse(r => r.url().endsWith('/calculate') && r.request().method() === 'POST');
      await page.getByRole('button', { name: 'Recalculate saved scenario', exact: true }).click();
      const payload = await (await response).json();
      await page.getByText('Saved revision recalculated.', { exact: true }).waitFor();
      return payload;
    }
    let item = await saveAndCalculate();
    assert.equal(item.last_result.summary.accounting.connection_mode, 'separate_export_meter');
    assert.equal(item.last_result.summary.accounting.plant_sales_revenue_thb, null);
    assert.equal(item.last_result.summary.accounting.plant_operating_costs_thb, null);
    assert((await page.locator('.custom-ledger').innerText()).includes('Unavailable / missing'));
    assert((await page.locator('.scenario-totals').first().innerText()).includes('9,409,067.95'));
    const separateImport = item.last_result.summary.annual.import_kwh;
    for (const [label, value] of [['Plant sale price (THB/kWh)', '2'], ['Plant sales tax fraction', '0'], ['Plant installed capex (THB)', '1000000'], ['Plant annual O&M (THB)', '10000'], ['Plant annual land lease (THB)', '1000'], ['Plant annual connection / service costs (THB)', '500']]) {
      await page.getByLabel(label, { exact: true }).fill(value);
    }
    await page.getByLabel('Sale-price status', { exact: true }).selectOption('hypothetical');
    await page.getByLabel('Cost status', { exact: true }).selectOption('hypothetical');
    item = await saveAndCalculate();
    assert(item.last_result.summary.accounting.plant_sales_revenue_thb > 0);
    await page.getByLabel('Connection mode', { exact: true }).selectOption('behind_building_meter');
    await page.getByLabel('Shared building-meter export limit (kW)', { exact: true }).fill('0');
    item = await saveAndCalculate();
    assert.equal(item.last_result.summary.annual.export_kwh, 0);
    assert(item.last_result.summary.annual.import_kwh < separateImport);
    assert.equal(item.last_result.summary.accounting.plant_revenue_already_in_building_bill, true);
    assert((await page.locator('.custom-results').innerText()).includes('without subtracting revenue again'));
    // Deliberately synthetic test file: constant AC output, never a measurement.
    const csv = ['timestamp,power_kw_per_kwp,quality_flag'];
    const start = Date.parse('2018-12-31T17:00:00Z');
    for (let i = 0; i < 8760; i++) csv.push(`${new Date(start + i * 3600000).toISOString()},0.4,browser_test_simulation`);
    await page.getByLabel('Hourly production CSV', { exact: true }).setInputFiles({ name: 'browser-qa-synthetic.csv', mimeType: 'text/csv', buffer: Buffer.from(csv.join('\n')) });
    await page.getByLabel('Production classification', { exact: true }).selectOption('simulation');
    await page.getByLabel('Inverter clipping in file', { exact: true }).selectOption('ac_after_inverter_limit');
    await page.getByLabel('Production reference / assumptions', { exact: true }).fill('Browser QA synthetic constant profile, not measurements');
    await page.getByRole('button', { name: 'Validate and import CSV', exact: true }).click();
    await page.getByText('User-supplied simulation — not measurements', { exact: true }).waitFor();
    item = await saveAndCalculate();
    assert.equal(item.last_result.summary.ground.production.kind, 'user_hourly_file');
    assert.equal(item.last_result.summary.assets.find(a => a.id === 'ground_plant').inverter_clipping_kwh, null);
    fs.mkdirSync(path.join(__dirname, '../test-results'), { recursive: true });
    await page.screenshot({ path: path.join(__dirname, '../test-results/scenarios-ground-desktop.png'), fullPage: true });
    await page.locator('.ground-controls').screenshot({ path: path.join(__dirname, '../test-results/scenarios-ground-controls.png') });
    await page.locator('.custom-results').screenshot({ path: path.join(__dirname, '../test-results/scenarios-ground-results.png') });
    await page.setViewportSize({ width: 390, height: 844 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.screenshot({ path: path.join(__dirname, '../test-results/scenarios-ground-mobile.png'), fullPage: true });
    await page.reload();
    await page.getByRole('button').filter({ hasText: name }).click();
    await page.getByLabel('Connection mode', { exact: true }).waitFor();
    assert.equal(await page.getByLabel('Connection mode', { exact: true }).inputValue(), 'behind_building_meter');
    assert.equal(await page.getByLabel('Shared building-meter export limit (kW)', { exact: true }).inputValue(), '0');
    assert.deepEqual(errors, []);
    console.log('4B browser PASS: hypothetical source, CSV import with included clipping, missing economics, explicit costs, both connection modes, stale/save/recalculate, zero shared export, reopen, mobile layout');
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
