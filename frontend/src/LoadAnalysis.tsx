import {useEffect,useState} from 'react';
const fmt=(v:number|null|undefined,digits=1)=>v==null?'Unavailable':v.toLocaleString('en-US',{maximumFractionDigits:digits});
const MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
// Axis top = 4 × a round step (1–10 × 10^k) so every gridline is a round number.
const niceMax=(v:number)=>{const raw=Math.max(v,1)/4,m=Math.pow(10,Math.floor(Math.log10(raw))),step=[1,1.5,2,2.5,3,4,5,6,8,10].map(f=>f*m).find(s=>s>=raw)!;return step*4;};
const clock=(t:string)=>t.slice(11,16);

function Profile({rows}:{rows:any[]}){
  const max=niceMax(Math.max(1,...rows.map(r=>r.selected_kw)));
  const peak=rows.reduce((a,r,i)=>r.selected_kw>rows[a].selected_kw?i:a,0);
  const x=(i:number)=>52+i/Math.max(1,rows.length-1)*640,y=(v:number)=>200-v/max*176;
  const line=rows.map((r,i)=>`${x(i)},${y(r.selected_kw)}`).join(' ');
  return <svg className="analysis-chart" viewBox="0 0 710 230" role="img" aria-label="Daily load profile, hourly-average kW">
    {[0,.25,.5,.75,1].map(n=><g key={n}><line x1="52" x2="692" y1={y(max*n)} y2={y(max*n)} stroke="#e3eaef"/><text x="44" y={y(max*n)+4} textAnchor="end">{fmt(max*n,0)}</text></g>)}
    <polygon points={`${x(0)},${y(0)} ${line} ${x(rows.length-1)},${y(0)}`} fill="#173954" opacity=".08"/>
    <polyline points={line} fill="none" stroke="#173954" strokeWidth="2.4" strokeLinejoin="round"/>
    {rows.map((r,i)=><rect key={r.timestamp} x={x(i)-13} y="20" width="26" height="180" fill="transparent"><title>{`${clock(r.timestamp)} · ${fmt(r.selected_kw)} kW`}</title></rect>)}
    {rows.length>0&&<><circle cx={x(peak)} cy={y(rows[peak].selected_kw)} r="5" fill="#c8702f" stroke="white" strokeWidth="2"/><text x={x(peak)} y={y(rows[peak].selected_kw)-10} textAnchor="middle" className="chart-note">{`Peak ${fmt(rows[peak].selected_kw,0)} kW`}</text></>}
    {[0,6,12,18,23].map(i=><text key={i} x={x(i)} y="220" textAnchor="middle">{String(i).padStart(2,'0')}:00</text>)}
  </svg>;
}

function DurationCurve({curve,average}:{curve:any;average:number}){
  const max=niceMax(Math.max(1,...curve.steps.map((r:any)=>r.power_kw)));
  const x=(h:number)=>52+h/curve.duration_hours*640,y=(p:number)=>200-p/max*176;
  const path=curve.steps.map((r:any,i:number)=>`${i?'L':'M'}${x(r.from_hour)},${y(r.power_kw)} H${x(r.to_hour)}`).join(' ');
  return <svg className="analysis-chart" viewBox="0 0 710 230" role="img" aria-label="Load-duration curve: hours sorted from highest to lowest demand">
    {[0,.25,.5,.75,1].map(n=><g key={n}><line x1="52" x2="692" y1={y(n*max)} y2={y(n*max)} stroke="#e3eaef"/><text x="44" y={y(n*max)+4} textAnchor="end">{fmt(n*max,0)}</text></g>)}
    {[0,.25,.5,.75,1].map(n=><text key={n} x={x(n*curve.duration_hours)} y="220" textAnchor="middle">{fmt(n*curve.duration_hours,0)} h</text>)}
    <path d={`${path} V${y(0)} H${x(0)} Z`} fill="#00897a" opacity=".1"/>
    <path d={path} fill="none" stroke="#00897a" strokeWidth="2.2"/>
    <line x1="52" x2="692" y1={y(average)} y2={y(average)} stroke="#173954" strokeDasharray="5 4"/>
    <text x="688" y={y(average)-6} textAnchor="end" className="chart-note">{`Average ${fmt(average,0)} kW`}</text>
  </svg>;
}

function MonthlyBars({months}:{months:any[]}){
  const max=niceMax(Math.max(1,...months.map(m=>m.energy_kwh)));
  const group=1020/Math.max(1,months.length),y=(v:number)=>200-v/max*176;
  const compact=(v:number)=>new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:1}).format(v);
  return <svg className="analysis-chart" viewBox="0 0 1090 230" role="img" aria-label="Monthly energy use, kWh">
    {[0,.25,.5,.75,1].map(n=><g key={n}><line x1="52" x2="1072" y1={y(max*n)} y2={y(max*n)} stroke="#e3eaef"/><text x="44" y={y(max*n)+4} textAnchor="end">{compact(max*n)}</text></g>)}
    {months.map((m,i)=>{const cx=52+group*i+group/2;return <g key={`${m.year}-${m.month}`}>
      <rect x={cx-group*.3} y={y(m.energy_kwh)} width={group*.6} height={200-y(m.energy_kwh)} rx="3" fill="#2387d4"><title>{`${MONTHS[m.month-1]} ${m.year}: ${fmt(m.energy_kwh,0)} kWh${m.complete_month?'':' (part of month)'}`}</title></rect>
      <text x={cx} y="220" textAnchor="middle">{MONTHS[m.month-1]}</text></g>;})}
  </svg>;
}

export default function LoadAnalysis(){
  const [start,setStart]=useState('2019-01-01'),[end,setEnd]=useState('2019-12-31'),[day,setDay]=useState('2019-04-29');
  const [floors,setFloors]=useState([1,2,3,4,5,6,7]),[data,setData]=useState<any>(null),[status,setStatus]=useState('loading'),[error,setError]=useState(''),[retry,setRetry]=useState(0),[online,setOnline]=useState(navigator.onLine);
  useEffect(()=>{const f=()=>setOnline(navigator.onLine);window.addEventListener('online',f);window.addEventListener('offline',f);return()=>{window.removeEventListener('online',f);window.removeEventListener('offline',f);};},[]);
  useEffect(()=>{
    if(!online){setStatus('offline');return;}
    setData(null);setError('');
    if(!floors.length){setStatus('empty');setError('Select at least one floor.');return;}
    if(!start||!end||!day){setStatus('empty');setError('Choose start, end and profile dates.');return;}
    const controller=new AbortController();let gone=false;setStatus('loading');
    const timer=window.setTimeout(()=>controller.abort(),20000);
    fetch(`/api/load-analysis?start=${start}&end=${end}&floors=${floors.join(',')}&day=${day}`,{signal:controller.signal}).then(async r=>{const v=await r.json();if(!r.ok)throw Object.assign(new Error(v.detail?.message||'Load analysis unavailable'),{status:r.status,code:v.detail?.code});return v;}).then(v=>{if(!gone){setData(v);setStatus('ready');}}).catch(e=>{if(!gone){setStatus(e.status===404?'empty':e.code==='source_changed'?'stale':'error');setError(e.name==='AbortError'?'Request timed out. Please retry.':e.message);}}).finally(()=>window.clearTimeout(timer));
    return()=>{gone=true;controller.abort();window.clearTimeout(timer);};
  },[start,end,day,floors,retry,online]);
  function changeRange(which:string,value:string){if(which==='start')setStart(value);else setEnd(value);const a=which==='start'?value:start,b=which==='end'?value:end;if(day<a||day>b)setDay(a);}
  return <main className="load-workspace"><header className="page-header"><div><span className="eyebrow">DEMAND & DATA QUALITY</span><h1>Load Analysis</h1><p>How much electricity the building uses, and when. 2019 hourly data.</p></div><button className="primary" disabled={!online||status==='loading'} onClick={()=>setRetry(v=>v+1)}>Refresh load analysis</button></header>
    <section className="panel"><fieldset className="editor-lock" disabled={!online}><div className="scenario-form"><label>Start date<input aria-label="Load start date" type="date" value={start} onChange={e=>changeRange('start',e.target.value)}/></label><label>End date (inclusive)<input aria-label="Load end date" type="date" value={end} onChange={e=>changeRange('end',e.target.value)}/></label><label>Daily profile date<input aria-label="Load profile date" type="date" min={start} max={end} value={day} onChange={e=>setDay(e.target.value)}/></label></div><div className="floor-selection"><button onClick={()=>setFloors([1,2,3,4,5,6,7])}>Whole building</button>{[1,2,3,4,5,6,7].map(f=><label key={f}><input aria-label={`Load floor ${f}`} type="checkbox" checked={floors.includes(f)} onChange={e=>setFloors(old=>e.target.checked?[...old,f].sort():old.filter(x=>x!==f))}/>Floor {f}</label>)}</div></fieldset><p className="fine-print">Data available for 1 Jan to 31 Dec 2019 (Bangkok time, UTC+7).</p></section>
    {status!=='ready'&&<div className={`notice ${status==='loading'?'loading':'warning'}`} role={status==='loading'?'status':'alert'}><strong>{status==='loading'?'Loading load analysis…':status==='empty'?'No data for this selection':status==='offline'?'Offline — prior results retain their actual filters':status==='stale'?'Source changed — results unavailable':'Load analysis failed'}</strong><p>{error}</p>{['error','stale','empty'].includes(status)&&<button onClick={()=>setRetry(v=>v+1)}>Retry load analysis</button>}</div>}
    {data&&<><p className="analysis-period">{data.filters.start} → {data.filters.end} inclusive · {data.filters.floors.length===7?'Whole building':`Floors ${data.filters.floors.join(', ')}`} · {fmt(data.summary.duration_hours,0)} hours</p>
      <section className="analysis-stats"><div className="panel"><small>Energy used</small><strong data-testid="load-energy">{fmt(data.summary.energy_kwh,0)} kWh</strong><p>Total for the selected period</p></div><div className="panel"><small>Average demand</small><strong>{fmt(data.summary.average_kw)} kW</strong><p>Typical power drawn</p></div><div className="panel"><small>Peak demand</small><strong>{fmt(data.summary.peak_kw)} kW</strong><p>{data.summary.peak_time?.slice(0,10)} at {data.summary.peak_time?.slice(11,16)}</p></div><div className="panel"><small>Load factor</small><strong>{data.summary.load_factor==null?'Not applicable':fmt(data.summary.load_factor*100,1)+'%'}</strong><p>Average ÷ peak. Higher means steadier use.</p></div></section>
      <div className="analysis-grid"><section className="panel"><h2>Daily load profile · {data.filters.day}</h2><p className="chart-help">How demand changes hour by hour on the chosen day.</p><div className="chart-scroll"><Profile rows={data.profile}/></div></section>
      <section className="panel"><h2>Load-duration curve</h2><p className="chart-help">Every hour of the period sorted from highest to lowest demand. A steep start means only a few hours reach the peak.</p><div className="chart-scroll"><DurationCurve curve={data.duration_curve} average={data.summary.average_kw}/></div></section></div>
      <section className="panel"><h2>Monthly energy use</h2><p className="chart-help">Total electricity used each month, in kWh.</p><div className="chart-scroll wide"><MonthlyBars months={data.monthly}/></div></section>
      {(()=>{const c=data.quality.selected_floor_hour_counts,total=Object.values(c).reduce((a:number,b:any)=>a+Number(b),0) as number;return total>0&&<p className="fine-print load-quality">Data quality: {fmt((c.orig2019||0)/total*100,1)}% of floor-hours are original 2019 readings; {fmt(data.quality.filled_selected_floor_energy_kwh/Math.max(1,data.summary.energy_kwh)*100,1)}% of the energy comes from filled values (interpolated, typical pattern or borrowed from 2018).</p>;})()}
    </>}
  </main>;
}
