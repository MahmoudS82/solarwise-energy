"""Retrospective hourly rule replay; common inputs/start, no independent SOC solve."""
from datetime import date
from hashlib import sha256
from math import fsum
import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field

from .calculations import DispatchHour, onpeak
from .metered import calculate_metered
from .pv_assets import StrictModel, GroundAsset
from .scenarios import (ScenarioConflict, ScenarioNotFound, decode_inputs, encode, now,
                        source_reference, validate_config)

EMS_ENGINE_VERSION='battery-ems-rule-1'
BOUNDARY_TOLERANCE_KWH=1e-6


class EMSSettings(StrictModel):
    initial_energy_kwh: float|None = Field(None,ge=0,strict=True)
    terminal_condition: Literal['return_to_common_initial'] = 'return_to_common_initial'
    peak_target_kw: float = Field(500.0,ge=0,strict=True)
    charge_rule: Literal['offpeak_grid_then_surplus','pv_surplus_only'] = 'offpeak_grid_then_surplus'
    grid_charge_target_soc: float = Field(1.0,ge=0,le=1,strict=True)
    parameter_basis: Literal['in_sample_retrospective'] = 'in_sample_retrospective'


class CreateComparison(StrictModel):
    name:str=Field('Battery EMS comparison',min_length=1,max_length=100)
    scenario_id:str
    expected_revision:int=Field(ge=1,strict=True)
    settings:EMSSettings


def rule_dispatch(hours,pv_kw,tariff,battery,settings,kind):
    """Current interval average + prior energy only; no access to subsequent rows."""
    if len(hours)!=len(pv_kw):raise ValueError('Load/PV counts differ')
    energy=settings.initial_energy_kwh if battery else None
    if battery and (energy is None or not battery.minimum_kwh<=energy<=battery.capacity_kwh):
        raise ValueError('Enabled battery needs explicit common initial energy within its saved limits')
    if battery and kind=='peak_targeted':
        if settings.charge_rule=='offpeak_grid_then_surplus' and not battery.grid_charge:
            raise ValueError('Saved scenario disables grid charging. Choose PV-only or explicitly change the shared scenario first')
        if settings.charge_rule=='offpeak_grid_then_surplus' and settings.grid_charge_target_soc*battery.capacity_kwh < battery.minimum_kwh-1e-8:
            raise ValueError('Grid-charge target SOC is below the saved minimum SOC')
    result=[]
    for h,pv in zip(hours,pv_kw,strict=True):
        peak=onpeak(h.timestamp,tariff);net=h.building_kw-pv;charge=discharge=0.
        if battery:
            simple=kind=='simple_tou'
            allow_grid=battery.grid_charge if simple else settings.charge_rule=='offpeak_grid_then_surplus'
            target_energy=battery.target_kwh if simple else settings.grid_charge_target_soc*battery.capacity_kwh
            threshold=battery.discharge_threshold_kw if simple else settings.peak_target_kw
            # Existing TOU priority: off-peak target charging, otherwise PV surplus.
            if allow_grid and not peak:
                charge=max(0.,min(battery.power_kw,(target_energy-energy)/battery.efficiency))
            elif net<0:
                charge=max(0.,min(-net,battery.power_kw,(battery.capacity_kwh-energy)/battery.efficiency))
            if peak and net>threshold:
                discharge=max(0.,min(battery.power_kw,net-threshold,(energy-battery.minimum_kwh)*battery.efficiency))
            energy+=charge*battery.efficiency-discharge/battery.efficiency
        grid=net+charge-discharge
        result.append(DispatchHour(h.timestamp,h.building_kw,pv,peak,charge,discharge,energy,max(0.,grid),max(0.,-grid)))
    return tuple(result),settings.initial_energy_kwh if battery else None


def source_controls(config):
    inputs=decode_inputs(config['inputs']);b=inputs.battery
    return {'economics_mode':config.get('economics_mode','workbook_compatible'),
            'battery_enabled':config.get('asset_enabled',{}).get('battery',config.get('base_scenario') in ('S2','S3')),
            'minimum_energy_kwh':b.minimum_kwh,'capacity_kwh':b.capacity_kwh,'power_kw':b.power_kw,
            'suggested_initial_kwh':b.target_kwh,'suggestion_basis':'saved off-peak target, not fitted to future actual demand',
            'grid_charging_allowed':b.grid_charge,'simple_tou_discharge_threshold_kw':b.discharge_threshold_kw,
            'simple_tou_charge_target_kwh':b.target_kwh,'roundtrip_efficiency':b.roundtrip_efficiency}


def simulate_comparison(source,config,settings,production=None,rooftops=None):
    if config.get('economics_mode')!='corrected' or config.get('schema_version')!=3:
        raise ValueError('EMS requires an explicit schema-3 corrected custom scenario; protected/legacy conventions are not silently changed')
    inputs=decode_inputs(config['inputs']);battery=inputs.battery if config['asset_enabled']['battery'] else None
    initial=settings.initial_energy_kwh if battery else None
    if battery and (initial is None or not battery.minimum_kwh<=initial<=battery.capacity_kwh):
        raise ValueError('Specify one common initial battery energy within the saved minimum/maximum')
    common_hash=sha256(encode(config).encode()).hexdigest()
    runs={}
    for kind in ('simple_tou','peak_targeted'):
        def strategy(hours,pv,tariff,b):return rule_dispatch(hours,pv,tariff,b,settings,kind)
        calculation=calculate_metered(source,config,production,rooftops,dispatch_override=strategy)
        rows=calculation['hours'];end=rows[-1]['stored_kwh'] if battery else None
        previous=initial
        losses=[];cell_throughput=[];hours=[];exceed_count=0;exceed_energy=[];max_exceed=0.;power_limited=energy_limited=0
        for row in rows:
            charge,discharge=row['charge_kw'],row['discharge_kw']
            if battery:
                losses.append(charge*(1-battery.efficiency)+discharge*(1/battery.efficiency-1))
                cell_throughput.append(charge*battery.efficiency+discharge/battery.efficiency)
            excess=max(0.,row['grid_import_kw']-settings.peak_target_kw) if row['onpeak'] else 0.
            need=max(0.,row['load_kw']-row['available_building_pv_kw']-settings.peak_target_kw)
            pl=bool(battery and excess>1e-6 and need>battery.power_kw+1e-6)
            el=bool(battery and excess>1e-6 and need>(previous-battery.minimum_kwh)*battery.efficiency+1e-6)
            power_limited+=pl;energy_limited+=el
            if excess>1e-6:exceed_count+=1;exceed_energy.append(excess);max_exceed=max(max_exceed,excess)
            keep=('timestamp','load_kw','pv_kw','available_building_pv_kw','onpeak','charge_kw','discharge_kw','stored_kwh',
                  'grid_import_kw','building_export_kw','building_curtailed_kw','plant_export_kw','plant_curtailed_kw',
                  'building_source','floor_sources','plant_quality_flag','rooftop_quality_flags')
            hours.append({**{k:row[k] for k in keep},'soc_percent':row['stored_kwh']/battery.capacity_kwh*100 if battery else None,
                          'start_soc_percent':previous/battery.capacity_kwh*100 if battery else None,
                          'target_excess_kw':excess,'power_limited':pl,'energy_limited':el})
            previous=row['stored_kwh']
        total_charge=fsum(r['charge_kw'] for r in rows);total_discharge=fsum(r['discharge_kw'] for r in rows)
        loss=fsum(losses)
        delta=end-initial if battery else 0.
        if abs(total_charge-total_discharge-delta-loss)>1e-6:
            raise ValueError('EMS battery energy/loss accounting failed')
        monthly=[]
        for month in calculation['monthly']:
            selected=[r for r in hours if int(r['timestamp'][5:7])==month['month']]
            peak=max((r for r in selected if r['onpeak']),key=lambda r:r['grid_import_kw'],default=None)
            if abs(month['demand_thb']-month['peak_kw']*inputs.tariff.demand_thb_kw)>1e-6:
                raise ValueError('Monthly demand charges do not match on-peak import peaks')
            monthly.append({**month,'peak_time':peak['timestamp'] if peak else None,
                            'target_exceedance_hours':sum(r['target_excess_kw']>1e-6 for r in selected),
                            'maximum_target_excess_kw':max((r['target_excess_kw'] for r in selected),default=0.)})
        grid_charge=fsum(max(0.,r['charge_kw']-fsum(f['to_battery_kw'] for f in r['asset_flows'].values())) for r in rows)
        pv_hash=sha256(encode({'building':[r['available_building_pv_kw'] for r in rows],
                              'separate_plant':[r['asset_flows']['ground_plant']['available_kw'] if calculation['accounting']['connection_mode']=='separate_export_meter' else 0. for r in rows]}).encode()).hexdigest()
        runs[kind]={'name':'Existing simple TOU' if kind=='simple_tou' else 'Peak-targeted discharge',
                    'settings':{'discharge_threshold_kw':inputs.battery.discharge_threshold_kw,'grid_charge':inputs.battery.grid_charge,'charge_target_kwh':inputs.battery.target_kwh} if kind=='simple_tou' else settings.model_dump(),
                    'common_input_hash':common_hash,'available_pv_hash':pv_hash,'monthly':monthly,'hours':hours,
                    'annual':{'building_bill_thb':calculation['accounting']['building_bill_thb'],
                        'building_import_charges_thb':calculation['accounting']['building_import_charges_thb'],
                        'combined_net_energy_expenditure_thb':calculation['accounting']['combined_net_energy_expenditure_thb'],
                        'plant_sales_revenue_thb':calculation['accounting']['plant_sales_revenue_thb'],
                        'plant_operating_costs_thb':calculation['accounting']['plant_operating_costs_thb'],
                        'grid_import_kwh':calculation['annual']['import_kwh'],'charge_kwh':total_charge,'discharge_kwh':total_discharge,
                        'grid_charge_kwh':grid_charge,'pv_charge_kwh':total_charge-grid_charge,'battery_losses_kwh':loss,
                        'ac_throughput_kwh':total_charge+total_discharge,'cell_throughput_kwh':fsum(cell_throughput),
                        'target_exceedance_hours':exceed_count,'above_target_import_kwh':fsum(exceed_energy),
                        'maximum_target_excess_kw':max_exceed,'power_limited_exceedance_hours':power_limited,
                        'energy_limited_exceedance_hours':energy_limited},
                    'boundary':{'initial_kwh':initial,'final_kwh':end,'residual_kwh':delta,
                                'passed':battery is None or abs(delta)<=BOUNDARY_TOLERANCE_KWH,'terminal_credit_thb':0.},
                    'physical_checks':calculation['physical_checks']}
    a,b=runs.values()
    if a['common_input_hash']!=b['common_input_hash'] or a['available_pv_hash']!=b['available_pv_hash']:
        raise ValueError('Comparison input or pre-dispatch PV identity changed between strategies')
    # Separate-meter exports/revenue are independent of either building controller.
    separate=config['ground']['enabled'] and config['ground']['connection_mode']=='separate_export_meter'
    if separate:
        if a['annual']['plant_sales_revenue_thb']!=b['annual']['plant_sales_revenue_thb'] or any(x['plant_export_kw']!=y['plant_export_kw'] for x,y in zip(a['hours'],b['hours'],strict=True)):
            raise ValueError('Separate-meter plant changed during a building-only control comparison')
    reasons=[]
    if not battery:reasons.append('Battery is disabled; an EMS battery comparison is not applicable')
    for name,r in runs.items():
        if not r['boundary']['passed']:reasons.append(f'{name} cannot return to the explicit common initial energy; residual {r["boundary"]["residual_kwh"]:.6f} kWh')
    fair=not reasons
    def difference(key):
        x,y=a['annual'][key],b['annual'][key]
        return x-y if fair and x is not None and y is not None else None
    return {'strategies':runs,'fair_comparison':fair,'comparison_status':'fair' if fair else 'not_applicable' if not battery else 'unfair_boundary',
            'reasons':reasons,'building_bill_saving_thb':difference('building_bill_thb'),
            'import_charge_saving_thb':difference('building_import_charges_thb'),
            'combined_expenditure_saving_thb':difference('combined_net_energy_expenditure_thb'),
            'separate_meter_plant_unchanged':separate,'source_controls':source_controls(config),
            'period':{'start':source.hours[0].timestamp.isoformat(),'end':source.hours[-1].timestamp.isoformat(),'interval_hours':1},
            'interpretation':'In-sample retrospective hourly replay. Rules use the current hourly-average row and prior battery state only; no future actual demand lookahead. Not optimal, AI-controlled, or a live device controller.',
            'assumptions':['Identical saved load/PV/equipment/enablement/meters/export caps/tariff/finance and corrected mode for both strategies.',
                'Explicit matching initial energy; both must return to that energy without independent fixed-point solves, forced final charging, or terminal credits.',
                'Simple TOU retains saved grid-charge priority, off-peak target and discharge threshold. Candidate discharges on-peak above the explicit target; charge rule and SOC target are explicit control choices.',
                'Off-peak target charging takes priority, otherwise surplus PV charges up to battery capacity. PV-only never grid-charges. Grid charging cannot exceed saved permission.',
                'Target exceedance is imported energy above an on-peak target, not unserved load. Demand charges use actual on-peak monthly maxima.',
                'Capex/fixed O&M/finance assumptions are shared; no dispatch-dependent aging, forecast, flexible-load shifting or new lifecycle NPV/IRR is claimed.',
                'Input parameters may be selected using the same historical year: no out-of-sample performance claim. Hourly averages are retrospective inputs, not instantaneous measurements.']}


class EMSStore:
    def __init__(self,store):
        self.store=store
        with store.connection() as db:
            db.execute('CREATE TABLE IF NOT EXISTS ems_comparisons (id TEXT PRIMARY KEY,payload TEXT NOT NULL,created_at TEXT NOT NULL,metadata TEXT)')
            if 'metadata' not in [r['name'] for r in db.execute('PRAGMA table_info(ems_comparisons)')]:
                db.execute('ALTER TABLE ems_comparisons ADD COLUMN metadata TEXT')
            for row in db.execute('SELECT id,payload FROM ems_comparisons WHERE metadata IS NULL').fetchall():
                db.execute('UPDATE ems_comparisons SET metadata=? WHERE id=?',(encode(self.metadata(json.loads(row['payload']))),row['id']))

    @staticmethod
    def metadata(payload):
        return {k:payload[k] for k in ('name','scenario_id','scenario_revision','engine_version')} | {
            'source_sha256':payload['source']['sha256'],'fair_comparison':payload['results']['fair_comparison']}

    def source(self,ident,source):
        item=self.store.get(ident,source)
        return {'id':ident,'name':item['name'],'revision':item['revision'],'source_mismatch':item['source_mismatch'],
                **source_controls(item['config'])}

    def create(self,request,source):
        item=self.store.get(request.scenario_id,source)
        if item['revision']!=request.expected_revision or item['source_mismatch']:
            raise ScenarioConflict('Saved scenario revision/source changed; reopen the source before running EMS')
        config=validate_config(item['config'])
        ground=GroundAsset.model_validate(config.get('ground',{}))
        production=self.store.production(ground.production_id) if ground.enabled and ground.production_id else None
        rooftops={k:self.store.production(v['production_id']) for k,v in config.get('asset_sources',{}).items() if v and config['asset_enabled'][k]}
        if any(p['metadata']['kind']!='pvgis_modeled_historical' for p in rooftops.values()):
            raise ValueError('Rooftop provider overrides require validated PVGIS production')
        results=simulate_comparison(source,config,request.settings,production,rooftops)
        inputs={'scenario_id':item['id'],'scenario_name':item['name'],'scenario_revision':item['revision'],'config_snapshot':config,
                'source':source_reference(source),'settings':request.settings.model_dump(),'engine_version':EMS_ENGINE_VERSION}
        payload={'name':request.name,**inputs,'input_hash':sha256(encode(inputs).encode()).hexdigest(),
                 'result_hash':sha256(encode(results).encode()).hexdigest(),'results':results}
        ident='ems-'+sha256(encode(payload).encode()).hexdigest()
        try: unchanged=sha256(source.path.read_bytes()).hexdigest()==source.sha256
        except OSError:unchanged=False
        if not unchanged:
            raise ScenarioConflict('Workbook changed during EMS calculation; restart/reopen the source')
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute('SELECT revision FROM scenarios WHERE id=?',(item['id'],)).fetchone()
            if not current or current[0]!=item['revision']:
                raise ScenarioConflict('Scenario changed during comparison. Reopen and run again')
            db.execute('INSERT OR IGNORE INTO ems_comparisons (id,payload,created_at,metadata) VALUES (?,?,?,?)',(ident,encode(payload),now(),encode(self.metadata(payload))))
        return self.get(ident,source)

    def get(self,ident,source,selected_day=None):
        with self.store.connection() as db:row=db.execute('SELECT * FROM ems_comparisons WHERE id=?',(ident,)).fetchone()
        if not row:raise ScenarioNotFound(ident)
        record=json.loads(row['payload'])
        if ident!='ems-'+sha256(encode(record).encode()).hexdigest() or record['result_hash']!=sha256(encode(record['results']).encode()).hexdigest():
            raise ValueError('Stored EMS comparison failed its integrity hash')
        with self.store.connection() as db:
            current=db.execute('SELECT revision FROM scenarios WHERE id=?',(record['scenario_id'],)).fetchone()
        stale=not current or current['revision']!=record['scenario_revision']
        stale=stale or record['source']['sha256']!=source.sha256 or record['engine_version']!=EMS_ENGINE_VERSION
        day=selected_day or date.fromisoformat(max(record['results']['strategies']['simple_tou']['hours'],key=lambda h:h['load_kw'])['timestamp'][:10])
        for strategy in record['results']['strategies'].values():
            strategy['hours']=[h for h in strategy['hours'] if h['timestamp'].startswith(day.isoformat())]
            if not strategy['hours']:raise LookupError('No comparison intervals for this profile date')
        return {'id':ident,'created_at':row['created_at'],'stale':stale,'profile_date':day.isoformat(),**record}

    def listing(self,source):
        with self.store.connection() as db:
            rows=db.execute('SELECT id,metadata,created_at FROM ems_comparisons ORDER BY rowid DESC').fetchall()
            items=[]
            for row in rows:
                p=json.loads(row['metadata'])
                current=db.execute('SELECT revision FROM scenarios WHERE id=?',(p['scenario_id'],)).fetchone()
                stale=not current or current['revision']!=p['scenario_revision']
                items.append({'id':row['id'],**p,'created_at':row['created_at'],
                              'stale':stale or p['source_sha256']!=source.sha256 or p['engine_version']!=EMS_ENGINE_VERSION})
        return items


def make_ems_router(ready,store):
    archive=EMSStore(store);router=APIRouter(prefix='/api/ems',tags=['Battery EMS simulation, not device control'])
    def call(function,*args):
        source,_=ready()
        try:return function(*args,source)
        except PermissionError as exc:raise HTTPException(403,{'message':str(exc)}) from exc
        except ScenarioNotFound as exc:raise HTTPException(404,{'message':'Scenario/comparison not found'}) from exc
        except ScenarioConflict as exc:raise HTTPException(409,{'message':str(exc)}) from exc
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:raise HTTPException(422,{'message':str(exc)}) from exc
        except LookupError as exc:raise HTTPException(404,{'message':str(exc)}) from exc
    @router.get('/options')
    def options():return call(lambda s:{'scenarios':store.list(s),'comparisons':archive.listing(s)})
    @router.get('/source/{ident}')
    def source_info(ident:str):return call(archive.source,ident)
    @router.post('')
    def create(payload:CreateComparison):
        if not payload.name.strip():raise HTTPException(422,{'message':'Comparison name cannot be blank'})
        return call(archive.create,payload)
    @router.get('/{ident}')
    def get(ident:str,day:date|None=None):return call(lambda i,s:archive.get(i,s,day),ident)
    return router
