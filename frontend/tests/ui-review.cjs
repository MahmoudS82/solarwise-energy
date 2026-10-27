// Actual Python data/FX cache; one clearly labelled source-change UI fixture.
const {chromium}=require('playwright');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'chrome',headless:true});const checks=[],dir=path.join(__dirname,'../test-results');fs.mkdirSync(dir,{recursive:true});
 try{
  const page=await browser.newPage({viewport:{width:1512,height:1080}}),errors=[],overviewRequests=[];
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(new URL(r.url()).pathname==='/api/overview')overviewRequests.push(r.url());});
  const url=process.env.OVERVIEW_URL||'http://127.0.0.1:4173';
  await page.goto(url+'/#load');await page.getByTestId('load-energy').waitFor();assert.equal(overviewRequests.length,0);
  assert.equal(await page.locator('.quality-definitions>div').count(),4);
  const response=page.waitForResponse(r=>r.url().includes('/api/overview?')&&r.status()===200);
  await page.getByRole('link',{name:'Overview',exact:true}).click();const original=await (await response).json();
  await page.getByText('Calculation service connected',{exact:true}).waitFor();assert.equal(original.hours.length,24);
  assert(original.hours.every(h=>h.floor_sources.length===7));assert.match(original.source.sha256,/^[a-f0-9]{64}$/);
  checks.push('No hidden Overview request; opening it fetches Python data, while original source flags remain in API and Load Analysis');
  const fxResponse=page.waitForResponse(r=>r.url().includes('/api/fx/display?currency=EGP'));
  await page.getByLabel('Display currency',{exact:true}).selectOption('EGP');const fx=await (await fxResponse).json();assert.equal(fx.currency,'EGP',fx.message);
  const expected='EGP '+new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}).format(original.accounting.building_bill_thb*fx.thb_rate);
  await page.locator('#overview .ledger').getByText(expected,{exact:true}).first().waitFor();
  const body=await page.locator('body').innerText();
  for(const text of ['Source, data quality & baseline assumptions','Rates by Frankfurter','FX snapshot provenance','Current-rate display conversion; not historical accounting or a future FX forecast.'])assert(!body.includes(text),text+' should be removed');
  assert.equal(await page.locator('.source-panel,.fx-provenance').count(),0);
  assert.equal(await page.getByRole('heading',{name:'Annual scenario comparison',exact:true}).count(),1);
  assert.equal(await page.getByRole('navigation').getByRole('link').count(),7);
  await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(dir,'clean-overview-desktop.png'),fullPage:true});await page.screenshot({path:path.join(dir,'clean-overview-desktop-viewport.png')});
  checks.push('Requested source/FX blocks removed in EGP; selector, building bill, navigation and core Overview retained');
  await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  assert(await page.locator('#overview .stat strong').evaluateAll(values=>values.every(v=>v.scrollWidth<=v.clientWidth+1)),'Mobile stat text must fit its card');
  for(const name of ['Overview','Solar explorer','Economics','Load analysis','Battery EMS','Live loads','Scenarios & EMS'])assert.equal(await page.getByRole('navigation').getByRole('link',{name,exact:true}).count(),1);
  await page.screenshot({path:path.join(dir,'clean-overview-mobile.png'),fullPage:true});await page.screenshot({path:path.join(dir,'clean-overview-mobile-viewport.png')});
  checks.push('Desktop/mobile inspected; compact FX header, accessible icon navigation and no horizontal overflow at 390px');
  await page.getByRole('link',{name:'Load analysis',exact:true}).click();await page.getByTestId('load-energy').waitFor();
  const beforeReturn=overviewRequests.length;
  await page.route('**/api/overview?*',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:{code:'source_changed',message:'TEST FIXTURE: source changed while visiting another view'}})}));
  await page.getByRole('link',{name:'Overview',exact:true}).click();await page.getByText('Source changed — results are stale',{exact:true}).waitFor();
  assert(overviewRequests.length>beforeReturn);assert((await page.getByRole('alert').innerText()).includes('Previous results shown'));
  await page.unroute('**/api/overview?*');await page.getByRole('button',{name:'Try again',exact:true}).click();await page.getByText('Calculation service connected',{exact:true}).waitFor();
  checks.push('Returning to Overview revalidates source; labelled changed-source fixture stays explicit, real retry restores results');
  await page.getByLabel('Display currency',{exact:true}).selectOption('THB');
  const native='THB '+new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}).format(original.accounting.building_bill_thb);
  await page.locator('#overview .ledger').getByText(native,{exact:true}).first().waitFor();
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(dir,'ui-review-checks.json'),JSON.stringify({passed:true,checks,fx_snapshot_id:fx.snapshot.id,fx_status:fx.status},null,2));console.log('UI review PASS: '+checks.join('; '));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
