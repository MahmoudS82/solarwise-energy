import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import type { Hour, Overview, ScenarioId } from './types';
import './styles.css';
import ScenarioView from './ScenarioView';
import SolarExplorer from './SolarExplorer';
import EconomicsView from './EconomicsView';
import LoadAnalysis from './LoadAnalysis';
import RuntimeNotice from './RuntimeNotice';
import {CurrencyProvider,CurrencyToolbar,useCurrency} from './Currency';
import {DEMO_MODE, dataFetch as fetch, demoManifest} from './dataSource';

const number = (v: number, digits = 1) => v.toLocaleString('en-US', { maximumFractionDigits: digits });
const shortDate = (v: string) => new Date(v + 'T12:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const pageTitles: Record<string,string> = { overview: 'Overview', solar: 'Solar explorer', economics: 'Economics', load: 'Load analysis', scenarios: 'Scenarios', 'demo-unavailable': 'Unavailable in demo' };
const scenarioNames: Record<string,string> = { S0: 'Existing rooftop PV', S1: 'Expanded rooftop PV', S2: 'Expanded PV + battery', S3: 'Existing PV + battery' };

function Icon({ name, size = 21 }: { name: string; size?: number }) {
  const paths: Record<string, React.ReactNode> = {
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2" /></>,
    grid: <><path d="m12 2-7 20m7-20 7 20M8 7h8M6 13h12M4 19h16M7 8l10 10M17 8 7 18" /></>,
    building: <><path d="M5 22V3h14v19M2 22h20M9 7h1m4 0h1M9 11h1m4 0h1M9 15h1m4 0h1M10 22v-4h4v4" /></>,
    battery: <><path d="M9 4V2h6v2M6 4h12v18H6zM13 8l-3 5h4l-3 5" /></>,
    chart: <><path d="M3 3v18h18M7 16l4-6 4 3 5-8" /></>,
    compare: <><path d="M6 4v16M3 7l3-3 3 3M18 20V4m-3 13 3 3 3-3M11 8h3m-4 8h3" /></>,
    money: <><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="12" cy="12" r="3" /><path d="M6 9h1m10 6h1" /></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5M5 8a8 8 0 0 1 13-3l2 3M4 16l2 3a8 8 0 0 0 13-3" /></>,
    leaf: <><path d="M21 3C8 1 2 7 4 17c10 4 17-2 17-14ZM3 22 16 8" /></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.chart}</svg>;
}

function Stat({ title, value, note, icon, color }: { title: string; value: string; note: string; icon: string; color: string }) {
  return <div className="stat"><span className={`stat-icon ${color}`}><Icon name={icon} size={25} /></span><div><p>{title}</p><strong>{value}</strong><small>{note}</small></div></div>;
}

function PowerChart({ hours, selected, setSelected, battery }: { hours: Hour[]; selected: number; setSelected: (n: number) => void; battery: boolean }) {
  const [compact, setCompact] = useState(window.innerWidth < 600);
  useEffect(() => {
    const update = () => setCompact(window.innerWidth < 600);
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, []);
  const width = compact ? 380 : 760, height = compact ? 230 : 260, left = 52, right = 14, top = 18, bottom = 30;
  const peak = Math.max(...hours.map(h => Math.max(h.load_kw, h.grid_import_kw, h.pv_kw, battery ? Math.max(h.charge_kw, h.discharge_kw) : 0)));
  const step = peak > 800 ? 250 : peak > 400 ? 200 : 100;
  const max = Math.max(step, Math.ceil(peak / step) * step);
  const ticks = Array.from({ length: Math.round(max / step) + 1 }, (_, i) => i * step);
  const x = (i: number) => left + i / 23 * (width - left - right);
  const y = (v: number) => height - bottom - v / max * (height - top - bottom);
  const line = (value: (h: Hour) => number) => hours.map((h, i) => `${x(i).toFixed(1)},${y(value(h)).toFixed(1)}`).join(' ');
  const area = (value: (h: Hour) => number) => `${x(0)},${y(0)} ${line(value)} ${x(23)},${y(0)}`;
  const band = (width - left - right) / 23;
  const pick = (clientX: number, svg: SVGSVGElement) => {
    const box = svg.getBoundingClientRect();
    const position = (clientX - box.left) / box.width * width;
    setSelected(Math.min(23, Math.max(0, Math.round((position - left) / band))));
  };
  const h = hours[selected];
  const tipWidth = compact ? 150 : 172, tipX = x(selected) + 12 + tipWidth > width - right ? x(selected) - 12 - tipWidth : x(selected) + 12;
  const rows: [string, number, string][] = [['Building', h.load_kw, '#173954'], ['Solar', h.pv_kw, '#e7a11c'], ['Grid import', h.grid_import_kw, '#2387d4']];
  if (battery) rows.push([h.charge_kw > 0 ? 'Battery charge' : 'Battery discharge', h.charge_kw > 0 ? h.charge_kw : h.discharge_kw, '#009e8a']);
  return <svg className="power-chart" viewBox={`0 0 ${width} ${height}`} aria-label="24-hour profile of hourly-average building load, solar and grid import" role="img"
    onPointerMove={e => { if (e.pointerType === 'mouse') pick(e.clientX, e.currentTarget); }} onPointerDown={e => pick(e.clientX, e.currentTarget)}>
    {hours.map((h, i) => h.onpeak && <rect key={`peak${i}`} x={Math.max(left, x(i) - band / 2)} y={top} width={Math.min(band, width - right - Math.max(left, x(i) - band / 2))} height={height - bottom - top} fill="#fcf0eb" />)}
    {ticks.map(v => <g key={v}><line x1={left} x2={width - right} y1={y(v)} y2={y(v)} stroke="#e7edf1" /><text x={left - 8} y={y(v) + 4} textAnchor="end">{v.toLocaleString('en-US')}</text></g>)}
    <text x={12} y={top + (height - top - bottom) / 2} textAnchor="middle" transform={`rotate(-90 12 ${top + (height - top - bottom) / 2})`} className="axis-title">kW</text>
    {[0, 6, 12, 18, 23].map(i => <text key={i} x={x(i)} y={height - 8} textAnchor="middle">{`${i.toString().padStart(2, '0')}:00`}</text>)}
    <polygon points={area(h => h.load_kw)} fill="#173954" opacity=".06" />
    <polygon points={area(h => h.pv_kw)} fill="#ffe3a6" opacity=".75" />
    <polyline points={line(h => h.pv_kw)} fill="none" stroke="#e7a11c" strokeWidth="2.5" strokeLinejoin="round" />
    {battery && <polyline points={line(h => Math.max(h.charge_kw, h.discharge_kw))} fill="none" stroke="#009e8a" strokeWidth="2" strokeDasharray="2 3" strokeLinejoin="round" />}
    <polyline points={line(h => h.load_kw)} fill="none" stroke="#173954" strokeWidth="2.7" strokeLinejoin="round" />
    <polyline points={line(h => h.grid_import_kw)} fill="none" stroke="#2387d4" strokeWidth="2.3" strokeDasharray="7 4" strokeLinejoin="round" />
    <line x1={x(selected)} x2={x(selected)} y1={top} y2={height - bottom} stroke="#647687" strokeDasharray="3 4" />
    {rows.map(([label, value, color]) => <circle key={label} cx={x(selected)} cy={y(value)} r="4" fill={color} stroke="white" strokeWidth="2" />)}
    <g className="chart-tip" transform={`translate(${tipX} ${top + 4})`} pointerEvents="none">
      <rect width={tipWidth} height={26 + rows.length * 17} rx="6" />
      <text x="10" y="18" className="tip-title">{`${selected.toString().padStart(2, '0')}:00–${(selected + 1).toString().padStart(2, '0')}:00${h.onpeak ? ' · on-peak' : ''}`}</text>
      {rows.map(([label, value, color], i) => <g key={label} transform={`translate(10 ${36 + i * 17})`}><circle cx="4" cy="-4" r="3.5" fill={color} /><text x="13" y="0">{label}</text><text x={tipWidth - 20} y="0" textAnchor="end" className="tip-value">{`${number(value)} kW`}</text></g>)}
    </g>
    {hours.map((h, i) => <rect key={h.timestamp} x={x(i) - band / 2} y={top} width={band} height={height - top - bottom} fill="transparent" tabIndex={0} role="button"
      aria-label={`Inspect ${i}:00, building ${number(h.load_kw)} kW, solar ${number(h.pv_kw)} kW, import ${number(h.grid_import_kw)} kW`}
      onFocus={() => setSelected(i)} onKeyDown={e => { if (e.key === 'ArrowRight') setSelected(Math.min(23, i + 1)); if (e.key === 'ArrowLeft') setSelected(Math.max(0, i - 1)); }} />)}
  </svg>;
}

function App() {
  const {money:thb,display}=useCurrency();
  const route = () => DEMO_MODE && ['#scenarios','#solar','#load'].includes(location.hash) ? 'demo-unavailable' : location.hash === '#scenarios' ? 'scenarios' : location.hash === '#solar' ? 'solar' : location.hash === '#economics' ? 'economics' : location.hash === '#load' ? 'load' : 'overview';
  const [demoInfo,setDemoInfo]=useState<any>(null);
  const [view, setView] = useState(route);
  useEffect(() => { document.title = `Chamchuri Energy | ${pageTitles[view] || 'Overview'}`; }, [view]);
  useEffect(() => {
    const update = () => setView(route());
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, []);
  const [scenario, setScenario] = useState<ScenarioId>('S0');
  const [date, setDate] = useState('2019-04-29');
  const [hour, setHour] = useState(14);
  const [data, setData] = useState<Overview | null>(null);
  const [status, setStatus] = useState('loading');
  const [message, setMessage] = useState('');
  const [retry, setRetry] = useState(0);
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(()=>{if(DEMO_MODE&&online){let disposed=false;demoManifest().then(v=>{if(!disposed)setDemoInfo(v);}).catch(()=>{});return()=>{disposed=true;};}},[online,retry]);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener('online', update); window.addEventListener('offline', update);
    return () => { window.removeEventListener('online', update); window.removeEventListener('offline', update); };
  }, []);
  useEffect(() => {
    if (view !== 'overview') return;
    const controller = new AbortController(); let cancelled = false;
    if (!online) { setStatus('offline'); setMessage('You are offline. Reconnect to refresh the historical simulation.'); return; }
    setStatus('loading'); setMessage('');
    const timeout = window.setTimeout(() => controller.abort(), 15000);
    fetch(`/api/overview?scenario=${scenario}&date=${date}`, { signal: controller.signal })
      .then(async response => {
        const body = await response.json().catch(() => null);
        if (cancelled) return;
        if (!response.ok) {
          const error = new Error(body?.detail?.message || 'The backend is unavailable. Check the service and try again.') as Error & { code: number; state?: string };
          error.code = response.status; error.state = body?.detail?.code; throw error;
        }
        if (!body?.hours?.length) { setData(null); setStatus('empty'); setMessage('No hourly records for this selection.'); return; }
        if (!cancelled) { setData(body); setStatus('ready'); }
      })
      .catch((error: Error & { code?: number; state?: string }) => {
        if (cancelled) return;
        if (error.code === 404) { setData(null); setStatus('empty'); }
        else setStatus(error.state === 'source_changed' ? 'stale' : 'error');
        setMessage(error.name === 'AbortError' ? 'The request timed out. Please retry.' : error.message);
      })
      .finally(() => window.clearTimeout(timeout));
    return () => { cancelled = true; controller.abort(); window.clearTimeout(timeout); };
  }, [scenario, date, retry, online, view]);
  const h = data?.hours[hour];
  return <div className="app-shell">
    <CurrencyToolbar/>
    <div className="runtime-notice"><RuntimeNotice/></div>
    <aside className="sidebar">
      <a className="brand" href="#overview" aria-label="Chamchuri Energy overview"><span><Icon name="leaf" size={35} /></span><strong>CHAMCHURI<br />ENERGY</strong></a>
      <p className="brand-caption">Energy Management Platform</p>
      <nav aria-label="Primary navigation"><a className={view === 'overview' ? 'nav-active' : 'nav-planned'} href="#overview" aria-label="Overview" aria-current={view === 'overview' ? 'page' : undefined}><Icon name="building" /><span>Overview</span></a>
        {!DEMO_MODE && <a className={view === 'solar' ? 'nav-active' : 'nav-planned'} href="#solar" aria-label="Solar explorer" aria-current={view === 'solar' ? 'page' : undefined}><Icon name="sun" /><span>Solar explorer</span></a>}
        <a className={view === 'economics' ? 'nav-active' : 'nav-planned'} href="#economics" aria-label="Economics" aria-current={view === 'economics' ? 'page' : undefined}><Icon name="money"/><span>Economics</span></a>
        {!DEMO_MODE && <a className={view === 'load' ? 'nav-active' : 'nav-planned'} href="#load" aria-label="Load analysis" aria-current={view === 'load' ? 'page' : undefined}><Icon name="chart"/><span>Load analysis</span></a>}
      {!DEMO_MODE && <a className={view === 'scenarios' ? 'nav-active' : 'nav-planned'} href="#scenarios" aria-label="Scenarios" aria-current={view === 'scenarios' ? 'page' : undefined}><Icon name="compare" /><span>Scenarios</span></a>}</nav>
      <div className="sidebar-foot"><span className="signal-dot" /> Historical analysis<p>Chamchuri 5 · Bangkok<br />Workbook baseline / 2019</p></div>
    </aside>
    <main id="overview" hidden={view !== 'overview'}>
      <header className="page-header"><div><span className="eyebrow">CHAMCHURI 5 · BANGKOK</span><h1>Energy overview</h1><p>Understand your building. Explore its energy.</p></div>
        <div className="filters"><label>Simulation day<input aria-label="Simulation day" type="date" value={date} onChange={e => { if (e.target.value) setDate(e.target.value); }} /></label>
          <label>{DEMO_MODE?'Demo scenario':'Baseline scenario'}<select aria-label={DEMO_MODE?'Demo scenario':'Baseline scenario'} value={scenario} onChange={e => setScenario(e.target.value as ScenarioId)}>{(DEMO_MODE&&demoInfo?demoInfo.scenarios:Object.entries(scenarioNames).map(([id,name])=>({id,name}))).map((s:any)=><option value={s.id} key={s.id}>{s.id} · {s.name}</option>)}</select></label>
          <button className="primary" disabled={status === 'loading' || !online} onClick={() => setRetry(x => x + 1)}><Icon name="refresh" size={17} />Refresh view</button>
        </div>
      </header>
      <div className="context-bar"><span className="badge">Historical simulation</span><span>2019 load + modeled PV · hourly averages · {display.currency}</span><span className={`api-state ${status === 'ready' ? 'connected' : ''}`}><i />{status === 'ready' ? DEMO_MODE?'Precomputed results loaded':'Calculation service connected' : status === 'loading' ? 'Loading calculation' : 'Results unavailable or out of date'}</span></div>
      {status !== 'ready' && <div className={`notice ${status === 'loading' ? 'loading' : 'warning'}`} role={status === 'loading' ? 'status' : 'alert'}>
        <strong>{status === 'loading' ? 'Loading baseline results…' : status === 'empty' ? 'No data for this selection' : status === 'offline' ? 'Offline' : status === 'stale' ? 'Source changed — results are stale' : 'Unable to load results'}</strong>
        <p>{message}{data && ` Previous results shown for ${shortDate(data.period.selected_date)} · ${data.scenario.id}.`}</p>
        {status !== 'loading' && <button className="text-button" onClick={() => setRetry(x => x + 1)}>Try again</button>}
      </div>}
      {DEMO_MODE&&demoInfo?.omitted?.map((o:any)=><details key={o.id} className="notice warning"><summary>{o.id} unavailable — configuration required</summary><p>{o.message} Required: {o.required_physical_inputs.join(', ')}.</p></details>)}
      {!data && status === 'loading' && <div className="skeleton-grid" aria-hidden="true">{Array.from({ length: 7 }, (_, i) => <div key={i} />)}</div>}
      {data && h && <>
        {DEMO_MODE&&<p className="notice loading">Exported {demoInfo?.exported_at?.slice(0,10) || '…'} (UTC) · {(data.annual.economics_mode || 'workbook_compatible').replaceAll('_',' ')} · source clock +07:00. Historical hourly averages. Economics flags incompatible comparisons.</p>}
        <section className="section-title"><div><h2>{shortDate(data.period.selected_date)}</h2><span>{data.scenario.id} · {data.scenario.name}</span></div><label className="hour-control">Inspect hour <input aria-label="Inspect hour" type="range" min="0" max="23" value={hour} onChange={e => setHour(Number(e.target.value))} /><strong>{`${hour.toString().padStart(2, '0')}:00–${(hour + 1).toString().padStart(2, '0')}:00`}</strong></label></section>
        <section className="stats" aria-label="Selected hour power and monthly bill">
          <Stat title="Building load" value={`${number(h.load_kw)} kW`} note="Hourly average" icon="building" color="blue" />
          <Stat title="Solar output" value={`${number(h.pv_kw)} kW`} note="Modeled hourly average" icon="sun" color="amber" />
          <Stat title="Grid import" value={`${number(h.grid_import_kw)} kW`} note="Building meter · hourly average" icon="grid" color="blue" />
          <Stat title={h.charge_kw > 0 ? 'Battery charging' : 'Battery discharge'} value={data.battery.enabled ? `${number(h.charge_kw > 0 ? h.charge_kw : h.discharge_kw)} kW` : 'No battery'} note={data.battery.enabled ? 'Hourly average · AC bus' : 'Not part of this scenario'} icon="battery" color="teal" />
          <Stat title="Building bill" value={thb(data.accounting.building_bill_thb)} note={`Full month · ${data.period.month}`} icon="money" color="amber" />
        </section>
        <div className="chart-row">
          <section className="panel profile"><div className="panel-heading"><div><h2>Power profile</h2><p>Building meter · hourly-average power (kW)</p></div><span className="muted">24 intervals</span></div>
            <PowerChart hours={data.hours} selected={hour} setSelected={setHour} battery={data.battery.enabled} />
            <div className="legend"><span><i className="demand" />Building load</span><span><i className="solar" />Solar PV</span><span><i className="grid" />Grid import</span>{data.battery.enabled && <span><i className="battery" />Battery charge / discharge</span>}<span><i className="peak" />On-peak tariff</span></div>
            <p className="chart-caption">On-peak {data.tariff.peak_start}:00–{data.tariff.peak_end}:00, weekdays. Public holidays follow the workbook weekday rule.</p>
          </section>
          <section className="panel flow"><div className="panel-heading"><div><h2>Energy flow</h2><p>Selected interval · {hour.toString().padStart(2, '0')}:00</p></div><span className="badge light">Building meter</span></div>
            <div className="flow-body"><div className="flow-sources">{[['sun', 'Solar PV', h.pv_kw, 'solar'], ['grid', 'Grid import', h.grid_import_kw, 'grid'], ['battery', 'Battery discharge', h.discharge_kw, 'battery']].map(([icon, title, value, color]) => <div className={`flow-box ${color}`} key={String(title)}><Icon name={String(icon)} /><span>{title}<strong>{number(Number(value))} kW</strong></span><b>→</b></div>)}</div><div className="building-node"><Icon name="building" size={42} /><strong>Chamchuri 5</strong><span>{number(h.load_kw)} kW</span><small>Building demand</small></div></div>
            <div className="flow-footer"><span>Battery charging <b>{number(h.charge_kw)} kW</b></span><span>Surplus export <b>{number(h.export_kw)} kW</b></span></div>
          </section>
        </div>
        <section className="day-strip" aria-label="Selected day energy"><span>DAY TOTALS <small>kWh · {data.period.selected_date}</small></span>{[['Demand', data.day.load_kwh], ['Solar production', data.day.pv_kwh], ['Grid import', data.day.import_kwh], ['Export', data.day.export_kwh]].map(([label, value]) => <div key={String(label)}><small>{label}</small><strong>{number(Number(value), 1)} <em>kWh</em></strong></div>)}</section>
        <div className="details-row">
          <section className="panel"><div className="panel-heading"><div><h2>Monthly electricity account</h2><p>{data.period.month} · full billing month · {display.currency}</p></div><Icon name="money" /></div>
            <dl className="ledger"><div><dt>Energy charges</dt><dd>{thb(data.monthly_bill.energy_thb)}</dd></div><div><dt>On-peak demand charge</dt><dd>{thb(data.monthly_bill.demand_thb)}</dd></div><div><dt>Service + Ft</dt><dd>{thb(data.monthly_bill.service_ft_thb)}</dd></div><div><dt>VAT</dt><dd>{thb(data.monthly_bill.vat_thb)}</dd></div><div><dt>Building export credit</dt><dd>−{thb(data.accounting.building_export_credit_thb)}</dd></div><div className="ledger-total"><dt>Building bill</dt><dd>{thb(data.accounting.building_bill_thb)}</dd></div><div><dt>Plant sales revenue</dt><dd>{data.ground_plant?.configured?thb(data.accounting.plant_sales_revenue_thb):'Not configured'}</dd></div><div><dt>Plant operating costs</dt><dd>{data.ground_plant?.configured?thb(data.accounting.plant_operating_costs_thb):'Not configured'}</dd></div><div className="ledger-total soft"><dt>Combined net energy expenditure</dt><dd>{thb(data.accounting.combined_net_energy_expenditure_thb)}</dd></div></dl>
            <p className="fine-print">{data.ground_plant?.configured?'Plant sales already credited behind the meter are not deducted twice. Only separate-meter revenue is deducted outside the building bill; unknown financial inputs remain unavailable.':'No ground plant is configured. Plant sales and operating costs are not applicable; combined expenditure is the building bill only. Equipment O&M and capex belong to the lifecycle analysis.'}</p>
          </section>
          <section className="panel battery-panel"><div className="panel-heading"><div><h2>Battery operation</h2><p>{data.battery.enabled ? DEMO_MODE?'Saved dispatch · precomputed simulation':'Baseline dispatch · simulation only' : 'This scenario has no battery'}</p></div><Icon name="battery" /></div>
            {data.battery.enabled ? <><div className="soc-label"><strong>{number(h.soc_percent ?? 0, 1)}<small>% SOC</small></strong><span>{h.charge_kw > 0 ? 'Charging' : h.discharge_kw > 0 ? 'Discharging' : 'Idle'}<b>{number(h.stored_kwh ?? 0)} kWh stored</b></span></div><div className="soc-track"><div style={{ width: `${h.soc_percent}%` }} /></div>
              <div className="mini-stats"><div><small>Nameplate capacity</small><b>{data.battery.capacity_kwh} kWh</b></div><div><small>Charge / discharge limit</small><b>{data.battery.power_kw} kW</b></div></div>
              <p className="fine-print">{data.battery.dispatch}. Annual initial/final stored energy: {number(data.battery.initial_energy_kwh ?? 0)} / {number(data.battery.annual_final_energy_kwh ?? 0)} kWh. No terminal credit.</p></> : <div className="empty-battery"><Icon name="battery" size={42} /><p>Select S2 or S3 to inspect battery dispatch.</p></div>}
            <div className="simulation-note">Simulation settings do not control physical devices.</div>
          </section>
          <section className="panel assets-panel"><div className="panel-heading"><div><h2>PV assets</h2><p>{data.ground_plant?.connection_mode==='separate_export_meter'?'Building rooftop meter and independent ground export meter':'Separate identities · shared building meter'}</p></div><Icon name="sun" /></div>
            {data.assets.map(a => <div className="asset" key={a.id}><span className="asset-symbol"><Icon name="sun" /></span><div><strong>{a.name}</strong><small>{a.capacity_kwp} kWp · {a.enabled ? 'Included' : 'Disabled in this scenario'}</small></div><i className={a.enabled ? 'enabled-dot' : 'disabled-dot'} /></div>)}
            {!DEMO_MODE&&<div className="planned-plant"><span className="eyebrow">CUSTOM SIMULATIONS</span><strong>Ground-mounted plant</strong><p>Behind-building or separate-export metering. Configure its own production, design, sale terms and eligibility in Scenarios.</p><a href="#scenarios" className="badge light">Configure a custom scenario</a></div>}
          </section>
        </div>
        {data.ground_plant?.configured&&data.plant_day&&<section className="panel demo-plant-ledger"><h2>Ground plant · {data.ground_plant.connection_mode==='separate_export_meter'?'separate export meter':'behind building meter'}</h2><p>Source input, available AC and actual sold/exported energy are different quantities. Building-meter charts exclude a separate-meter plant. Input values retain their declared loss/clipping basis.</p><dl className="ledger">{[['Source input',data.plant_day.input_kwh],['Available after inverter cap',data.plant_day.available_kwh],['Actual plant exports',data.plant_day.export_kwh],['Export curtailment',data.plant_day.curtailed_kwh],['Additional inverter clipping',data.plant_day.inverter_clipping_kwh]].map(([label,value])=><div key={String(label)}><dt>{label} · selected day</dt><dd>{value==null?'Unavailable':`${number(Number(value))} kWh`}</dd></div>)}<div><dt>Source input · full 2019</dt><dd>{number(data.ground_plant.input_annual_kwh!)} kWh</dd></div><div><dt>Actual plant exports · full selected month</dt><dd>{number(data.plant_month!.export_kwh!)} kWh</dd></div></dl><details><summary>Published production assumptions</summary><pre>{JSON.stringify(data.ground_plant.production,null,2)}</pre></details></section>}
        <section className="panel comparison"><div className="panel-heading"><div><h2>Annual scenario comparison</h2><p>Full 2019 · new-equipment economics · savings against S0</p></div><span className="badge light">{DEMO_MODE?'Precomputed scenarios':'Workbook baseline'}</span></div>
          <div className="table-scroll"><table><thead><tr><th>Scenario</th><th>PV capacity</th><th>Battery</th><th>Annual bill</th><th>Gross saving / year</th><th>Payback</th><th>NPV · {DEMO_MODE?'saved horizon':`${data.finance.horizon_years} years`}</th></tr></thead><tbody>{data.comparison.map(s => <tr key={s.id} className={s.id === data.scenario.id ? 'selected-row' : ''}><td><button className="scenario-link" aria-label={`Select ${s.id}`} onClick={() => setScenario(s.id)}>{s.id} · {scenarioNames[s.id] || s.name}</button>{DEMO_MODE&&<small className="demo-comparison-basis">{s.economics_mode?.replaceAll('_',' ')} · {s.analysis_horizon_years} years</small>}</td><td>{s.pv_kwp} kWp</td><td>{s.battery_kwh ? `${s.battery_kwh} kWh` : 'None'}</td><td>{thb(s.bill_thb)}</td><td>{thb(s.saving_thb)}</td><td>{s.payback.value === null ? 'N/A' : `${number(s.payback.value, 2)} years`}</td><td className={s.npv_thb != null && s.npv_thb < 0 ? 'negative' : ''}>{thb(s.npv_thb)}</td></tr>)}</tbody></table></div>
          <p className="fine-print">Payback is capex ÷ year-one net benefit. Ratios beyond {data.finance.horizon_years} years do not imply recovery within the analysis horizon. Equipment benefits are not an independently evaluated EMS benefit.</p>
        </section>
      </>}
      <footer><span>CHAMCHURI ENERGY</span>Historical estimates · source assumptions retained · no live device connection</footer>
    </main>
    {view==='demo-unavailable'&&<main><section className="panel"><h1>Available in the local application</h1><p>This precomputed demo includes Overview and Economics only. Editing, saving, simulations and live location queries require the local FastAPI application.</p><a href="#overview">Browse precomputed Overview</a></section></main>}
    {!DEMO_MODE && view === 'scenarios' && <ScenarioView />}
    {!DEMO_MODE && view === 'solar' && <SolarExplorer />}
    {view === 'economics' && <EconomicsView/>}
    {!DEMO_MODE && view === 'load' && <LoadAnalysis/>}
  </div>;
}

createRoot(document.getElementById('root')!).render(<StrictMode><CurrencyProvider><App /></CurrencyProvider></StrictMode>);
