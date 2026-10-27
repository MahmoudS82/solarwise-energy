import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

type Site = {latitude: number; longitude: number; utc_offset_hours: number};
type Design = {capacity_kwp: number; tilt_deg: number; azimuth_deg: number; loss_percent: number; inverter_kw: number; mountingplace: string; year: number};
type Run = {id: string; request: {site: Site; design: Design}; metadata: Record<string, any>; annual: Record<string, number>; monthly: {month: number; available_kwh: number}[]; date: string; hours: {timestamp: string; available_kw: number; modeled_kw: number; quality_flag: string}[]; cache_hit?: boolean; attachable_to_building_year: boolean};
const original: Site = {latitude:13.74, longitude:100.53, utc_offset_hours:7};
const fmt = (n: number) => n.toLocaleString('en-US', {maximumFractionDigits:1});
async function api(path: string, method = 'GET', body?: unknown) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 155000);
  try {
    const response = await fetch(`/api/${path}`, {method, headers:{'Content-Type':'application/json'}, body:body === undefined ? undefined : JSON.stringify(body), signal:controller.signal});
    const value = await response.json();
    if (!response.ok) throw new Error(value.detail?.message || JSON.stringify(value.detail));
    return value;
  } catch (e) { if ((e as Error).name === 'AbortError') throw new Error('Solar request timed out. Retry when the provider is available.'); throw e; }
  finally { window.clearTimeout(timer); }
}

function LocationMap({a, b, active, onPick}: {a: Site; b: Site; active: string; onPick: (lat: number, lon: number) => void}) {
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const markers = useRef<L.LayerGroup | null>(null);
  const picker = useRef(onPick);
  picker.current = onPick;
  const [tileError, setTileError] = useState(false);
  useEffect(() => {
    if (!element.current) return;
    const m = L.map(element.current, {worldCopyJump:true}).setView([22,65], 3);
    map.current = m;
    const tiles = L.tileLayer(import.meta.env.VITE_MAP_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors', maxZoom:19
    }).addTo(m);
    tiles.on('tileerror', () => setTileError(true));
    m.on('click', (e: L.LeafletMouseEvent) => picker.current(Number(e.latlng.lat.toFixed(5)), Number(e.latlng.wrap().lng.toFixed(5))));
    markers.current = L.layerGroup().addTo(m);
    const observer = new ResizeObserver(() => m.invalidateSize()); observer.observe(element.current);
    return () => { observer.disconnect(); m.remove(); map.current = null; };
  }, []);
  useEffect(() => {
    markers.current?.clearLayers();
    for (const [label, site, color] of [['Original project', original, '#173954'], ['A', a, '#dc9b23'], ['B', b, '#2387d4']] as const) {
      if (!Number.isFinite(site.latitude) || !Number.isFinite(site.longitude)) continue;
      L.circleMarker([site.latitude, site.longitude], {radius:label === active ? 10 : 6, color, fillColor:color, fillOpacity:.85})
        .bindTooltip(label, {permanent:true, direction:label === 'Original project' ? 'bottom' : 'top'}).addTo(markers.current!);
    }
  }, [a,b,active]);
  return <><div ref={element} className="solar-map" aria-label={`Location picker map; click to set site ${active}`} />{tileError && <p className="notice warning">Map tiles are unavailable. Coordinate inputs and the location picker remain available.</p>}<p className="fine-print">Click the map to set {active}. Gold = A, blue = B, navy = original project (approximate, unverified). <a href="https://www.openstreetmap.org/fixthemap" target="_blank" rel="noreferrer">Report a map issue</a></p></>;
}

function Production({run, label, inspect}: {run: Run; label: string; inspect: (day: string) => void}) {
  const maximum = Math.max(1, ...run.monthly.map(m => m.available_kwh));
  const peak = Math.max(1, ...run.hours.map(h => h.available_kw));
  return <section className="panel solar-production"><div className="panel-heading"><div><h2>{label} · modeled historical production</h2><p>{run.request.site.latitude}°, {run.request.site.longitude}° · {run.request.design.year} · {run.cache_hit ? 'Immutable cached response' : 'PVGIS response saved'}</p></div><span className="badge light">ERA5 · PVGIS 5.3</span></div>
    <div className="scenario-totals"><div><small>Annual available energy</small><strong>{fmt(run.annual.available_kwh)} kWh</strong></div><div><small>Specific yield after local cap</small><strong>{fmt(run.annual.yield_kwh_per_kwp)} kWh/kWp</strong></div><div><small>Hourly inverter clipping estimate</small><strong>{fmt(run.annual.inverter_clipping_kwh)} kWh</strong></div></div>
    <h3>Monthly production · kWh after local inverter cap</h3><div className="solar-months" role="img" aria-label={`${label} monthly production chart`}>{run.monthly.map(m => <div key={m.month}><span style={{height:`${m.available_kwh/maximum*110}px`}} title={`${m.month}: ${fmt(m.available_kwh)} kWh`} /><small>{m.month}</small></div>)}</div>
    <details><summary>Monthly values</summary><table><thead><tr><th>Month</th><th>Available energy (kWh)</th></tr></thead><tbody>{run.monthly.map(m => <tr key={m.month}><td>{m.month}</td><td>{fmt(m.available_kwh)}</td></tr>)}</tbody></table></details>
    <div className="panel-heading"><h3>Daily profile · hourly-average kW</h3><label>Inspect day<input aria-label={`${label} inspect day`} type="date" min={`${run.request.design.year}-01-01`} max={`${run.request.design.year}-12-31`} value={run.date} onChange={e => inspect(e.target.value)} /></label></div>
    {!run.hours.length ? <p className="notice warning">No intervals in this date; choose a day in the selected year.</p> : <svg role="img" aria-label={`${label} daily production profile`} className="solar-profile" viewBox="0 0 720 180"><line x1="40" x2="700" y1="150" y2="150" stroke="#b9c9d4" />{[0,6,12,18,23].map(i => <text key={i} x={40+i/23*660} y="174" textAnchor="middle">{i}:00</text>)}<text x="5" y="20">{fmt(peak)}</text><text x="7" y="150">0</text><polyline points={run.hours.map((h,i) => `${40+i/23*660},${150-h.available_kw/peak*130}`).join(' ')} fill="none" stroke="#d99b26" strokeWidth="3" />{run.hours.map((h,i) => <circle key={h.timestamp} cx={40+i/23*660} cy={150-h.available_kw/peak*130} r="3" fill="#d99b26"><title>{h.timestamp}: {fmt(h.available_kw)} kW · {h.quality_flag}</title></circle>)}</svg>}
    <p className="fine-print">Dates and hour labels use the building clock, UTC{run.metadata.building_clock_utc_offset_hours >= 0 ? '+' : ''}{run.metadata.building_clock_utc_offset_hours}. Building load and tariff have not moved. Annual modeled energy before the local cap: {fmt(run.annual.modeled_kwh)} kWh.</p>
    <details><summary>Production provenance, alignment and limitations</summary><p>Provider timestamp: UTC HH:30, hourly average centred on that timestamp. Overlap integration produces interval-start building-clock averages; no gaps are filled. Selected-window energy residual: {run.metadata.alignment.energy_residual_kwh} kWh. {run.metadata.alignment.outside_window_records} returned records lie outside the selected year; original bytes are retained.</p><ul>{run.metadata.limitations.map((v: string) => <li key={v}>{v}</li>)}</ul><pre>{JSON.stringify(run.metadata, null, 2)}</pre></details>
  </section>;
}

export default function SolarExplorer() {
  const [a,setA] = useState<Site>({...original}), [b,setB] = useState<Site>({latitude:30.04,longitude:31.24,utc_offset_hours:2});
  const [active,setActive] = useState('A');
  const [design,setDesign] = useState<Design>({capacity_kwp:100,tilt_deg:15,azimuth_deg:180,loss_percent:14,inverter_kw:100,mountingplace:'free',year:2019});
  const [options,setOptions] = useState<any>(null), [runs,setRuns] = useState<Run[]>([]), [fetchedKey,setFetchedKey] = useState('');
  const [busy,setBusy] = useState(false), [error,setError] = useState(''), [notice,setNotice] = useState(''), [online,setOnline] = useState(navigator.onLine);
  const [scenarios,setScenarios] = useState<any[]>([]), [scenario,setScenario] = useState(''), [asset,setAsset] = useState('added_rooftop');
  const [chosen,setChosen] = useState(0), [saved,setSaved] = useState<Record<string,string>>({});
  const key = JSON.stringify({a,b,design});
  const stale = !!runs.length && key !== fetchedKey;
  useEffect(() => { api('solar/options').then(setOptions).catch(e => setError(e.message)); api('scenarios').then(setScenarios).catch(e => setError(e.message)); }, []);
  useEffect(() => { const update = () => setOnline(navigator.onLine); window.addEventListener('online',update); window.addEventListener('offline',update); return () => {window.removeEventListener('online',update);window.removeEventListener('offline',update);}; }, []);
  async function action(work: () => Promise<void>) {setBusy(true);setError('');setNotice('');try {await work();} catch(e) {setError((e as Error).message);} finally {setBusy(false);}}
  function fetchRun(compare: boolean) { const snapshot = key; action(async () => {const data = await api(`solar/${compare ? 'compare' : 'fetch'}`, 'POST', compare ? {site_a:a,site_b:b,design} : {site:active === 'A' ? a : b,design});setRuns(compare ? [data.a,data.b] : [data]);setFetchedKey(snapshot);setChosen(0);setNotice(compare ? 'Both locations use the same fixed design and building-clock period. No design optimization was performed.' : 'Historical modeled production fetched and inspected. Save it before attaching.');}); }
  const siteFields = (site: Site, set: (v: Site) => void, label: string) => <fieldset><legend>Location {label}</legend><div className="scenario-form">{[['latitude','Latitude (°)'],['longitude','Longitude (°)'],['utc_offset_hours','Fixed site UTC offset (h)']].map(([field,title]) => <label key={field}>{title}<input aria-label={`${label} ${title}`} type="number" step="any" value={site[field as keyof Site]} onChange={e => set({...site,[field]:Number(e.target.value)})} /></label>)}</div></fieldset>;
  const selected = runs[chosen];
  return <main className="solar-workspace"><header className="page-header"><div><span className="eyebrow">LOCATION & PRODUCTION</span><h1>Solar Explorer</h1><p>Historical solar estimates. Identical-design location comparison.</p></div><a className="text-button" href="#scenarios">Scenarios & EMS →</a></header>
    <div className="notice loading">PVGIS modeled historical estimates — not measurements or forecasts. Historical building load with new-location PV is a <strong>counterfactual simulation</strong>, not measured performance of a relocated building.</div>
    {!online && <div role="alert" className="notice warning">Offline. Reconnect to fetch or save. Previously inspected results are retained with their original inputs.</div>}
    {error && <div role="alert" className="notice warning">{error} <button disabled={busy || !online} onClick={() => fetchRun(false)}>Retry selected location</button></div>}
    {notice && <div role="status" className="notice loading">{notice}</div>}
    <fieldset className="editor-lock" disabled={busy}><div className="solar-design-grid"><section className="panel"><div className="panel-heading"><h2>Choose locations</h2><label>Map sets location<select aria-label="Map sets location" value={active} onChange={e => setActive(e.target.value)}><option>A</option><option>B</option></select></label></div><LocationMap a={a} b={b} active={active} onPick={(latitude,longitude) => active === 'A' ? setA({...a,latitude,longitude}) : setB({...b,latitude,longitude})} />{siteFields(a,setA,'A')}{siteFields(b,setB,'B')}<button onClick={() => setA({...original})}>Restore A to original project coordinates</button><p className="fine-print">Original project: 13.74°, 100.53° (approximate, unverified). Protected profiles and building inputs are preserved.</p></section>
      <section className="panel"><h2>One shared PV design</h2><p className="fine-print">Applied identically to A and B. This compares locations; it does not optimize each design.</p><div className="scenario-form">{[['capacity_kwp','DC capacity (kWp)'],['tilt_deg','Tilt (° from horizontal)'],['azimuth_deg','Direction (° clockwise from north)'],['loss_percent','PVGIS system losses (%)'],['inverter_kw','Local inverter AC cap (kW)']].map(([field,label]) => <label key={field}>{label}<input aria-label={label} type="number" step="any" value={design[field as keyof Design]} onChange={e => setDesign({...design,[field]:Number(e.target.value)})} /></label>)}<label>Mounting assumption<select aria-label="Mounting assumption" value={design.mountingplace} onChange={e => setDesign({...design,mountingplace:e.target.value})}><option value="free">Free-standing / ventilated</option><option value="building">Building-integrated</option></select></label><label>Historical weather year<select aria-label="Historical weather year" value={design.year} onChange={e => setDesign({...design,year:Number(e.target.value)})}>{Array.from({length:19},(_,i) => 2005+i).map(y => <option key={y}>{y}</option>)}</select></label></div><p className="fine-print">PVGIS 5.3 · ERA5 · crystalline silicon · fixed design · terrain horizon. Available provider years: {options ? `${options.first_year}–${options.last_year}` : 'loading…'}. Boundary coverage can restrict the first/last year. Only the building year ({options?.building_year || 2019}) can attach; other years are inspection only.</p><p className="fine-print">North 0°, east 90°, south 180°, west 270°. Site offset is explicit metadata; analysis uses the same building-clock year at both locations. PVGIS includes losses once. The local cap estimates clipping of hourly averages; the provider does not model your configured inverter explicitly.</p>
        <div className="scenario-actions"><button className="primary" disabled={!online} onClick={() => fetchRun(false)}>Fetch selected location</button><button className="secondary" disabled={!online} onClick={() => fetchRun(true)}>Compare A and B</button></div></section></div></fieldset>
    {busy && <div role="status" className="notice loading">Working… provider requests can take up to a minute per location. No fallback data is substituted.</div>}
    {stale && <div className="notice warning">Design or location changed. Inspected results below are stale for the current form; fetch again before saving or attaching. Existing saved scenario revisions are unchanged until attachment.</div>}
    {!runs.length && !busy && <section className="panel"><h2>No production inspected yet</h2><p>Choose a location and fetch historical modeled production.</p></section>}
    <div className={runs.length === 2 ? 'solar-comparison' : ''}>{runs.map((run,i) => <Production key={run.id+i} run={run} label={runs.length === 2 ? `Location ${i ? 'B' : 'A'}` : 'Selected location'} inspect={day => action(async () => {const value = await api(`solar/runs/${run.id}?date=${day}`);setRuns(old => old.map((r,j) => j === i ? {...value,cache_hit:r.cache_hit} : r));})} />)}</div>
    {selected && <section className="panel"><h2>Save source & attach to a custom asset</h2><p className="fine-print">Saving preserves immutable production and complete provenance. Attaching saves a new scenario revision and makes its previous results stale. Rooftop capacity follows the explicitly attached design; ground layout/module count, enablement, meter limits and unknown financial terms must be completed in Scenarios & EMS.</p><fieldset className="editor-lock" disabled={busy || stale || !online}><div className="scenario-form"><label>Inspected source<select aria-label="Inspected source" value={chosen} onChange={e => setChosen(Number(e.target.value))}>{runs.map((r,i) => <option key={i} value={i}>{runs.length === 2 ? `Location ${i ? 'B' : 'A'}` : 'Selected location'} · {r.request.site.latitude}, {r.request.site.longitude}</option>)}</select></label><button className="primary" disabled={!selected.attachable_to_building_year} onClick={() => action(async () => {const value = await api(`solar/runs/${selected.id}/save`,'POST',{});setSaved({...saved,[selected.id]:value.id});setNotice('Immutable production source saved. Choose a custom scenario and asset to attach.');})}>Save production source</button><label>Custom scenario<select aria-label="Solar custom scenario" value={scenario} onChange={e => setScenario(e.target.value)}><option value="">Choose saved scenario</option>{scenarios.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label><label>Target PV asset<select aria-label="Target PV asset" value={asset} onChange={e => setAsset(e.target.value)}><option value="existing_rooftop">Existing rooftop</option><option value="added_rooftop">Added rooftop</option><option value="ground_plant">Ground plant</option></select></label><button disabled={!saved[selected.id] || !scenario} className="primary" onClick={() => action(async () => {const item = await api(`scenarios/${scenario}`);await api('solar/attach','POST',{scenario_id:scenario,expected_revision:item.revision,asset_id:asset,production_id:saved[selected.id],inverter_kw:selected.request.design.inverter_kw});setNotice('Source attached in a new saved revision. Results are stale. Open Scenarios & EMS, reopen this scenario, review enablement and assumptions, then recalculate.');})}>Attach to saved scenario</button><button onClick={() => action(async () => setScenarios(await api('scenarios')))}>Refresh scenarios</button></div></fieldset>{!selected.attachable_to_building_year && <p className="notice warning">Inspection only: this weather year cannot be remapped to the building year.</p>}<a href="#scenarios">Open Scenarios & EMS to review and recalculate →</a></section>}
  </main>;
}
