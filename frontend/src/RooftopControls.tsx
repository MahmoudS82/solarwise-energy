type Sizing={mode:'capacity'|'modules'|'workbook_default';module_count:number|null;module_rating_wp:number|null};
type Props={config:any;onChange:(patch:any)=>void};

export default function RooftopControls({config,onChange}:Props){
 const pv=config.inputs.pv;
 const defaults:Record<string,Sizing>={existing_rooftop:{mode:'capacity',module_count:null,module_rating_wp:null},added_rooftop:{mode:pv.added_kwp_override==null?'workbook_default':'capacity',module_count:null,module_rating_wp:null}};
 const sizing:Record<string,Sizing>=config.rooftop_sizing||defaults;
 const update=(asset:string,patch:Partial<Sizing>)=>onChange({rooftop_sizing:{...sizing,[asset]:{...sizing[asset],...patch}}});
 const input=(field:string,v:number|null)=>onChange({inputs:{...config.inputs,pv:{...pv,[field]:v}}});
 return <fieldset className="rooftop-controls"><legend>Rooftop production & PV sizing</legend><p className="fine-print">Choose installed DC capacity, or a panel count and an explicit per-panel rating. DC kWp is a system size, not constant delivered power. Hourly production still follows the selected source, inverter and meter limits. Previews below are form arithmetic; Python resolves and validates saved sizing.</p>
  {['existing_rooftop','added_rooftop'].map(asset=>{
   const added=asset==='added_rooftop',spec=sizing[asset],label=added?'Added rooftop':'Existing rooftop';
   const areaCount=typeof pv.usable_m2==='number'&&typeof pv.module_m2==='number'&&pv.module_m2>0?Math.floor(pv.usable_m2/pv.module_m2+.5):null;
   const rawCapacity=spec.mode==='modules'?(spec.module_count!=null&&spec.module_rating_wp!=null?spec.module_count*spec.module_rating_wp/1000:null):spec.mode==='workbook_default'?(areaCount!=null&&pv.module_kw!=null?areaCount*pv.module_kw:null):pv[added?'added_kwp_override':'existing_kwp'];
   const capacity=typeof rawCapacity==='number'&&Number.isFinite(rawCapacity)?rawCapacity:null;
   const panelArea=added&&spec.mode==='modules'&&spec.module_count!=null&&pv.module_m2!=null?spec.module_count*pv.module_m2:null;
   const attached=config.asset_sources?.[asset];
   return <section className="pv-sizing-asset" key={asset}><h3>{label}</h3><div className="scenario-form">
    <label>{label} sizing mode<select aria-label={`${label} sizing mode`} value={spec.mode} onChange={e=>{const mode=e.target.value as Sizing['mode'];const patch:any={rooftop_sizing:{...sizing,[asset]:{mode,module_count:null,module_rating_wp:mode==='modules'&&added&&pv.module_kw!=null?pv.module_kw*1000:null}}};if(mode==='workbook_default')patch.inputs={...config.inputs,pv:{...pv,added_kwp_override:null}};if(mode==='capacity'&&added&&pv.added_kwp_override==null)patch.inputs={...config.inputs,pv:{...pv,added_kwp_override:areaCount!=null&&pv.module_kw!=null?areaCount*pv.module_kw:null}};onChange(patch);}}><option value="capacity">Installed capacity (kWp)</option><option value="modules">Panel count × panel rating (Wp)</option>{added&&<option value="workbook_default">Area-based formula · saved roof/module inputs</option>}</select></label>
    {spec.mode==='capacity'&&<label>{added?'Added rooftop capacity override (kWp)':'Existing rooftop capacity (kWp)'}<input aria-label={added?'Added rooftop capacity override (kWp)':'Existing rooftop capacity (kWp)'} type="number" min="0" step="any" value={pv[added?'added_kwp_override':'existing_kwp']??''} onChange={e=>input(added?'added_kwp_override':'existing_kwp',e.target.value===''?null:Number(e.target.value))}/></label>}
    {spec.mode==='modules'&&<><label>{label} panel count<input aria-label={`${label} panel count`} type="number" min="1" step="1" value={spec.module_count??''} onChange={e=>update(asset,{module_count:e.target.value===''?null:Number(e.target.value)})}/></label><label>{label} panel rating (Wp)<input aria-label={`${label} panel rating (Wp)`} type="number" min="0.01" step="any" value={spec.module_rating_wp??''} onChange={e=>update(asset,{module_rating_wp:e.target.value===''?null:Number(e.target.value)})}/></label></>}
    <label>{label} DC size preview (kWp)<input aria-label={`${label} DC size preview (kWp)`} readOnly value={capacity==null?'Unavailable':Number(capacity.toFixed(8))}/></label>
   </div>
   {added&&spec.mode!=='capacity'&&<><div className="scenario-form">{[['roof_m2','Declared roof area (m²)'],['usable_m2','Added usable roof budget (m²)'],['module_m2','Added panel surface area (m²)'],...(spec.mode==='workbook_default'?[['module_kw','Area-formula module rating (kW)']]:[])].map(([field,name])=><label key={field}>{name}<input aria-label={name} type="number" min="0" step="any" value={pv[field]} onChange={e=>input(field,e.target.value===''?null:Number(e.target.value))}/></label>)}</div><p className="fine-print">{spec.mode==='workbook_default'?`Saved area formula gives ${areaCount} modules using workbook half-up rounding; its existing rounding limitation is retained.`:panelArea==null?'Enter a count to check panel surface against the added-roof budget.':`Panel surface preview: ${panelArea.toFixed(2)} m² / ${pv.usable_m2} m² usable budget.`} This is a surface-area check, not structural, spacing or shading approval. Ground land has its own independent constraint.</p>{panelArea!=null&&panelArea>pv.usable_m2+1e-6&&<p className="notice warning">Panel surface exceeds the added-roof budget. Recalculation will reject it; no count is rounded down automatically.</p>}</>}
   {!added&&<p className="fine-print">The supplied existing array is 20 kWp; its actual panel count/rating and occupied area are unverified. Panel mode requires your explicit design assumptions and does not imply roof feasibility.</p>}
   {spec.mode==='capacity'&&<p className="fine-print">Capacity mode does not infer a physical panel count or verify rooftop fit. Use panel mode for an explicit count/rating design.</p>}
   {attached&&capacity!=null&&Math.abs(attached.capacity_kwp-capacity)>1e-8&&<p className="notice warning">Size differs from the attached PVGIS source. Save the design, then fetch and attach matching production before recalculation; the source will not be silently rescaled.</p>}
  </section>;
  })}
  <label>New-array profile<select aria-label="New-array profile" value={pv.new_profile_switch} onChange={e=>input('new_profile_switch',Number(e.target.value))}><option value={1}>Supplied new-array table</option><option value={2}>Existing-array shape</option></select></label>
 </fieldset>;
}
