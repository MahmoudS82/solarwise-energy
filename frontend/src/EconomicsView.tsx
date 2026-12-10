import {useEffect,useState} from 'react';
import {useCurrency} from './Currency';
import {dataFetch as fetch} from './dataSource';

// Validated two-series palette (baseline vs scenario) and cash-flow polarity.
const BASE='#6b7fd0', SCEN='#00897a', POS='#00897a', NEG='#c8702f';
const NAMES:Record<string,string>={S0:'S0 · Existing rooftop PV',S1:'S1 · Expanded rooftop PV',S2:'S2 · Expanded PV + battery',S3:'S3 · Existing PV + battery'};
const MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

function useCompact(){
  const {display}=useCurrency();
  return (v:number)=>`${display.currency} ${new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:1}).format(v*display.thb_rate)}`;
}

function useWhole(){
  const {display}=useCurrency();
  return (v:number|null|undefined)=>v==null?'Unavailable':`${display.currency} ${new Intl.NumberFormat('en-US',{maximumFractionDigits:0}).format(v*display.thb_rate)}`;
}

function Kpi({label,value,note,tone,invariant}:{label:string;value:string;note:string;tone?:'good'|'bad';invariant?:string}){
  return <div className={`econ-kpi ${tone||''}`}><small>{label}</small><strong data-money={invariant?undefined:''} data-invariant={invariant}>{value}</strong><span>{note}</span></div>;
}

function Summary({record}:{record:any}){
  const money=useWhole();
  const m=record.money_thb,years=record.finance.horizon_years;
  const payback=record.payback?.value;
  // A null metric carries a Python status; show what it actually means.
  const why=(metric:any):[string,string]=>{const st=String(metric?.status||'');
    if(st.includes('missing'))return ['Unavailable','Missing financial inputs'];
    if(st.startsWith('not_applicable'))return ['Not applicable',st.includes('capex')?'No new investment':'No cash flows'];
    if(st.startsWith('never'))return ['Not reached','No positive yearly benefit'];
    return ['Not defined','No single rate for these cash flows'];};
  return <section className="econ-kpis economics-card" aria-label="Scenario financial summary">
    <Kpi label="Annual electricity bill" value={money(m.building_bill)} note={`Full year ${record.period.year}`}/>
    <Kpi label="Yearly saving" value={money(m.saving)} note="First year, compared with S0" tone={m.saving>0?'good':m.saving<0?'bad':undefined}/>
    <Kpi label="Investment" value={money(m.capex)} note="New equipment, paid in year 0"/>
    <Kpi label="Payback" invariant="payback" value={payback==null?why(record.payback)[0]:`${payback.toFixed(1)} years`} note={payback==null?why(record.payback)[1]:payback>years?`Longer than the ${years}-year analysis`:'Investment ÷ yearly net benefit'} tone={payback!=null&&payback<=years?'good':payback!=null?'bad':undefined}/>
    <Kpi label={`Net present value · ${years} yrs`} value={money(m.npv)} note={`At ${(record.finance.discount_rate*100).toFixed(0)}% discount rate`} tone={m.npv>0?'good':m.npv<0?'bad':undefined}/>
    <Kpi label="Internal rate of return" invariant="irr" value={record.irr?.value==null?why(record.irr)[0]:`${(record.irr.value*100).toFixed(1)}%`} note={record.irr?.value==null?why(record.irr)[1]:'Yearly return on the investment'}/>
  </section>;
}

function BillBreakdown({base,scen,baseName,scenName}:{base:any;scen:any;baseName:string;scenName:string}){
  const {money}=useCurrency();
  const b=base.money_thb,s=scen.money_thb;
  const rows:[string,number,number][]=[
    ['Energy charges',b.energy_charges,s.energy_charges],
    ['Peak demand charges',b.demand_charges,s.demand_charges],
    ['Service + Ft charges',b.service_charges+b.ft_charges,s.service_charges+s.ft_charges],
    ['VAT',b.vat,s.vat],
  ];
  const max=Math.max(1,...rows.flatMap(r=>[r[1],r[2]]));
  return <section className="panel econ-bills">
    <div className="panel-heading"><div><h2>Where the bill goes</h2><p>Annual building bill by component</p></div></div>
    <div className="econ-legend"><span><i style={{background:BASE}}/>{baseName}</span><span><i style={{background:SCEN}}/>{scenName}</span></div>
    {rows.map(([label,x,y])=><div className="econ-bar-row" key={label}>
      <span className="econ-bar-label">{label}</span>
      <div className="econ-bar-pair">
        <div title={`${baseName}: ${money(x)}`}><i style={{width:`${x/max*100}%`,background:BASE}}/><em data-money>{money(x)}</em></div>
        <div title={`${scenName}: ${money(y)}`}><i style={{width:`${y/max*100}%`,background:SCEN}}/><em data-money>{money(y)}</em></div>
      </div>
    </div>)}
    <dl className="econ-totals">
      {(b.building_export_credit>0||s.building_export_credit>0)&&<div><dt>Solar export credit</dt><dd>−<span data-money>{money(b.building_export_credit)}</span></dd><dd>−<span data-money>{money(s.building_export_credit)}</span></dd></div>}
      <div className="total"><dt>Building bill</dt><dd data-money>{money(b.building_bill)}</dd><dd data-money>{money(s.building_bill)}</dd></div>
      <div><dt>Equipment O&M</dt><dd data-money>{money(b.total_incremental_operating_costs??b.rooftop_battery_operating_costs)}</dd><dd data-money>{money(s.total_incremental_operating_costs??s.rooftop_battery_operating_costs)}</dd></div>
    </dl>
  </section>;
}

function Cashflow({record}:{record:any}){
  const {display,money}=useCurrency();const compact=useCompact();
  const all=record.cashflows_thb as number[]|null;
  if(!all)return <section className="panel"><h2>Cash flow</h2><p className="notice warning">Cash flows unavailable: missing financial inputs.</p></section>;
  const valued=new Set<number>(record.valued_years);
  // Plot years 0..horizon; stored zero-valued years beyond it stay in the API.
  const values=all.slice(0,Math.min(all.length,record.finance.horizon_years+1));
  let running=0;const cumulative=values.map((v,y)=>running+=valued.has(y)?v:0);
  // Break-even = first year after which the running total never drops below zero again.
  const lastNegative=cumulative.reduce((last,c,y)=>c<0?y:last,-1);
  const breakeven=lastNegative>=0&&lastNegative<cumulative.length-1?lastNegative+1:-1;
  const W=720,H=250,L=70,R=12,T=16,B=30;
  const lo=Math.min(0,...values,...cumulative),hi=Math.max(0,...values,...cumulative),span=Math.max(1,hi-lo);
  const y=(v:number)=>T+(hi-v)/span*(H-T-B);
  const step=(W-L-R)/values.length,x=(i:number)=>L+i*step+step/2;
  const ticks=[lo,lo/2,0,hi/2,hi].filter((v,i,a)=>a.indexOf(v)===i);
  return <section className="panel econ-cash">
    <div className="panel-heading"><div><h2>Cash flow over {record.finance.horizon_years} years</h2><p>Bars: yearly cash flow · line: running total (not discounted)</p></div>
      <span className={`badge ${breakeven>0?'':'light'}`}>{breakeven>0?`Breaks even in year ${breakeven}`:'No break-even in the analysis period'}</span></div>
    <div className="chart-scroll"><svg className="cashflow-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Cash flows in ${display.currency}`}>
      {ticks.map(v=><g key={v}><line x1={L} x2={W-R} y1={y(v)} y2={y(v)} stroke={v===0?'#9fb2bf':'#e3eaef'}/><text x={L-8} y={y(v)+4} textAnchor="end">{compact(v)}</text></g>)}
      {values.map((v,i)=>{const top=Math.min(y(v),y(0)),h=Math.max(1,Math.abs(y(v)-y(0)));return <g key={i}>
        <rect x={x(i)-step*.32} y={top} width={step*.64} height={h} rx="2" fill={!valued.has(i)?'#c9d4db':v>=0?POS:NEG} opacity={valued.has(i)?.85:.6}><title>{`Year ${i}: ${money(v)}${valued.has(i)?'':' (outside valuation)'}\nCumulative: ${money(cumulative[i])}`}</title></rect>
        {(i%5===0||i===values.length-1)&&<text x={x(i)} y={H-10} textAnchor="middle">Y{i}</text>}</g>;})}
      <polyline points={cumulative.map((c,i)=>`${x(i)},${y(c)}`).join(' ')} fill="none" stroke="#173954" strokeWidth="2" strokeLinejoin="round"/>
      {breakeven>0&&<circle cx={x(breakeven)} cy={y(cumulative[breakeven])} r="5" fill="#173954" stroke="white" strokeWidth="2"/>}
    </svg></div>
    <div className="econ-legend"><span><i style={{background:POS}}/>Money in (savings)</span><span><i style={{background:NEG}}/>Money out (investment, replacements)</span><span><i className="line"/>Running total</span></div>
  </section>;
}

function MonthlyBills({base,scen,baseName,scenName}:{base:any;scen:any;baseName:string;scenName:string}){
  const {money}=useCurrency();const compact=useCompact();
  const bill=(m:any)=>m.money.bill??m.money.building_bill;
  const a=base.monthly_thb.map(bill),b=scen.monthly_thb.map(bill);
  const W=1100,H=250,L=72,R=10,T=12,B=28,max=Math.max(1,...a,...b);
  const y=(v:number)=>T+(1-v/max)*(H-T-B),group=(W-L-R)/12,bw=group*.32;
  return <section className="panel econ-monthly">
    <div className="panel-heading"><div><h2>Monthly electricity bill</h2><p>{baseName} vs {scenName}</p></div></div>
    <div className="chart-scroll wide"><svg className="cashflow-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Monthly building bill comparison">
      {[0,.5,1].map(n=><g key={n}><line x1={L} x2={W-R} y1={y(max*n)} y2={y(max*n)} stroke="#e3eaef"/><text x={L-8} y={y(max*n)+4} textAnchor="end">{compact(max*n)}</text></g>)}
      {MONTHS.map((label,i)=>{const cx=L+group*i+group/2;return <g key={label}>
        <rect x={cx-bw-1} y={y(a[i])} width={bw} height={y(0)-y(a[i])} rx="2" fill={BASE}><title>{`${label} · ${baseName}: ${money(a[i])}`}</title></rect>
        <rect x={cx+1} y={y(b[i])} width={bw} height={y(0)-y(b[i])} rx="2" fill={SCEN}><title>{`${label} · ${scenName}: ${money(b[i])}`}</title></rect>
        <text x={cx} y={H-9} textAnchor="middle">{label}</text></g>;})}
    </svg></div>
    <div className="econ-legend"><span><i style={{background:BASE}}/>{baseName}</span><span><i style={{background:SCEN}}/>{scenName}</span></div>
  </section>;
}

function Unavailable({record,label}:{record:any;label:string}){
  return <section className="panel econ-unavailable"><span className="eyebrow">{label}</span><h2>{record.identity.name}</h2><p className="notice warning">{record.message}</p><a className="badge light" href="#scenarios">Open Scenarios</a></section>;
}

export default function EconomicsView(){
  const {online,money}=useCurrency();
  const [options,setOptions]=useState<any[]>([]),[baseline,setBaseline]=useState('S0'),[scenario,setScenario]=useState('S1'),[data,setData]=useState<any>(null),[status,setStatus]=useState('loading'),[error,setError]=useState(''),[retry,setRetry]=useState(0);
  useEffect(()=>{fetch('/api/economics/options').then(async r=>{const value=await r.json();if(!r.ok)throw new Error(value.detail?.message||'Options unavailable');return value;}).then(v=>setOptions(v.scenarios)).catch(e=>setError(e.message));},[retry,online]);
  useEffect(()=>{
    if(!online){setStatus('offline');return;}
    const controller=new AbortController();let disposed=false;setData(null);setStatus('loading');setError('');
    const timer=window.setTimeout(()=>controller.abort(),20000);
    fetch(`/api/economics?scenario=${encodeURIComponent(scenario)}&baseline=${encodeURIComponent(baseline)}`,{signal:controller.signal}).then(async r=>{const value=await r.json();if(!r.ok)throw new Error(value.detail?.message||'Economics unavailable');return value;}).then(value=>{if(!disposed){setData(value);setStatus('ready');}}).catch(e=>{if(!disposed){setError(e.name==='AbortError'?'Economics request timed out':e.message);setStatus('error');}}).finally(()=>window.clearTimeout(timer));
    return()=>{disposed=true;controller.abort();window.clearTimeout(timer);};
  },[baseline,scenario,retry,online]);
  const name=(id:string)=>NAMES[id]||options.find(o=>o.id===id)?.name||id;
  const option=(s:any)=><option key={s.id} value={s.id}>{NAMES[s.id]||s.name}{s.stale?' · not calculated':''}</option>;
  const base=data?.baseline,scen=data?.scenario,bothCurrent=base?.status==='current'&&scen?.status==='current';
  const saving=data?.comparison.operating_saving_thb;
  return <main className="economics-workspace"><header className="page-header"><div><span className="eyebrow">COSTS & INVESTMENT</span><h1>Economics</h1><p>Is the investment worth it? Bills, savings and payback for each scenario.</p></div><button className="primary" disabled={!online||status==='loading'} onClick={()=>setRetry(v=>v+1)}>Refresh economics</button></header>
    <section className="panel economics-filters"><div className="scenario-form"><label>Scenario<select aria-label="Economics scenario" value={scenario} onChange={e=>setScenario(e.target.value)}>{options.map(option)}</select></label><label>Compare with<select aria-label="Economics baseline" value={baseline} onChange={e=>setBaseline(e.target.value)}>{options.map(option)}</select></label></div></section>
    {status==='loading'&&<div role="status" className="notice loading">Loading economics…</div>}{status==='offline'&&<div role="alert" className="notice warning">Offline — previous results are not refreshed.</div>}{error&&<div role="alert" className="notice warning">{error} <button className="text-button" onClick={()=>setRetry(v=>v+1)}>Retry economics</button></div>}
    {data&&<>
      {scen.status==='current'?<Summary record={scen}/>:<Unavailable record={scen} label="Scenario"/>}
      {base.status!=='current'&&<Unavailable record={base} label="Compare with"/>}
      <section className={`econ-verdict ${data.comparison.compatible?saving>=0?'good':'bad':'warn'}`} role={data.comparison.compatible?'status':'alert'}>
        {data.comparison.compatible?<><strong>Compatible operating comparison</strong><p>{saving>=0?'Saves':'Costs'} <b data-money>{money(Math.abs(saving))}</b> {saving>=0?'less':'more'} per year to operate than {name(baseline)} (investment excluded).</p></>
          :<><strong>Direct yearly comparison not available</strong>{data.comparison.reasons.map((r:string)=><p key={r}>{r}</p>)}</>}
      </section>
      {bothCurrent&&<div className="econ-grid"><BillBreakdown base={base} scen={scen} baseName={name(baseline)} scenName={name(scenario)}/><Cashflow record={scen}/></div>}
      {bothCurrent&&<MonthlyBills base={base} scen={scen} baseName={name(baseline)} scenName={name(scenario)}/>}
      {bothCurrent&&scen.plant.enabled&&<section className="panel econ-plant"><h2>Ground plant</h2><div className="econ-kpis three"><Kpi label="Plant sales revenue" value={money(scen.money_thb.separate_meter_plant_revenue??scen.money_thb.plant_sales_revenue)} note={scen.plant.separate_meter?'Separate export meter':'Already credited in the building bill'}/><Kpi label="Plant operating costs" value={money(scen.money_thb.plant_operating_costs)} note="Yearly"/><Kpi label="Total energy spending" value={money(scen.money_thb.combined_net_energy_expenditure)} note="Building bill + plant costs − plant sales"/></div></section>}
      <p className="fine-print econ-foot">Calculated in Python from the 2019 Chamchuri 5 workbook data ({scen.economics_mode?.replaceAll('_',' ')} finance). Missing inputs are shown as unavailable, never as zero.</p>
    </>}
  </main>;
}
