"""Read-only economics projections from calculated THB results, never engine edits."""
from dataclasses import asdict
from hashlib import sha256
from math import fsum

from fastapi import APIRouter, HTTPException
from typing import Literal

from .calculations import cashflows
from .scenarios import BUILTINS, ScenarioNotFound, encode, decode_inputs


def total(rows, field):
    values = [r.get(field) for r in rows]
    return None if any(v is None for v in values) else fsum(values)


def project(ident, source, model, store):
    if ident in BUILTINS:
        scenario = model.scenarios[ident]
        metrics = dict(scenario.metrics)
        months = [asdict(m) for m in scenario.months]
        mode, config = 'workbook_compatible', asdict(model.inputs)
        flags = {'battery':ident in ('S2','S3')}
        identity = {'id':ident,'name':ident,'revision':None,'read_only':True,'snapshot_hash':sha256(encode({'id':ident,'inputs':config}).encode()).hexdigest()}
        initial = model.inputs.battery.minimum_kwh if flags['battery'] else None
        final = scenario.hours[-1].stored_kwh
        financial = {**metrics,'payback':asdict(scenario.payback),'irr':asdict(scenario.irr)}
        flows = list(scenario.cashflows_thb)
        ledger = {'building_import_charges':fsum(m['demand_thb']+m['energy_thb']+m['service_thb']+m['ft_thb']+m['vat_thb'] for m in months),
                  'rooftop_export_credit':total(months,'export_revenue_thb'),'building_export_credit':total(months,'export_revenue_thb'),
                  'building_bill':metrics['bill_thb'],'plant_sales_revenue':None,'plant_sales_gross':None,'plant_sales_tax':None,
                  'separate_meter_plant_revenue':None,'plant_operating_costs':None,
                  'combined_net_energy_expenditure':metrics['bill_thb']}
        ground_enabled, behind = False, False
        source_status = 'protected workbook input; supplied tariff/costs unverified; monthly typical-day modeled PV'
        reference_bill = model.scenarios['S0'].metrics['bill_thb']
        sources = []
        source_hash = source.sha256
        calculated_at = None
    else:
        item = store.get(ident,source)
        identity = {k:item[k] for k in ('id','name','revision')}
        identity.update(read_only=False, snapshot_hash=sha256(encode(item['config']).encode()).hexdigest())
        if item['stale']:
            return {'identity':identity,'status':'stale' if item['last_result'] else 'empty','result':None,
                    'message':'Saved results are stale; reopen and recalculate in Scenarios & EMS' if item['last_result'] else 'No calculated result. Recalculate in Scenarios & EMS',
                    'source_status':'source_mismatch' if item['source_mismatch'] else 'saved source; no current calculation'}
        result = item['last_result']['summary']
        config = item['config']['inputs']
        inputs = decode_inputs(config)
        flags = item['config'].get('asset_enabled', {'battery':item['config']['base_scenario'] in ('S2','S3')})
        mode = result.get('economics_mode','workbook_compatible')
        financial, months = result['annual'],result['monthly']
        physical = result.get('physical_checks',{})
        initial = physical.get('initial_battery_energy_kwh',inputs.battery.minimum_kwh if flags['battery'] else None)
        final = physical.get('final_battery_energy_kwh')
        if final is None and flags['battery']:
            # Legacy schema-1 results omit this summary, so read their saved hourly tail.
            saved = store.result(ident,source)
            final = saved['hours'][-1]['stored_kwh']
        ground = result.get('ground') or {}
        ground_enabled = bool(ground.get('enabled'))
        behind = ground_enabled and ground.get('connection_mode') == 'behind_building_meter'
        a = result.get('accounting')
        if a:
            keys = ['building_import_charges','rooftop_export_credit','building_export_credit','building_bill',
                    'plant_sales_revenue','plant_sales_gross','plant_sales_tax','plant_operating_costs','combined_net_energy_expenditure']
            ledger = {k:a.get(k+'_thb') for k in keys}
            ledger['separate_meter_plant_revenue'] = a.get('plant_sales_revenue_thb') if ground_enabled and not behind else None
        else:
            ledger = {'building_import_charges':fsum(m['demand_thb']+m['energy_thb']+m['service_thb']+m['ft_thb']+m['vat_thb'] for m in months),
                      'rooftop_export_credit':total(months,'export_revenue_thb'),'building_export_credit':total(months,'export_revenue_thb'),
                      'building_bill':financial['bill_thb'],'combined_net_energy_expenditure':financial['bill_thb'],
                      'plant_sales_revenue':None,'plant_sales_gross':None,'plant_sales_tax':None,'plant_operating_costs':None,'separate_meter_plant_revenue':None}
        flows = result.get('cashflows_thb')
        if flows is None and item['config']['schema_version'] == 1:
            flows = cashflows(financial['capex_thb'],financial['saving_thb'],financial['om_thb'],financial['replacement_thb'],inputs.finance)
        source_hash = result['source_sha256']
        source_status = 'saved source matches workbook; production and tariff assumptions remain source-labelled/unverified'
        sources = [{'id':a['id'],'production':a.get('production_source')} for a in result.get('assets',[]) if a.get('enabled')]
        reference_bill = financial.get('reference_bill_thb')
        if reference_bill is None:
            reference_bill = financial['bill_thb']+financial['saving_thb'] if financial.get('bill_thb') is not None and financial.get('saving_thb') is not None else None
        calculated_at = item['last_result']['calculated_at']
    # These are projections of stored/independent outputs, not a new simulation.
    components = {name:total(months,field+'_thb') for name,field in [('energy_charges','energy'),('demand_charges','demand'),('service_charges','service'),('ft_charges','ft'),('vat','vat')]}
    om = financial.get('om_thb')
    # Roof/battery O&M is independently known even if ground costs are missing.
    if ident in BUILTINS:
        equipment_om = om
    else:
        i = decode_inputs(config)
        added_enabled = item['config'].get('asset_enabled',{}).get('added_rooftop',item['config']['base_scenario'] in ('S1','S2'))
        equipment_om = ((i.pv.added_kwp*i.finance.pv_om_thb_kwp if added_enabled else 0.)+
                        (i.battery.capacity_kwh*i.finance.battery_cost_thb_kwh*i.finance.battery_om_fraction if flags['battery'] else 0.))
    combined = ledger['combined_net_energy_expenditure']
    ledger.update(components, rooftop_battery_operating_costs=equipment_om, total_incremental_operating_costs=om,
                  total_operating_expenditure=None if combined is None or equipment_om is None else combined+equipment_om)
    energy_change = final-initial if initial is not None and final is not None else 0.
    horizon = int(config['finance']['horizon_years'])
    valued_years = list(range(horizon+1)) if mode == 'corrected' else list(range(25))
    money = {**ledger, **{k:financial.get(k+'_thb') for k in ('capex','npv','saving','net_benefit','reference_bill')}}
    money['reference_bill'] = reference_bill
    monthly = []
    for m in months:
        monthly.append({'month':m['month'],'money':{k.removesuffix('_thb'):v for k,v in m.items() if k.endswith('_thb')}})
    return {'identity':identity,'status':'current','result':True,'period':{'year':source.hours[0].timestamp.year,'interval':'hourly average','currency_basis':'THB'},
            'source_status':source_status,'source_sha256':source_hash,'production_sources':sources,'calculated_at':calculated_at,
            'economics_mode':mode,'battery_boundary':{'method':'cyclic annual steady state' if mode == 'corrected' else 'minimum initial; unmatched final retained',
                'initial_kwh':initial,'final_kwh':final,'change_kwh':energy_change,'terminal_credit_thb':0.},
            'plant':{'enabled':ground_enabled,'revenue_already_in_building_bill':behind,
                     'separate_meter':ground_enabled and not behind,'status':'not_configured_or_disabled' if not ground_enabled else 'sale price, costs and connection eligibility are user assumptions'},
            'money_thb':money,'monthly_thb':monthly,'cashflows_thb':list(flows) if flows is not None else None,
            'payback':financial['payback'],'irr':financial['irr'],'finance':config['finance'],'valued_years':valued_years,
            'financial_reference':'S0 recalculated with saved input tariff/capacity and original reference rooftop profile; stored lifecycle metrics keep this reference',
            'comparison_basis':{'source':source_hash,'period':source.hours[0].timestamp.year,'tariff':config['tariff'],
                'finance':config['finance'],'economics_mode':mode,'boundary':'cyclic' if mode == 'corrected' else 'unsettled',
                'reference_bill_thb':reference_bill,'battery_change_kwh':energy_change}}


def comparison(reference, selected):
    reasons = []
    if reference['status'] != 'current' or selected['status'] != 'current':
        return {'compatible':False,'reasons':['Both selections need current calculated results'],'operating_saving_thb':None}
    a,b = reference['comparison_basis'], selected['comparison_basis']
    for key in ('source','period','tariff','finance','economics_mode','boundary'):
        if a[key] != b[key]: reasons.append(f'Different {key.replace("_"," ")} assumptions')
    if abs(a['battery_change_kwh']-b['battery_change_kwh']) > 1e-6:
        reasons.append('Different unsettled annual battery energy changes; no fair terminal-energy comparison')
    if a['reference_bill_thb'] is None or b['reference_bill_thb'] is None or abs(a['reference_bill_thb']-b['reference_bill_thb']) > .01:
        reasons.append('Different or unavailable native financial reference bills')
    if any(v is None for v in (reference['money_thb']['total_operating_expenditure'],selected['money_thb']['total_operating_expenditure'])):
        reasons.append('Operating comparison unavailable: missing financial inputs')
    delta = None if reasons else reference['money_thb']['total_operating_expenditure']-selected['money_thb']['total_operating_expenditure']
    return {'compatible':not reasons,'reasons':reasons,'operating_saving_thb':delta,
            'basis':'Selected-reference comparison uses total operating expenditure incl. incremental equipment O&M; excludes capex. Individual lifecycle metrics retain their labelled native S0 reference.'}


def make_economics_router(ready,store,fx):
    router=APIRouter(prefix='/api',tags=['Economics and display currency'])

    @router.get('/fx/display')
    def display(currency:Literal['THB','EGP','USD']='THB',snapshot_id:str|None=None):
        try: return fx.display(currency,snapshot_id)
        except (ValueError,KeyError) as exc: raise HTTPException(422,{'message':str(exc)}) from exc

    @router.get('/economics/options')
    def options():
        source,_=ready()
        return {'scenarios':[{'id':s,'name':s+' · protected workbook baseline','stale':False,'read_only':True} for s in sorted(BUILTINS)]+store.list(source)}

    @router.get('/economics')
    def economics(scenario:str='S1',baseline:str='S0'):
        source,model=ready()
        try:
            a,b=project(baseline,source,model,store),project(scenario,source,model,store)
        except ScenarioNotFound as exc: raise HTTPException(404,{'message':'Scenario not found'}) from exc
        return {'baseline':a,'scenario':b,'comparison':comparison(a,b),'authoritative_currency':'THB',
                'display_note':'Money remains THB in this read-only result. Shared display formatter uses one explicit FX snapshot; no financial input/result is mutated.'}

    return router
