// Only for the isolated, explicitly hypothetical-completion export fixture.
const {chromium}=require('playwright');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
(async()=>{
 const url=process.env.DEMO_URL||'http://127.0.0.1:4181';
 const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'chrome',headless:true});
 const requests=[],errors=[];
 try{
  const p=await b.newPage({viewport:{width:1512,height:1080}});p.on('request',r=>requests.push({url:r.url(),method:r.method()}));p.on('pageerror',e=>errors.push(e.message));
  await p.goto(url+'/#overview');await p.getByText('Precomputed results loaded',{exact:true}).waitFor();
  await p.getByLabel('Demo scenario',{exact:true}).selectOption('S4-separate');
  await p.locator('.demo-plant-ledger h2').getByText('Ground plant · separate export meter',{exact:true}).waitFor();
  const separate=await p.request.get(url+'/demo/overview/S4-separate/2019-04.json').then(r=>r.json());
  assert.equal(separate.overview.ground_plant.input_annual_kwh,767489.25);
  assert.equal(separate.overview.accounting.plant_sales_revenue_thb,null);
  assert((await p.locator('.demo-plant-ledger').innerText()).includes('767,489.3 kWh'));
  assert((await p.locator('#overview .ledger').first().innerText()).includes('Unavailable / missing'));
  await p.getByLabel('Demo scenario',{exact:true}).selectOption('S4-behind');
  await p.locator('.demo-plant-ledger h2').getByText('Ground plant · behind building meter',{exact:true}).waitFor();
  const behind=await p.request.get(url+'/demo/overview/S4-behind/2019-04.json').then(r=>r.json());
  assert.equal(behind.overview.ground_plant.input_annual_kwh,767489.25);
  assert(behind.overview.annual.import_kwh<separate.overview.annual.import_kwh);
  assert.equal(behind.overview.accounting.building_bill_thb,null);
  await p.setViewportSize({width:390,height:844});assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  const dir=path.join(__dirname,'../test-results');fs.mkdirSync(dir,{recursive:true});
  await p.locator('.demo-plant-ledger').scrollIntoViewIfNeeded();await p.screenshot({path:path.join(dir,'vercel-demo-s4-mobile.png')});
  await p.getByRole('link',{name:'Economics',exact:true}).click();await p.getByLabel('Economics scenario',{exact:true}).selectOption('S4-separate');
  await p.getByText('Cash flows unavailable: missing financial inputs.',{exact:true}).waitFor();
  assert((await p.locator('.economics-comparison').innerText()).includes('Unavailable / missing'));
  assert.deepEqual(errors,[]);assert(requests.every(r=>r.method==='GET'&&new URL(r.url).origin===new URL(url).origin&&!new URL(r.url).pathname.startsWith('/api')));
  fs.writeFileSync(path.join(dir,'vercel-demo-s4-checks.json'),JSON.stringify({passed:true,fixture:'QA ONLY hypothetical physical completions, not published',requests},null,2));
  console.log('S4 demo fixture PASS: both mode labels, separate source input/exports, missing money, Economics and mobile; no API/write calls');
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
