// Actual custom scenario APIs and explicit hypothetical ground production.
// Creates/deletes only its named QA fixtures; never deletes pre-existing scenarios.
const {chromium}=require('playwright');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'chrome',headless:true});const checks=[],dir=path.join(__dirname,'../test-results');fs.mkdirSync(dir,{recursive:true});
 const url=process.env.OVERVIEW_URL||'http://127.0.0.1:4173';let ownID=null,otherID=null;
 const get=async(path)=>{const r=await fetch(url+path);if(!r.ok)throw Error(`${r.status} ${path}`);return r.json();};
 try{
  const page=await browser.newPage({viewport:{width:1512,height:1080}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  const baseline=await get('/api/overview?scenario=S2');
  await page.goto(url+'/#scenarios');await page.getByRole('heading',{name:'Create from a protected baseline',exact:true}).waitFor();
  assert.equal(await page.locator('nav a[href="#settings"]').count(),0);
  assert.equal((await page.request.get(url+'/api/settings')).status(),404);
  checks.push('Settings & Data navigation/API removed; no hidden catalogue endpoint');
  const name=`Browser management QA ${Date.now()}`;
  await page.getByLabel('New scenario name',{exact:true}).fill(name);await page.getByLabel('Copy baseline',{exact:true}).selectOption('S1');
  await page.getByRole('button',{name:'Create custom scenario',exact:true}).click();await page.getByText('Custom scenario created. Save edits before recalculating.',{exact:true}).waitFor();
  ownID=(await get('/api/scenarios')).find(x=>x.name===name).id;
  const other=await page.request.post(url+'/api/scenarios',{data:{name:name+' other fixture',base_scenario:'S1'}}).then(r=>r.json());otherID=other.id;
  const originalOther=await get('/api/scenarios/'+otherID);
  const idle=()=>page.waitForFunction(()=>{const button=[...document.querySelectorAll('button')].find(e=>e.textContent==='Recalculate saved scenario');return button&&!button.disabled;});
  const save=async()=>{const response=page.waitForResponse(r=>r.request().method()==='PUT'&&r.url().endsWith('/api/scenarios/'+ownID));await page.getByRole('button',{name:'Save revision',exact:true}).click();const saved=await response;assert.equal(saved.status(),200,await saved.text());await page.getByText('New revision saved. Previous results are stale until recalculated.',{exact:true}).waitFor();await idle();};
  const calculate=async()=>{const response=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/scenarios/'+ownID+'/calculate'));await page.getByRole('button',{name:'Recalculate saved scenario',exact:true}).click();const calculated=await response;assert.equal(calculated.status(),200,await calculated.text());await page.getByText('Saved revision recalculated.',{exact:true}).waitFor();await idle();};
  await calculate();const initial=await get(`/api/scenarios/${ownID}/results`);
  await page.getByLabel('Added rooftop sizing mode',{exact:true}).selectOption('modules');await page.getByLabel('Added rooftop panel count',{exact:true}).fill('100');
  assert.equal(await page.getByLabel('Added rooftop panel rating (Wp)',{exact:true}).inputValue(),'550');
  assert.equal(await page.getByLabel('Added rooftop DC size preview (kWp)',{exact:true}).inputValue(),'55');
  const beforeCreate=(await get('/api/scenarios')).length;
  page.once('dialog',dialog=>dialog.dismiss());
  await page.getByRole('button',{name:'Create custom scenario',exact:true}).click();
  assert.equal((await get('/api/scenarios')).length,beforeCreate);
  assert.equal(await page.getByLabel('Added rooftop panel count',{exact:true}).inputValue(),'100');
  assert(await page.getByRole('button',{name:'Recalculate saved scenario',exact:true}).isDisabled());
  await save();assert.equal((await get(`/api/scenarios/${ownID}`)).config.inputs.pv.added_kwp_override,55);await calculate();
  const smaller=await get(`/api/scenarios/${ownID}/results`);assert.notEqual(smaller.annual.bill_thb,initial.annual.bill_thb);
  await page.getByLabel('Added rooftop panel count',{exact:true}).fill('130');await save();await calculate();
  const larger=await get(`/api/scenarios/${ownID}/results`);assert(larger.annual.pv_kwh>smaller.annual.pv_kwh);assert.notEqual(larger.annual.bill_thb,smaller.annual.bill_thb);
  await page.reload();await page.getByRole('button').filter({hasText:name}).filter({hasNotText:'other fixture'}).click();await page.getByLabel('Added rooftop panel count',{exact:true}).waitFor();
  assert.equal(await page.getByLabel('Added rooftop panel count',{exact:true}).inputValue(),'130');assert.equal(await page.getByLabel('Added rooftop DC size preview (kWp)',{exact:true}).inputValue(),'71.5');
  checks.push('Actual panel/rating -> Python saved capacity, dirty/stale/recalculate, changed annual production/bill and persisted reopen');
  await page.getByLabel('Added rooftop panel count',{exact:true}).fill('135');await page.getByText('Panel surface exceeds the added-roof budget. Recalculation will reject it; no count is rounded down automatically.',{exact:true}).waitFor();
  await save();await page.getByRole('button',{name:'Recalculate saved scenario',exact:true}).click();await page.getByRole('alert').filter({hasText:'surface area exceeds'}).waitFor();
  assert.equal((await get(`/api/scenarios/${ownID}`)).config.rooftop_sizing.added_rooftop.module_count,135);
  await page.getByLabel('Added rooftop panel count',{exact:true}).fill('130');await save();await calculate();
  await page.getByLabel('Existing rooftop sizing mode',{exact:true}).selectOption('modules');
  assert.equal(await page.getByLabel('Existing rooftop panel rating (Wp)',{exact:true}).inputValue(),'');
  await page.getByLabel('Existing rooftop panel count',{exact:true}).fill('40');await page.getByLabel('Existing rooftop panel rating (Wp)',{exact:true}).fill('500');
  await save();await calculate();
  assert.equal((await get(`/api/scenarios/${ownID}`)).config.inputs.pv.existing_kwp,20);
  checks.push('Explicit 351-versus-350 m² roof violation rejected without rounding; existing panel rating is not fabricated or coupled to added array');
  await page.locator('.rooftop-controls').screenshot({path:path.join(dir,'pv-sizing-desktop.png')});
  await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.locator('.rooftop-controls').screenshot({path:path.join(dir,'pv-sizing-mobile.png')});
  await page.getByLabel('Added rooftop sizing mode',{exact:true}).scrollIntoViewIfNeeded();await page.screenshot({path:path.join(dir,'pv-sizing-mobile-viewport.png')});
  await page.setViewportSize({width:1512,height:1080});
  await page.getByRole('button',{name:'Load hypothetical design example',exact:true}).click();await page.getByLabel('Connection mode',{exact:true}).selectOption('separate_export_meter');
  await page.getByLabel('Ground PV sizing mode',{exact:true}).selectOption('modules');await page.getByLabel('Ground module count',{exact:true}).fill('150');
  assert.equal(await page.getByLabel('Ground capacity (kWp)',{exact:true}).inputValue(),'75');assert(await page.getByLabel('Ground capacity (kWp)',{exact:true}).evaluate(e=>e.readOnly));
  await page.getByRole('button',{name:'Generate hypothetical production',exact:true}).click();
  await page.getByText('Hypothetical production — not measured or PVGIS',{exact:true}).waitFor();
  await save();await calculate();const ground=await get(`/api/scenarios/${ownID}/results`);
  assert(ground.physical_checks.passed);assert.equal((await get(`/api/scenarios/${ownID}`)).config.ground.capacity_kwp,75);
  assert.equal(ground.annual.bill_thb,(await get(`/api/scenarios/${ownID}`)).last_result.summary.annual.bill_thb);
  checks.push('Ground count mode derives 75 kWp; explicit hypothetical source, independent land/inverter/export controls and physical recalculation');
  const sourcesBefore=await get('/api/scenarios/production/sources');
  await page.getByRole('button',{name:'Delete custom scenario',exact:true}).click();await page.getByRole('alertdialog').waitFor();
  assert((await page.getByRole('alertdialog').innerText()).includes(name));await page.getByRole('button',{name:'Cancel deletion',exact:true}).click();
  assert.equal((await page.request.get(url+'/api/scenarios/'+ownID)).status(),200);
  await page.getByRole('button',{name:'Delete custom scenario',exact:true}).click();
  await page.locator('.scenario-delete').screenshot({path:path.join(dir,'scenario-delete-desktop.png')});
  await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.locator('.scenario-delete').screenshot({path:path.join(dir,'scenario-delete-mobile.png')});
  await page.getByRole('button',{name:'Confirm deletion',exact:true}).click();await page.getByText('Custom scenario deleted. Shared sources and independent EMS archives were retained.',{exact:true}).waitFor();
  assert.equal((await page.request.get(url+'/api/scenarios/'+ownID)).status(),404);assert.equal(await page.locator('.custom-results').count(),0);
  assert.deepEqual(await get('/api/scenarios/'+otherID),originalOther);assert.deepEqual(await get('/api/scenarios/production/sources'),sourcesBefore);
  await page.reload();assert(!(await get('/api/scenarios')).some(x=>x.id===ownID));
  assert.deepEqual(await get('/api/overview?scenario=S2'),baseline);assert.deepEqual(errors,[]);
  checks.push('Named confirmation/cancel/delete, desktop/mobile, list/results cleared, deletion persists on reload, other scenario/shared sources and protected baseline unchanged');
  fs.writeFileSync(path.join(dir,'scenario-management-checks.json'),JSON.stringify({passed:true,checks},null,2));console.log('Scenario management browser PASS: '+checks.join('; '));
 }finally{
  // Clean up only IDs created by this test; expected revisions are read immediately.
  for(const id of [ownID,otherID])if(id){const item=await fetch(url+'/api/scenarios/'+id);if(item.ok){const saved=await item.json();await fetch(url+'/api/scenarios/'+id,{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_revision:saved.revision})});}}
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
