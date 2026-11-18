// Real Python results through tools.preview_services; no claim of hosted Vercel QA.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'chrome',headless:true});
 const checks=[];
 try{
  const base=process.env.SERVICES_URL||'http://127.0.0.1:8019';
  const page=await browser.newPage({viewport:{width:1512,height:1150}});
  const errors=[],requests=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/'))requests.push({url:r.url(),method:r.method()});});
  // Count attempts even if an SSE request would fail before reaching the network.
  await page.addInitScript(()=>{window.sseAttempts=0;const Native=window.EventSource;window.EventSource=class extends Native{constructor(...args){window.sseAttempts++;super(...args);}};});
  await page.goto(base+'/#overview');
  await page.getByText('Calculation service connected',{exact:true}).waitFor();
  await page.getByTestId('hosting-storage-notice').waitFor();
  assert((await page.getByTestId('hosting-storage-notice').innerText()).includes('saves are not durable'));
  for(const label of ['Solar explorer','Load analysis','Battery EMS','Scenarios & EMS'])assert(await page.getByRole('link',{name:label,exact:true}).isVisible());
  assert.equal(await page.getByText('Demo — precomputed results',{exact:true}).count(),0);
  await page.getByLabel('Baseline scenario',{exact:true}).selectOption('S2');
  await page.getByText('THB 9,409,067.95',{exact:true}).first().waitFor();
  await page.getByLabel('Simulation day',{exact:true}).fill('2019-05-01');
  await page.getByRole('heading',{name:'1 May 2019',exact:true}).waitFor();
  await page.getByLabel('Inspect hour',{exact:true}).fill('9');
  assert((await page.locator('.hour-control strong').innerText()).includes('09:00'));
  checks.push('Full API-backed navigation, S2, date/hour and explicit ephemeral-storage notice');
  fs.mkdirSync(path.join(__dirname,'../test-results'),{recursive:true});
  await page.screenshot({path:path.join(__dirname,'../test-results/vercel-services-desktop.png'),fullPage:true});
  await page.getByRole('link',{name:'Economics',exact:true}).click();
  await page.getByRole('heading',{name:'Economics',exact:true}).waitFor();
  await page.locator('.economics-card').first().waitFor();
  await page.reload();
  await page.locator('.economics-card').first().waitFor();
  checks.push('Economics loads and hash-route refresh keeps the selected page');
  await page.getByRole('link',{name:'Live loads',exact:true}).click();
  await page.getByText(/Live Loads requires a persistent producer/).waitFor();
  assert.equal(await page.evaluate(()=>window.sseAttempts),0);
  assert(await page.getByRole('button',{name:'Start demo',exact:true}).isDisabled());
  checks.push('Hosted Live Loads unavailable with an explicit reason, no SSE or producer start');
  await page.getByRole('link',{name:'Overview',exact:true}).click();
  await page.getByText('Calculation service connected',{exact:true}).waitFor();
  await page.setViewportSize({width:390,height:844});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.screenshot({path:path.join(__dirname,'../test-results/vercel-services-mobile.png'),fullPage:true});
  checks.push('Desktop/mobile storage warning and Overview; no horizontal overflow at 390px');
  assert(requests.length>0);
  assert(requests.every(r=>new URL(r.url).origin===base));
  assert.deepEqual(errors,[]);
  checks.push('Every browser API request is same-origin /api; no localhost backend URL or binding in browser');
  fs.writeFileSync(path.join(__dirname,'../test-results/vercel-services-checks.json'),JSON.stringify({harness:'local ASGI routing, not a Vercel deployment',checks,requests},null,2));
  console.log('Services browser PASS: '+checks.join('; '));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
