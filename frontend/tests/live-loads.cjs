// Actual local synthetic demo + SSE. Failure/stale/optional-channel states below
// use explicitly identified test fixtures, not hardware or provider responses.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'chrome',headless:true});
 const checks=[],folder=path.join(__dirname,'../test-results');fs.mkdirSync(folder,{recursive:true});
 const url=process.env.OVERVIEW_URL||'http://127.0.0.1:4173';
 try{
  const context=await browser.newContext({viewport:{width:1512,height:1080}}),page=await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.request.post(url+'/api/live/demo/stop');
  const baseline=await page.request.get(url+'/api/overview?scenario=S2').then(r=>r.json());
  const economics=await page.request.get(url+'/api/economics?scenario=S2&baseline=S0').then(r=>r.json());
  await page.route('**/api/live/demo/*',async route=>{await new Promise(r=>setTimeout(r,350));await route.continue();});
  await page.goto(url+'/#live');await page.getByText('Loading demo state…',{exact:true}).waitFor();
  await page.getByTestId('live-state').filter({hasText:'Stream: connected'}).waitFor();
  assert.equal(await page.getByTestId('live-power').innerText(),'Unavailable');
  assert.equal((await page.request.get(url+'/api/live/demo/state').then(r=>r.json())).running,false);
  await page.unroute('**/api/live/demo/*');
  await page.getByRole('button',{name:'Start demo',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('[data-testid="live-energy"]')?.textContent.includes('Wh'));
  const samples=await page.evaluate(()=>new Promise((resolve,reject)=>{
   const source=new EventSource('/api/live/demo/events'),values=[];
   const timeout=setTimeout(()=>{source.close();reject(Error('No real SSE frames'));},8000);
   source.addEventListener('telemetry',e=>{const frame=JSON.parse(e.data);values.push(frame);if(values.length===3){clearTimeout(timeout);source.close();resolve(values);}});
  }));
  assert(samples[2].session.last.sequence>samples[0].session.last.sequence);
  assert(samples.every(s=>s.source_kind==='demo'&&s.session.last.measurement_quality==='synthetic'));
  const session=samples[0].session.session_id;
  assert((await page.getByTestId('live-power').innerText()).endsWith(' W'));
  assert(samples[2].energy.covered_wh>0);
  checks.push('Actual explicit demo start, synthetic-only provenance, three real SSE frames and Python energy updates');
  await page.getByText('Session, quality and retention contract',{exact:true}).click();
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:path.join(folder,'live-desktop.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:path.join(folder,'live-mobile.png'),fullPage:true});
  await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(folder,'live-mobile-viewport.png')});
  checks.push('Desktop/mobile synthetic chart, channel/relay distinction, provenance and no overflow at 390px');
  await context.setOffline(true);await page.getByText('Offline — current power unavailable',{exact:true}).waitFor();
  assert.equal(await page.getByTestId('live-power').innerText(),'Unavailable');
  await context.setOffline(false);await page.getByTestId('live-state').filter({hasText:'Stream: connected'}).waitFor();
  assert.equal((await page.request.get(url+'/api/live/demo/state').then(r=>r.json())).session.session_id,session);
  await page.getByRole('button',{name:'Stop demo',exact:true}).click();
  await page.getByTestId('live-state').filter({hasText:'Source: disconnected'}).waitFor();
  assert.equal(await page.getByTestId('live-power').innerText(),'Unavailable');
  const stopped=await page.request.get(url+'/api/live/demo/state').then(r=>r.json());
  await page.reload();await page.getByTestId('live-state').filter({hasText:'Stream: connected'}).waitFor();
  const reopened=await page.request.get(url+'/api/live/demo/state').then(r=>r.json());
  assert.equal(reopened.running,false);assert.equal(reopened.session.session_id,session);
  assert.equal(reopened.session.accepted_packets,stopped.session.accepted_packets);
  assert.equal(reopened.energy.covered_wh,stopped.energy.covered_wh);
  checks.push('Actual browser offline/reconnect, explicit stop, reload retains session without automatic demo activation');
  assert.deepEqual(await page.request.get(url+'/api/overview?scenario=S2').then(r=>r.json()),baseline);
  assert.deepEqual(await page.request.get(url+'/api/economics?scenario=S2&baseline=S0').then(r=>r.json()),economics);
  checks.push('Protected overview and economics unchanged by demo session');

  // Deterministic synthetic UI fixtures: no real device was connected/disconnected.
  let fixture=structuredClone(reopened);
  const install=async()=>{
   await page.unroute('**/api/live/demo/*');
   await page.route('**/api/live/demo/*',route=>route.fulfill({status:200,contentType:route.request().url().endsWith('/events')?'text/event-stream':'application/json',body:route.request().url().endsWith('/events')?'event: telemetry\ndata: '+JSON.stringify(fixture)+'\n\n':JSON.stringify(fixture)}));
   await page.reload();
  };
  fixture.running=true;fixture.connection_state='stale';fixture.measurement_age_seconds=10;fixture.current_power_w=null;
  fixture.session.last.channels.aggregate={active_power:{value:null,unit:'W',quality:'invalid'},voltage:{value:230,unit:'V',quality:'synthetic'},current:{value:2,unit:'A',quality:'synthetic'},reported_relay_state:'on'};
  fixture.source_error='TEST FIXTURE: stale sample and optional channels; no physical device';
  await install();await page.getByTestId('live-state').filter({hasText:'Source: stale'}).waitFor();
  assert.equal(await page.getByTestId('live-power').innerText(),'Unavailable');
  await page.getByText('230 V',{exact:true}).waitFor();await page.getByText('2 A',{exact:true}).waitFor();
  await page.getByText('unavailable — not individually measured',{exact:true}).waitFor();
  await page.screenshot({path:path.join(folder,'live-stale-fixture.png'),fullPage:true});
  fixture.measurement_age_seconds=30;fixture.connection_state='disconnected';await install();
  await page.getByTestId('live-state').filter({hasText:'Source: disconnected'}).waitFor();
  assert.equal(await page.getByTestId('live-power').innerText(),'Unavailable');
  checks.push('Labelled stale/disconnected/invalid-channel/V-I-only/relay-on fixtures never invent active power or individual operation');
  fixture={...reopened,session:null,energy:null,recent:[],running:false,measurement_age_seconds:null,current_power_w:null};
  await install();await page.getByText('No demo readings. Select Start demo deliberately to generate synthetic samples.',{exact:true}).waitFor();
  checks.push('Labelled empty-session fixture and unavailable session energy');
  await page.unroute('**/api/live/demo/*');
  await page.route('**/api/live/demo/*',route=>route.abort('failed'));await page.reload();
  await page.getByRole('button',{name:'Retry live connection',exact:true}).waitFor();
  assert.equal(await page.getByTestId('live-power').count(),0);
  await page.unroute('**/api/live/demo/*');await page.getByRole('button',{name:'Retry live connection',exact:true}).click();
  await page.getByTestId('live-state').filter({hasText:'Stream: connected'}).waitFor();
  assert.equal((await page.request.get(url+'/api/live/demo/state').then(r=>r.json())).running,false);
  assert.deepEqual(errors,[]);
  checks.push('Explicitly intercepted HTTP/SSE failure, real retry recovery and no automatic source start');
  fs.writeFileSync(path.join(folder,'live-checks.json'),JSON.stringify({passed:true,checks},null,2));
  console.log('8A browser PASS: '+checks.join('; '));
 }finally{
  await fetch(url+'/api/live/demo/stop',{method:'POST'}).catch(()=>{});
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
