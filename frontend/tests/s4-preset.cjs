// Actual Python/SQLite and bundled reconstruction. All completed unknown design
// inputs below are explicit QA assumptions, not preset defaults or site facts.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'chrome',headless:true});
  const url=process.env.OVERVIEW_URL||'http://127.0.0.1:8017';
  const dir=path.join(__dirname,'../test-results');fs.mkdirSync(dir,{recursive:true});
  const checks=[],errors=[];
  try {
    const page=await browser.newPage({viewport:{width:1512,height:1080}});
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(url+'/#scenarios');
    await page.getByLabel('Scenario template',{exact:true}).selectOption('S4');
    await page.getByLabel('Copy baseline',{exact:true}).selectOption('S0');
    const prefix='S4 browser QA '+Date.now();
    async function create(suffix){
      await page.getByLabel('New scenario name',{exact:true}).fill(prefix+suffix);
      const response=page.waitForResponse(r=>r.url().endsWith('/api/scenarios')&&r.request().method()==='POST');
      await page.getByRole('button',{name:'Create custom scenario',exact:true}).click();
      const item=await(await response).json();
      await page.getByRole('heading',{name:'Edit simulation assumptions',exact:true}).waitFor();
      assert.equal(item.config.ground.capacity_kwp,550);
      assert.equal(item.config.ground.azimuth_deg,null);
      assert.equal(item.config.ground.inverter_kw,null);
      assert.equal(item.source.preset.id,'S4');
      assert.equal(item.config.asset_enabled.battery,false);
      return item;
    }
    const a=await create(' separate');
    assert(await page.getByRole('button',{name:'Attach bundled S4 production',exact:true}).isDisabled());
    await page.getByRole('button',{name:'Recalculate saved scenario',exact:true}).click();
    await page.getByRole('alert').filter({hasText:'physical inputs missing'}).waitFor();
    checks.push('Fresh S4 template inherits S0; unknown design and basis block calculation rather than receiving defaults');
    async function complete(mode){
      await page.getByLabel('Connection mode',{exact:true}).selectOption(mode);
      for(const [label,value] of [
        ['Plant orientation (degrees clockwise from north)','180'],['Ground inverter capacity (kW)','550'],
        ['Land area (m\u00b2)','15000'],['Usable land fraction','0.8'],['Module length (m)','2'],
        ['Module width (m)','1.2'],['Modules per row','25'],['Row pitch including spacing (m)','4'],
        ['Setback on each side (m)','2'],['Additional access area (m\u00b2)','100'],
        ['Shared building-meter export limit (kW)','10'],['Separate plant-meter export limit (kW)','200']
      ]) await page.getByLabel(label,{exact:true}).fill(value);
      await page.getByLabel('Preset production AC/clipping basis',{exact:true}).selectOption('ac_before_inverter_limit');
      await page.getByLabel('Confirm S4 production applicability',{exact:true}).check();
      await page.getByRole('button',{name:'Attach bundled S4 production',exact:true}).click();
      await page.getByText('Repeated monthly representative day — old-system reconstruction, not measurements',{exact:true}).waitFor();
      await page.getByRole('button',{name:'Save revision',exact:true}).click();
      await page.getByText('New revision saved. Previous results are stale until recalculated.',{exact:true}).waitFor();
      const response=page.waitForResponse(r=>r.url().endsWith('/calculate')&&r.request().method()==='POST');
      await page.getByRole('button',{name:'Recalculate saved scenario',exact:true}).click();
      const result=await(await response).json();
      assert(result.last_result,result.detail?.message);
      await page.getByText('Saved revision recalculated.',{exact:true}).waitFor();
      assert.equal(result.last_result.summary.ground.production.input_profile_annual_kwh,767489.25);
      assert.equal(result.last_result.summary.accounting.plant_sales_revenue_thb,null);
      assert.equal(result.last_result.summary.accounting.combined_net_energy_expenditure_thb,null);
      return result;
    }
    const separate=await complete('separate_export_meter');
    checks.push('Select preset -> confirm source basis -> attach 8760-hour source -> save -> calculate separate meter; missing money remains unavailable');
    const b=await create(' behind');
    const behind=await complete('behind_building_meter');
    assert(behind.last_result.summary.annual.import_kwh<separate.last_result.summary.annual.import_kwh);
    const reopened=await page.request.get(url+'/api/scenarios/'+a.id).then(r=>r.json());
    assert.equal(reopened.config.ground.connection_mode,'separate_export_meter');
    assert.equal(reopened.revision,separate.revision);
    await page.getByRole('button',{name:prefix+' separate',exact:false}).click();
    await page.waitForFunction(()=>document.querySelector('[aria-label="Connection mode"]').value==='separate_export_meter');
    assert.equal(await page.getByLabel('Ground module count',{exact:true}).inputValue(),'1000');
    checks.push('Independent behind-meter copy reduces building imports; separate copy reopens unchanged with its own revision');
    await page.getByRole('heading',{name:'Scenarios & EMS',exact:true}).scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(dir,'s4-desktop.png')});
    await page.setViewportSize({width:390,height:844});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:path.join(dir,'s4-mobile.png')});
    await page.getByRole('link',{name:'Economics',exact:true}).click();
    await page.getByLabel('Economics scenario',{exact:true}).selectOption(a.id);
    await page.getByRole('heading',{name:prefix+' separate',exact:true}).waitFor();
    await page.getByText('unavailable_missing_financial_inputs',{exact:true}).waitFor();
    assert.deepEqual(errors,[]);
    checks.push('Calculated S4 custom copy appears in Economics; explicit missing-finance status, desktop/mobile without overflow or runtime errors');
    fs.writeFileSync(path.join(dir,'s4-preset-checks.json'),JSON.stringify({passed:true,url,checks,qa_assumptions:true,ids:[a.id,b.id]},null,2));
    console.log(JSON.stringify({passed:true,checks},null,2));
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
