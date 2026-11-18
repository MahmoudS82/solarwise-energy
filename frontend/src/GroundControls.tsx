import { useEffect, useState } from 'react';

type Props = {
  value: Record<string, any>; buildingLimit: number | null;
  onChange: (value: Record<string, any>) => void; onBuildingLimit: (value: number | null) => void;
  api: (path: string, method?: string, body?: unknown) => Promise<any>;
  onBusy: (value: boolean) => void;
  preset?: Record<string, any>;
};

export default function GroundControls({ value: g, buildingLimit, onChange, onBuildingLimit, api, onBusy, preset }: Props) {
  const [sources, setSources] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [declaration, setDeclaration] = useState('simulation');
  const [stage, setStage] = useState('ac_before_inverter_limit');
  const [reference, setReference] = useState('');
  const [peak, setPeak] = useState(.75);
  const [presetStage, setPresetStage] = useState('');
  const [confirmedBasis, setConfirmedBasis] = useState(false);
  useEffect(() => { api('/production/sources').then(setSources).catch(e => setError(e.message)); }, [api]);
  const selected = sources.find(s => s.id === g.production_id);
  const moduleMode=g.sizing_mode==='modules';
  const effectiveCapacity=moduleMode?(g.module_count!=null&&g.module_rating_kw!=null?g.module_count*g.module_rating_kw:null):g.capacity_kwp;
  const set = (field: string, v: unknown) => onChange({ ...g, [field]: v });
  const num = (field: string, label: string, step = 'any') => <label key={field}>{label}<input aria-label={label} type="number" step={step} readOnly={field==='capacity_kwp'&&moduleMode} value={(field==='capacity_kwp'?effectiveCapacity:g[field]) ?? ''} onChange={e => set(field, e.target.value === '' ? null : Number(e.target.value))} /></label>;
  function design() {
    const fields = ['latitude', 'longitude', 'utc_offset_hours', 'tilt_deg', 'azimuth_deg'];
    if (fields.some(k => g[k] === null || g[k] === undefined)) throw new Error('Enter plant coordinates, source timezone offset, tilt and orientation first.');
    return Object.fromEntries(fields.map(k => [k, g[k]]));
  }
  async function production(hypothetical: boolean) {
    setBusy(true); onBusy(true); setError('');
    try {
      let source;
      if (hypothetical) source = await api('/production/hypothetical', 'POST', { design: design(), peak_kw_per_kwp: peak, name: 'Hypothetical daylight sine profile' });
      else {
        if (!file) throw new Error('Select an hourly CSV file first.');
        source = await api('/production/import', 'POST', { name: file.name, declaration, design: design(),
          reference: reference || `User supplied file: ${file.name}`, power_stage: stage,
          reference_capacity_kwp: effectiveCapacity, reference_inverter_kw: g.inverter_kw,
          units: 'kW_per_kWp', losses_included: true, csv_text: await file.text() });
      }
      setSources(await api('/production/sources')); set('production_id', source.id);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); onBusy(false); }
  }
  async function attachPreset() {
    setBusy(true); onBusy(true); setError('');
    try {
      const source = await api('/production/presets/S4', 'POST', {design:design(), power_stage:presetStage,
        reference_inverter_kw:presetStage==='ac_after_inverter_limit'?g.inverter_kw:null,
        confirm_source_applicability:confirmedBasis, losses_already_included:confirmedBasis});
      setSources(await api('/production/sources')); set('production_id',source.id); setConfirmedBasis(false);
    } catch(e) {setError((e as Error).message);}
    finally {setBusy(false); onBusy(false);}
  }
  return <section className="ground-controls">
    <fieldset><legend>Ground-mounted PV · simulation asset</legend>
      <div className="scenario-form"><label className="check-label"><input aria-label="Enable ground plant" type="checkbox" checked={g.enabled ?? false} onChange={e => set('enabled', e.target.checked)} />Enable ground plant</label>
        <label>Connection mode<select aria-label="Connection mode" value={g.connection_mode || 'behind_building_meter'} onChange={e => set('connection_mode', e.target.value)}><option value="behind_building_meter">Behind the building meter</option><option value="separate_export_meter">Separate export meter</option></select></label>
        <button type="button" className="secondary" onClick={() => onChange({ ...g, enabled: true, latitude: 13.74, longitude: 100.53, utc_offset_hours: 7, tilt_deg: 25, azimuth_deg: 180,
          capacity_kwp: 100, module_count: 200, module_rating_kw: .5, inverter_kw: 60, export_limit_kw: 40,
          land_area_m2: 2000, usable_fraction: .8, module_length_m: 2, module_width_m: 1, modules_per_row: 20,
          row_pitch_m: 4, setback_m: 2, access_area_m2: 100, production_id: null })}>Load hypothetical design example</button>
      </div><p className="simulation-note">Both connection modes are simulation choices. No connection or sale tariff is implied approved. The example replaces physical design inputs only; financial blanks remain unknown.</p>
      <div className="scenario-form"><label>Ground PV sizing mode<select aria-label="Ground PV sizing mode" value={g.sizing_mode||'capacity'} onChange={e=>set('sizing_mode',e.target.value)}><option value="capacity">Installed capacity · validate count/rating</option><option value="modules">Panel count × rating · derive capacity</option></select></label>{num('capacity_kwp', 'Ground capacity (kWp)')}{num('module_count', 'Ground module count', '1')}{num('module_rating_kw', 'Ground module rating (kW)')}{num('inverter_kw', 'Ground inverter capacity (kW)')}</div><p className="fine-print">Panel mode derives DC kWp from the integer count × per-panel kW (0.55 kW = 550 Wp). Capacity mode still needs a matching physical count/rating for land layout; arbitrary kWp never rounds a count automatically. Inverter AC power and export limits are separate. Preview arithmetic is validated in Python on save.</p>
      <div className="scenario-form">{num('latitude', 'Plant latitude')}{num('longitude', 'Plant longitude')}{num('utc_offset_hours', 'Plant UTC offset (hours)')}{num('tilt_deg', 'Plant tilt (degrees)')}{num('azimuth_deg', 'Plant orientation (degrees clockwise from north)')}</div>
      <div className="scenario-form">{num('loss_percent','Plant PVGIS system losses (%)')}<label>Plant PVGIS mounting assumption<select aria-label="Plant PVGIS mounting assumption" value={g.mountingplace || ''} onChange={e => set('mountingplace',e.target.value || null)}><option value="">Not configured / non-PVGIS source</option><option value="free">Free-standing / ventilated</option><option value="building">Building-integrated</option></select></label></div>
      <div className="scenario-form"><label>Shared building-meter export limit (kW)<input aria-label="Shared building-meter export limit (kW)" type="number" min="0" value={buildingLimit ?? ''} onChange={e => onBuildingLimit(e.target.value === '' ? null : Number(e.target.value))} /></label>{num('export_limit_kw', 'Separate plant-meter export limit (kW)')}</div>
      <p className="fine-print">A cap of 0 means no export. Enabled ground PV needs an explicit limit on its selected meter. Building cap is shared across both rooftops and behind-meter ground PV; a separate-meter plant never offsets building imports or demand. A blank building cap retains legacy unlimited export only when no ground plant uses that meter.</p>
    </fieldset>
    <fieldset><legend>Independent ground land & layout</legend><div className="scenario-form">{num('land_area_m2', 'Land area (m²)')}{num('usable_fraction', 'Usable land fraction')}{num('module_length_m', 'Module length (m)')}{num('module_width_m', 'Module width (m)')}{num('modules_per_row', 'Modules per row', '1')}{num('row_pitch_m', 'Row pitch including spacing (m)')}{num('setback_m', 'Setback on each side (m)')}{num('access_area_m2', 'Additional access area (m²)')}</div><p className="fine-print">Conservative rectangular rows: (row count × pitch + 2 × setback) × (row width + 2 × setback) + access area. Last row reserves a full row footprint. Pitch must fit the tilted module projection. This validates area, not shading or engineering eligibility. Rooftop area is not borrowed for the plant.</p></fieldset>
    <fieldset><legend>Ground production source · hourly averages</legend>
      {preset?.id==='S4'&&<div className="notice warning"><h3>S4 · Repeated monthly representative day</h3><p>1,000 × 550 Wp = 550 kWp DC · crystalline silicon · fixed 15° tilt · 13.738 N, 100.529 E. Source-reported losses: 14% (provenance only, never applied again).</p>{preset.notices.map((text:string)=><p key={text}>{text}</p>)}<p>Input profile before simulation limits: <strong>767,489.25 kWh / 2019</strong>. Monthly values below are reconstructed, not independently verified against the missing plant screenshot.</p><div className="table-scroll"><table><caption>Reconstructed input-profile monthly energy (kWh), before inverter/export limits</caption><thead><tr><th>Month</th><th>kWh</th></tr></thead><tbody>{preset.expected_monthly_kwh.map((v:number,i:number)=><tr key={i}><td>2019-{String(i+1).padStart(2,'0')}</td><td>{v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}</td></tr>)}</tbody></table></div><p>Original orientation is ambiguous. Enter an explicitly confirmed/assumed source direction above using clockwise from north: south = 180°. This does not verify the original image.</p><label>Preset production AC/clipping basis<select aria-label="Preset production AC/clipping basis" value={presetStage} onChange={e=>{setPresetStage(e.target.value);setConfirmedBasis(false);}}><option value="">Requires confirmation</option><option value="ac_before_inverter_limit">Loss-adjusted AC-equivalent, before configured inverter cap</option><option value="ac_after_inverter_limit">Already clipped at the entered inverter rating</option></select></label><label className="check-label"><input aria-label="Confirm S4 production applicability" type="checkbox" checked={confirmedBasis} onChange={e=>setConfirmedBasis(e.target.checked)}/>I explicitly confirm/assume the entered direction and AC/clipping basis apply to this profile, with system losses already included. This is a user assumption, not verified source evidence.</label><button type="button" disabled={busy||!presetStage||!confirmedBasis||g.azimuth_deg==null} onClick={attachPreset}>Attach bundled S4 production</button></div>}
      <p className="fine-print">Ground PV never inherits rooftop production. Imports must cover all 8,760 source intervals, with explicit timezone offsets and quality flags. Header: <code>timestamp,power_kw_per_kwp,quality_flag</code>. Values are AC-equivalent kW per kWp; losses are already included. Select whether inverter clipping is already included.</p>
      {error && <div role="alert" className="notice warning">{error}</div>}
      <div className="scenario-form"><label>Saved ground production source<select aria-label="Saved ground production source" value={g.production_id || ''} onChange={e => set('production_id', e.target.value || null)}><option value="">No source selected</option>{sources.map(s => <option key={s.id} value={s.id}>{s.metadata.name} · {s.metadata.declaration}</option>)}</select></label></div>
      {selected && <div className="notice loading"><strong>{selected.metadata.profile_basis==='repeated_monthly_representative_day'?'Repeated monthly representative day — old-system reconstruction, not measurements':selected.metadata.kind === 'pvgis_modeled_historical' ? 'PVGIS modeled historical production — not measurements or a forecast' : selected.metadata.declaration === 'hypothetical' ? 'Hypothetical production — not measured or PVGIS' : selected.metadata.declaration === 'user_declared_measurement_unverified' ? 'User-declared measurements — not independently verified' : 'User-supplied simulation — not measurements'}</strong><p>{selected.metadata.reference} · {selected.metadata.power_stage}</p>{selected.metadata.preset_id==='S4'&&<p>Input-profile annual energy: 767,489.25 kWh before limits. Direction/loss/clipping applicability is user-confirmed, not independently verified. Resizing requires a new matching source.</p>}</div>}
      <div className="production-options"><div><h3>Import an hourly file</h3><div className="scenario-form"><label>Hourly production CSV<input aria-label="Hourly production CSV" type="file" accept=".csv,text/csv" onChange={e => setFile(e.target.files?.[0] || null)} /></label><label>Production classification<select aria-label="Production classification" value={declaration} onChange={e => setDeclaration(e.target.value)}><option value="simulation">Simulation</option><option value="hypothetical">Hypothetical</option><option value="user_declared_measurement_unverified">User-declared measurement (unverified)</option></select></label><label>Inverter clipping in file<select aria-label="Inverter clipping in file" value={stage} onChange={e => setStage(e.target.value)}><option value="ac_before_inverter_limit">Not included — apply configured inverter limit</option><option value="ac_after_inverter_limit">Already included — do not apply twice</option></select></label><label>Production reference / assumptions<input aria-label="Production reference / assumptions" value={reference} onChange={e => setReference(e.target.value)} /></label></div><button type="button" className="secondary" disabled={busy || !file} onClick={() => production(false)}>Validate and import CSV</button></div>
        <div><h3>Explicit development profile</h3><p className="fine-print">Synthetic sine curve, 06:00–18:00 in the entered timezone. Ignores weather and location/tilt yield. Never represented as measurements or PVGIS. Design changes require a matching source.</p><label className="standalone-label">Hypothetical peak (kW/kWp)<input aria-label="Hypothetical peak (kW/kWp)" type="number" min="0.01" max="1" step=".01" value={peak} onChange={e => setPeak(Number(e.target.value))} /></label><button type="button" className="secondary" disabled={busy} onClick={() => production(true)}>Generate hypothetical production</button></div></div>
      {busy && <p role="status">Validating production…</p>}
    </fieldset>
    <fieldset><legend>Ground sale terms & costs · explicit THB inputs</legend><p className="fine-print">Blank is missing, not zero. Physical simulation can proceed without known money inputs. A disabled plant is treated as unbuilt; its incremental costs are excluded. No workbook export price is inherited by this asset.</p><div className="scenario-form">{num('sale_price_thb_kwh', 'Plant sale price (THB/kWh)')}{num('sale_tax_fraction', 'Plant sales tax fraction')}{num('capex_thb', 'Plant installed capex (THB)')}{num('annual_om_thb', 'Plant annual O&M (THB)')}{num('annual_land_lease_thb', 'Plant annual land lease (THB)')}{num('annual_connection_thb', 'Plant annual connection / service costs (THB)')}</div>
      <div className="scenario-form">{[['sale_price_status', 'Sale-price status'], ['costs_status', 'Cost status'], ['eligibility_status', 'Connection eligibility status']].map(([field, label]) => <label key={field}>{label}<select aria-label={label} value={g[field] || 'unverified'} onChange={e => set(field, e.target.value)}><option value="unverified">Unverified</option>{field !== 'eligibility_status' && <option value="hypothetical">Hypothetical</option>}<option value="evidence_supplied">Evidence supplied (user reference)</option></select></label>)}</div><div className="scenario-form">{[['sale_evidence', 'Sale-price evidence reference'], ['costs_evidence', 'Costs evidence reference'], ['eligibility_evidence', 'Connection evidence reference']].map(([field, label]) => <label key={field}>{label}<input aria-label={label} value={g[field] || ''} onChange={e => set(field, e.target.value)} /></label>)}</div><p className="fine-print">Fixed THB per exported kWh within the source year, before explicit sales tax. Lifecycle results use saved escalation/degradation assumptions. Costs allocated by calendar days. Evidence references are user supplied and are not automatically verified or approved.</p>
    </fieldset>
  </section>;
}
