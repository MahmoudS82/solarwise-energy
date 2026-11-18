import {useEffect, useState} from 'react';

type Reading={value:number|null;unit:string;quality:string};
type Channel={active_power?:Reading|null;voltage?:Reading|null;current?:Reading|null;power_factor?:Reading|null;cumulative_energy?:Reading|null;reported_relay_state:string};
type Point={measured_at:string;received_at:string;sequence:number;power_w:number|null;connects_previous:boolean};
type Snapshot={schema_version:number;source_kind:'demo';device_id:string;server_time:string;connection_state:string;running:boolean;measurement_age_seconds:number|null;current_power_w:number|null;source_error?:string|null;
 session:null|{session_id:string;started_at:string;stopped_at:string|null;stop_reason:string|null;last_received_at:string|null;accepted_packets:number;last:null|{sequence:number;measured_at:string;measurement_quality:string;channels:{aggregate:Channel}}};
 energy:null|{covered_wh:number|null;covered_seconds:number;uncovered_seconds:number;gaps:number;status:string;reported_counter_delta_wh:number|null;counter_first_at:string|null};recent:Point[];
 policy:{stale_seconds:number;disconnect_seconds:number;max_gap_seconds:number;max_packets:number;max_sessions:number;retention_seconds:number}};
const n=(v:number|null|undefined,d=2)=>v==null?'Unavailable':v.toLocaleString('en-US',{maximumFractionDigits:d});
const time=(v:string|null|undefined)=>v?new Date(v).toLocaleString('en-GB',{timeZone:'UTC',hour12:false})+' UTC':'Not supplied';

function RecentChart({points}:{points:Point[]}){
 const [compact,setCompact]=useState(window.innerWidth<600);
 useEffect(()=>{const update=()=>setCompact(window.innerWidth<600);window.addEventListener('resize',update);return()=>window.removeEventListener('resize',update);},[]);
 const width=compact?380:760;
 const max=Math.max(100,...points.map(p=>p.power_w??0));const first=points[0]?Date.parse(points[0].measured_at):0;
 const span=Math.max(1000,points.length?Date.parse(points[points.length-1].measured_at)-first:1000);
 const x=(p:Point)=>50+(Date.parse(p.measured_at)-first)/span*(width-80);const y=(v:number)=>205-v/max*170;
 return <svg className="power-chart" viewBox={`0 0 ${width} 240`} role="img" aria-label="Recent synthetic instantaneous aggregate power in W; gaps are not connected">
  {[0,.5,1].map(f=><g key={f}><line x1="50" x2={width-30} y1={y(max*f)} y2={y(max*f)} stroke="#e7edf1"/><text x="42" y={y(max*f)+4} textAnchor="end">{n(max*f,0)}</text></g>)}
  <text x="12" y="20">W</text>
  {points.map((p,i)=>p.power_w==null?null:<g key={p.sequence}>{i>0&&p.connects_previous&&points[i-1].power_w!=null&&<line x1={x(points[i-1])} y1={y(points[i-1].power_w!)} x2={x(p)} y2={y(p.power_w)} stroke="#d28c23" strokeWidth="2.5"/>}<circle cx={x(p)} cy={y(p.power_w)} r="3" fill="#d28c23"><title>{time(p.measured_at)} · {p.power_w} W · synthetic · #{p.sequence}</title></circle></g>)}
  {points.length>0&&<><text x="50" y="228">{new Date(first).toISOString().slice(11,19)} UTC</text><text x={width-30} y="228" textAnchor="end">{points[points.length-1].measured_at.slice(11,19)} UTC</text></>}
 </svg>;
}

export default function LiveLoads(){
 const [data,setData]=useState<Snapshot|null>(null),[stream,setStream]=useState('loading'),[error,setError]=useState(''),[busy,setBusy]=useState(false),[retry,setRetry]=useState(0),[clock,setClock]=useState(Date.now()),[arrived,setArrived]=useState(0),[online,setOnline]=useState(navigator.onLine);
 useEffect(()=>{const tick=window.setInterval(()=>setClock(Date.now()),1000);const update=()=>setOnline(navigator.onLine);window.addEventListener('online',update);window.addEventListener('offline',update);return()=>{clearInterval(tick);window.removeEventListener('online',update);window.removeEventListener('offline',update);};},[]);
 useEffect(()=>{
  if(!online){setStream('offline');return;}
  let disposed=false;const controller=new AbortController();setStream('loading');setError('');
  const accept=(body:Snapshot)=>{if(!disposed){setData(body);setArrived(Date.now());setStream('connected');setError('');}};
  let source:EventSource|undefined;
  fetch('/api/live/demo/state',{signal:controller.signal}).then(async r=>{
   const body=await r.json();if(!r.ok)throw Error(body.detail?.message||'Demo state unavailable');return body;
  }).then(body=>{
   if(disposed)return;
   accept(body);
   source=new EventSource('/api/live/demo/events');
   source.addEventListener('telemetry',event=>{try{accept(JSON.parse((event as MessageEvent).data));}catch{setError('Invalid telemetry stream response');setStream('error');}});
   source.onerror=()=>{if(!disposed){setStream('reconnecting');setError('Telemetry stream disconnected. Reconnecting; demo is never started automatically.');}};
  }).catch(e=>{if(!disposed){setStream('error');setError(e.message);}});
  return()=>{disposed=true;controller.abort();source?.close();};
 },[retry,online]);
 const action=async(name:'start'|'stop')=>{setBusy(true);setError('');try{const response=await fetch(`/api/live/demo/${name}`,{method:'POST'});const body=await response.json();if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Demo action failed');setData(body);setArrived(Date.now());}catch(e){setError((e as Error).message);}finally{setBusy(false);}};
 // Browser time only advances server-reported age; no browser energy calculation.
 const age=data?.measurement_age_seconds==null?null:data.measurement_age_seconds+Math.max(0,(clock-arrived)/1000);
 const state=!data?'unavailable':!data.running?'disconnected':age==null?data.connection_state:age>data.policy.disconnect_seconds?'disconnected':age>data.policy.stale_seconds?'stale':data.connection_state;
 const current=online&&stream==='connected'&&state==='connected'?data?.current_power_w:null;
 const last=data?.session?.last,channel=last?.channels.aggregate;
 return <main id="live-loads">
  <header className="page-header"><div><span className="eyebrow">LOCAL DEMO · NO HARDWARE CONNECTED</span><h1>Live loads</h1><p>Inspect a synthetic telemetry stream, separate from project analysis.</p></div></header>
  <div className="context-bar"><span className="badge demo-badge">Synthetic demo</span><span>Instantaneous samples · W / Wh · UTC</span><span data-testid="live-state">Source: {state} · Stream: {stream}</span></div>
  <div className="notice warning"><strong>Demo device — these are not measurements</strong><p>This local source reports one aggregate channel. It cannot identify individual appliances. Historical load, simulations, PVGIS, economics and real hardware remain separate.</p></div>
  <section className="panel live-controls"><div><h2>Demo source</h2><p>Starts only when requested. Starting creates a new boot/session; stopping does not switch a relay.</p></div><div className="live-actions"><button className="primary" disabled={!online||busy||!data||data.running} onClick={()=>action('start')}>Start demo</button><button disabled={!online||busy||!data?.running} onClick={()=>action('stop')}>Stop demo</button></div></section>
  {stream==='loading'&&!data&&<div className="notice loading" role="status">Loading demo state…</div>}
  {(error||stream==='offline'||data?.source_error)&&<div className="notice warning" role="alert"><strong>{!online?'Offline — current power unavailable':error||data?.source_error}</strong><p>Retained readings are last known synthetic samples. Missing power is never replaced with zero.</p><button className="text-button" onClick={()=>setRetry(x=>x+1)}>Retry live connection</button></div>}
  {data&&<>
   <section className="analysis-stats live-stats">
    <article className="panel"><p>Current total power</p><strong data-testid="live-power">{current==null?'Unavailable':n(current,1)+' W'}</strong><small>{state==='connected'&&stream==='connected'?'Synthetic instantaneous aggregate sample':'Stopped, stale or disconnected; no zero substitution'}</small></article>
    <article className="panel"><p>Last reading age</p><strong>{age==null?'No reading':n(age,0)+' s'}</strong><small>{time(last?.measured_at)}</small></article>
    <article className="panel"><p>Covered session energy</p><strong data-testid="live-energy">{data.energy?.covered_wh==null?'Unavailable':n(data.energy.covered_wh,4)+' Wh'}</strong><small>Trapezoidal estimate · {data.energy?.status.replaceAll('_',' ')||'no session'}</small></article>
    <article className="panel"><p>Integration coverage</p><strong>{n(data.energy?.covered_seconds,1)} s</strong><small>{n(data.energy?.uncovered_seconds,1)} s excluded between samples · {data.energy?.gaps??0} gaps</small></article>
   </section>
   <section className="panel"><div className="panel-heading"><h2>Recent aggregate power</h2><span>Synthetic · last 120 retained samples</span></div>{data.recent.length?<RecentChart points={data.recent}/>:<p className="live-empty">No demo readings. Select Start demo deliberately to generate synthetic samples.</p>}<p>Lines join consecutive valid samples only, at most {data.policy.max_gap_seconds} seconds apart. No energy is assumed before the first or after the last sample, or across missing segments. Last known power: {n(last?.channels.aggregate.active_power?.value,1)} {last?.channels.aggregate.active_power?.unit||''}.</p></section>
   <section className="panel"><h2>Available channel: aggregate</h2><p>Scope: one synthetic total. No individual load measurements or physical switching controls.</p><div className="live-readings">{(['active_power','voltage','current','power_factor','cumulative_energy'] as const).map(key=>{const value=channel?.[key];return <div key={key}><span>{key.replaceAll('_',' ')}</span><strong>{value?.value==null?'Not supplied / unavailable':n(value.value,3)+' '+value.unit}</strong><small>{value?.quality||'not supplied'} · last known, not necessarily current</small></div>;})}</div><p>Reported relay state: <strong>{channel?.reported_relay_state||'unknown'}</strong> (synthetic report only). Measured individual load operation: <strong>unavailable — not individually measured</strong>. Relay reports do not prove electrical operation.</p><p>Source-reported cumulative energy delta: {data.energy?.reported_counter_delta_wh==null?'Not supplied / insufficient counter samples':n(data.energy.reported_counter_delta_wh,4)+' Wh'}. Counter observation starts: {time(data.energy?.counter_first_at)}. This is separate from integrated energy and is never added to it.</p></section>
   <details className="panel live-provenance"><summary>Session, quality and retention contract</summary><dl><dt>Device / source</dt><dd>{data.device_id} / {data.source_kind} · contract v{data.schema_version}</dd><dt>Boot/session</dt><dd>{data.session?.session_id||'No session'}</dd><dt>Sequence / accepted packets</dt><dd>{last?.sequence??'None'} / {data.session?.accepted_packets??0}</dd><dt>Server received time</dt><dd>{time(data.session?.last_received_at)}</dd><dt>Stop reason</dt><dd>{data.session?.stop_reason||'Not stopped / no session'}</dd><dt>Quality</dt><dd>{last?.measurement_quality||'No reading'}; no measured hardware values</dd><dt>Retention</dt><dd>At most {data.policy.max_packets} packets, {data.policy.retention_seconds/3600} hours, {data.policy.max_sessions} session summaries. Pruning does not reset retained session energy.</dd><dt>Freshness</dt><dd>Stale after {data.policy.stale_seconds}s; disconnected after {data.policy.disconnect_seconds}s. Stream connection and source freshness are separate.</dd></dl></details>
  </>}
 </main>;
}
