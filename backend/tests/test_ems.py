"""7B: fixed common boundary, causal-row rules, identical inputs and saved identities."""
from copy import deepcopy
from dataclasses import replace
from datetime import date
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from app.calculations import dispatch,reconstruct_pv
from app.ems import (CreateComparison,EMSSettings,EMSStore,rule_dispatch,simulate_comparison)
from app.main import create_app
from app.pv_assets import HypotheticalProduction,ProductionDesign
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioConflict,ScenarioStore,encode
from app.workbook import import_workbook
from test_ground import example_ground


class EMSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.source=import_workbook(DEFAULT_WORKBOOK)

    def setUp(self):
        self.temp=TemporaryDirectory();self.path=Path(self.temp.name)/'qa.sqlite3';self.store=ScenarioStore(self.path)
        self.item=self.store.create('EMS test source','S2',self.source);self.config=deepcopy(self.item['config'])
        self.settings=EMSSettings(initial_energy_kwh=200,peak_target_kw=500)

    def tearDown(self):self.temp.cleanup()

    def run_comparison(self,settings=None,config=None,production=None):
        return simulate_comparison(self.source,config or self.config,settings or self.settings,production)

    def test_simple_rules_match_existing_dispatch_at_same_initial_and_prefix_invariance(self):
        old,new=reconstruct_pv(self.source,self.source.inputs);pv=tuple(a+b for a,b in zip(old,new,strict=True))
        minimum=self.source.inputs.battery.minimum_kwh
        settings=self.settings.model_copy(update={'initial_energy_kwh':minimum})
        native,_=rule_dispatch(self.source.hours,pv,self.source.inputs.tariff,self.source.inputs.battery,settings,'simple_tou')
        self.assertEqual(native,dispatch(self.source.hours,pv,self.source.inputs.tariff,self.source.inputs.battery))
        for strategy in ('simple_tou','peak_targeted'):
            full,_=rule_dispatch(self.source.hours,pv,self.source.inputs.tariff,self.source.inputs.battery,self.settings,strategy)
            prefix,_=rule_dispatch(self.source.hours[:48],pv[:48],self.source.inputs.tariff,self.source.inputs.battery,self.settings,strategy)
            self.assertEqual(full[:48],prefix)  # Later actual demand cannot affect earlier actions.

    def test_fair_default_balance_efficiency_limits_monthly_demand(self):
        result=self.run_comparison();self.assertTrue(result['fair_comparison'])
        before,after=result['strategies'].values()
        self.assertEqual(before['available_pv_hash'],after['available_pv_hash'])
        for run in (before,after):
            self.assertTrue(run['physical_checks']['passed'])
            self.assertEqual(run['boundary']['initial_kwh'],200)
            self.assertAlmostEqual(run['boundary']['final_kwh'],200)
            annual=run['annual']
            self.assertAlmostEqual(annual['charge_kwh']-annual['discharge_kwh'],annual['battery_losses_kwh'],places=6)
            self.assertAlmostEqual(annual['ac_throughput_kwh'],annual['charge_kwh']+annual['discharge_kwh'])
            self.assertAlmostEqual(annual['grid_charge_kwh']+annual['pv_charge_kwh'],annual['charge_kwh'])
            for m in run['monthly']:
                rows=[h for h in run['hours'] if int(h['timestamp'][5:7])==m['month']]
                peak=max(h['grid_import_kw'] for h in rows if h['onpeak'])
                self.assertAlmostEqual(m['peak_kw'],peak)
                self.assertAlmostEqual(m['demand_thb'],peak*self.source.inputs.tariff.demand_thb_kw)
                on=fsum(h['grid_import_kw'] for h in rows if h['onpeak']);off=fsum(h['grid_import_kw'] for h in rows if not h['onpeak'])
                t=self.source.inputs.tariff
                expected=(on*t.onpeak_thb_kwh+off*t.offpeak_thb_kwh+peak*t.demand_thb_kw+t.service_thb+(on+off)*t.ft_thb_kwh)*(1+t.vat)
                self.assertAlmostEqual(m['building_import_charges_thb'],expected,places=6)
            self.assertEqual(run['physical_checks']['simultaneous_charge_discharge_intervals'],0)
        self.assertGreater(after['annual']['target_exceedance_hours'],0)

    def test_negative_savings_are_preserved_for_high_target(self):
        result=self.run_comparison(self.settings.model_copy(update={'peak_target_kw':10000.}))
        self.assertTrue(result['fair_comparison'])
        self.assertLess(result['building_bill_saving_thb'],0)
        self.assertAlmostEqual(result['strategies']['peak_targeted']['annual']['building_bill_thb'],9480521.285667624,places=6)

    def test_terminal_failure_does_not_change_initial_or_fabricate_credit(self):
        for patch in ({'charge_rule':'pv_surplus_only'},{'initial_energy_kwh':20.},{'grid_charge_target_soc':.5}):
            with self.subTest(patch=patch):
                settings=self.settings.model_copy(update=patch);result=self.run_comparison(settings)
                self.assertFalse(result['fair_comparison']);self.assertIsNone(result['building_bill_saving_thb'])
                for run in result['strategies'].values():
                    self.assertEqual(run['boundary']['initial_kwh'],settings.initial_energy_kwh)
                    self.assertEqual(run['boundary']['terminal_credit_thb'],0)
                    self.assertTrue(run['physical_checks']['passed'])
                self.assertTrue(result['reasons'])

    def test_no_battery_explicitly_not_applicable(self):
        self.config['asset_enabled']['battery']=False
        result=self.run_comparison();self.assertEqual(result['comparison_status'],'not_applicable')
        self.assertIsNone(result['building_bill_saving_thb'])
        a,b=result['strategies'].values()
        self.assertEqual(a['annual']['building_bill_thb'],b['annual']['building_bill_thb'])
        for run in (a,b):
            self.assertEqual(run['annual']['charge_kwh'],0)
            self.assertIsNone(run['boundary']['initial_kwh'])

    def test_insufficient_capacity_and_unreachable_target_report_limits(self):
        self.config['inputs']['battery']['capacity_kwh']=2
        result=self.run_comparison(self.settings.model_copy(update={'initial_energy_kwh':2.,'peak_target_kw':0.}))
        after=result['strategies']['peak_targeted']
        self.assertTrue(result['fair_comparison'])
        self.assertGreater(after['annual']['maximum_target_excess_kw'],500)
        self.assertGreater(after['annual']['energy_limited_exceedance_hours'],0)
        self.assertGreater(after['annual']['power_limited_exceedance_hours'],0)
        self.assertTrue(after['physical_checks']['passed'])

    def ground(self,mode):
        self.config['ground']=example_ground();self.config['ground']['connection_mode']=mode
        self.config['building_export_limit_kw']=0
        g=self.config['ground'];design=ProductionDesign(**{k:g[k] for k in ProductionDesign.model_fields})
        p=self.store.hypothetical(HypotheticalProduction(name='SYNTHETIC EMS test ground profile',design=design),self.source)
        g['production_id']=p['id'];return self.store.production(p['id'])

    def test_separate_plant_export_and_revenue_do_not_change(self):
        production=self.ground('separate_export_meter');result=self.run_comparison(production=production)
        a,b=result['strategies'].values();self.assertTrue(result['separate_meter_plant_unchanged'])
        self.assertGreater(a['annual']['plant_sales_revenue_thb'],0)
        self.assertEqual(a['annual']['plant_sales_revenue_thb'],b['annual']['plant_sales_revenue_thb'])
        self.assertEqual([h['plant_export_kw'] for h in a['hours']],[h['plant_export_kw'] for h in b['hours']])
        self.assertEqual([m['plant_operating_costs_thb'] for m in a['monthly']],[m['plant_operating_costs_thb'] for m in b['monthly']])

    def test_shared_export_cap_and_no_double_credit(self):
        production=self.ground('behind_building_meter');result=self.run_comparison(production=production)
        for run in result['strategies'].values():
            self.assertTrue(all(h['building_export_kw']==0 for h in run['hours']))
            self.assertAlmostEqual(run['annual']['combined_net_energy_expenditure_thb'],run['annual']['building_bill_thb']+13000,places=6)
            self.assertTrue(run['physical_checks']['passed'])

    def test_missing_financial_inputs_keep_physical_and_known_building_costs(self):
        production=self.ground('separate_export_meter');self.config['ground']['sale_price_thb_kwh']=None
        self.config['ground']['annual_om_thb']=None
        result=self.run_comparison(production=production)
        self.assertIsNotNone(result['building_bill_saving_thb'])
        self.assertIsNone(result['combined_expenditure_saving_thb'])
        self.assertIsNone(result['strategies']['peak_targeted']['annual']['plant_sales_revenue_thb'])

    def test_archive_restart_isolation_stale_and_integrity(self):
        archive=EMSStore(self.store);before=encode(self.store.get(self.item['id'],self.source))
        request=CreateComparison(name='Persisted EMS QA',scenario_id=self.item['id'],expected_revision=1,settings=self.settings)
        first=archive.create(request,self.source);self.assertEqual(len(first['results']['strategies']['simple_tou']['hours']),24)
        self.assertEqual(encode(self.store.get(self.item['id'],self.source)),before)
        reopened=EMSStore(ScenarioStore(self.path));same=reopened.get(first['id'],self.source)
        self.assertEqual(same['settings'],first['settings']);self.assertEqual(same['result_hash'],first['result_hash'])
        second=reopened.create(request.model_copy(update={'name':'Other settings','settings':self.settings.model_copy(update={'peak_target_kw':10000.})}),self.source)
        self.assertNotEqual(second['id'],first['id']);self.assertNotEqual(second['input_hash'],first['input_hash'])
        self.assertEqual(reopened.get(first['id'],self.source)['settings']['peak_target_kw'],500)
        config=self.config;config['inputs']['tariff']['demand_thb_kw']+=1
        self.store.save(self.item['id'],'Edited source',1,config,self.source)
        self.assertTrue(reopened.get(first['id'],self.source)['stale'])
        with self.assertRaises(ScenarioConflict):reopened.create(request,self.source)
        with self.store.connection() as db:db.execute('UPDATE ems_comparisons SET payload=? WHERE id=?',('{}',first['id']))
        with self.assertRaises(ValueError):reopened.get(first['id'],self.source)

    def test_rejects_wrong_mode_invalid_energy_or_expanded_grid_permission(self):
        invalid=deepcopy(self.config);invalid['economics_mode']='workbook_compatible'
        with self.assertRaises(ValueError):self.run_comparison(config=invalid)
        for initial in (None,0.,201.):
            with self.subTest(initial=initial),self.assertRaises(ValueError):self.run_comparison(self.settings.model_copy(update={'initial_energy_kwh':initial}))
        self.config['inputs']['battery']['grid_charge']=False
        with self.assertRaises(ValueError):self.run_comparison()

    def test_http_persistence_boundaries_no_physical_commands(self):
        def app():return create_app(source_loader=lambda _:self.source,db_path=self.path)
        with TestClient(app()) as client:
            body={'name':'HTTP EMS QA','scenario_id':self.item['id'],'expected_revision':1,'settings':self.settings.model_dump()}
            response=client.post('/api/ems',json=body);self.assertEqual(response.status_code,200,response.text[:300]);record=response.json()
            body['scenario_id']='S2';self.assertEqual(client.post('/api/ems',json=body).status_code,403)
            self.assertEqual(client.get(f"/api/ems/{record['id']}?day=2020-01-01").status_code,404)
            self.assertEqual(client.get('/api/ems/missing').status_code,404)
            self.assertEqual(client.get('/api/fx/display?currency=THB').json()['thb_rate'],1)
            self.assertEqual(client.post('/api/device/command').status_code,404)
        with TestClient(app()) as client:
            value=client.get(f"/api/ems/{record['id']}?day=2019-02-11").json()
            self.assertEqual(value['profile_date'],'2019-02-11');self.assertEqual(value['input_hash'],record['input_hash'])
            self.assertTrue(client.get('/api/ems/options').json()['comparisons'])


if __name__=='__main__':unittest.main()
