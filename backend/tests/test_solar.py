"""Milestone 5 contracts: SYNTHETIC provider fixtures + independent accounting."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import httpx
from fastapi.testclient import TestClient

from app.calculations import cashflows, npv, run_model
from app.custom_economics import corrected_financial, periodic_dispatch
from app.main import create_app
from app.pv_assets import GroundAsset, RooftopSource, ground_power
from app.pvgis import (PVGISError, SolarComparison, SolarDesign, SolarRequest, SolarService,
                       SolarSite, align_response, aspect, provider_params, target_period)
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioConflict, ScenarioStore
from app.scenarios import encode
from app.workbook import import_workbook
from pvgis_fixture import fixture


class SolarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = import_workbook(DEFAULT_WORKBOOK)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name)/"test.sqlite3"
        self.store = ScenarioStore(self.path)
        self.calls = []
        def respond(request):
            params = dict(request.url.params)
            self.calls.append(params)
            return httpx.Response(200, json=fixture(params))
        self.client = httpx.Client(transport=httpx.MockTransport(respond))
        self.service = SolarService(self.store, self.client)
        self.request = SolarRequest(site=SolarSite(latitude=13.74, longitude=100.53), design=SolarDesign())

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def test_orientation_units_and_boundary_request(self):
        self.assertEqual([aspect(a) for a in (0,90,180,270)], [-180,-90,0,90])
        params = provider_params(self.request, 7)
        self.assertEqual((params["startyear"],params["endyear"]), (2018,2019))
        self.assertEqual(params["optimalangles"], 0)
        self.assertEqual(params["raddatabase"], "PVGIS-ERA5")
        run = self.service.fetch(self.request, self.source)
        self.assertEqual(run["metadata"]["alignment"]["provider_records"],17520)
        self.assertEqual(run["metadata"]["alignment"]["contributing_records"],8760)
        self.assertAlmostEqual(run["annual"]["modeled_kwh"], 8760*.375*100)
        saved = self.service.save(run["id"], self.source)
        production = self.store.production(saved["id"])
        self.assertEqual(production["values"][0], .25)  # local 00 -> preceding UTC 17
        self.assertIn("Int=1", production["flags"][0])
        link = RooftopSource(**run["metadata"]["design"], inverter_kw=20, production_id=saved["id"])
        values, clipping = ground_power(link, production, self.source)
        self.assertEqual(max(values),20)
        self.assertAlmostEqual(fsum(values)+fsum(clipping),run["annual"]["modeled_kwh"])
        self.assertEqual(run["metadata"]["request_parameters"]["loss"],14)
        self.assertEqual(run["metadata"]["alignment"]["energy_residual_kwh"],0)

    def test_fractional_overlap_energy_coverage_and_rejections(self):
        payload = fixture(provider_params(self.request,7))
        targets = [datetime(2019,1,1,tzinfo=timezone(timedelta(hours=5.5)))]
        values, flags, alignment = align_response(payload,self.request,targets)
        # Local 00:00 covers UTC 18:30..19:30: half of .5 plus half of .75.
        self.assertEqual(values,[.625])
        self.assertIn("Int=0+1",flags[0])
        self.assertEqual(alignment["contributing_records"],2)
        for mutation in ("duplicate","gap","units","instantaneous","dataset","nan","minute","boundary"):
            bad = deepcopy(payload)
            rows = bad["outputs"]["hourly"]
            if mutation == "duplicate": rows.insert(10, rows[10])
            elif mutation == "gap": del rows[10]
            elif mutation == "units": bad["meta"]["outputs"]["hourly"]["variables"]["P"]["units"] = "kW"
            elif mutation == "instantaneous": bad["meta"]["outputs"]["hourly"]["timestamp"] = "instantaneous"
            elif mutation == "dataset": bad["inputs"]["meteo_data"]["radiation_db"] = "PVGIS-SARAH3"
            elif mutation == "nan": rows[0]["P"] = float('nan')
            elif mutation == "minute": rows[0]["time"] = "20180101:0010"
            else: bad["outputs"]["hourly"] = rows[:100]
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                align_response(bad,self.request,targets)

    def test_cache_survives_restart_and_immutable_hashes(self):
        first = self.service.fetch(self.request,self.source)
        second = SolarService(ScenarioStore(self.path),self.client).fetch(self.request,self.source)
        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        self.assertEqual(first["id"],second["id"])
        self.assertEqual(len(self.calls),1)
        changed = self.request.model_copy(update={"design":self.request.design.model_copy(update={"loss_percent":15})})
        self.assertNotEqual(first["id"],self.service.fetch(changed,self.source)["id"])
        self.assertEqual(len(self.calls),2)
        # Inverter is a local cap: changing it reuses raw weather response, creates a distinct analysis.
        changed = self.request.model_copy(update={"design":self.request.design.model_copy(update={"inverter_kw":10})})
        self.assertNotEqual(first["id"],self.service.fetch(changed,self.source)["id"])
        self.assertEqual(len(self.calls),2)
        with self.store.connection() as db:
            db.execute("UPDATE solar_raw SET body=?",(b'corrupt',))
        with self.assertRaises(PVGISError): self.service.fetch(self.request,self.source)

    def test_api_failures_are_explicit_and_not_cached(self):
        for status, expected in ((429,429),(529,429),(400,422),(404,422),(503,502)):
            client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(status,headers={"Retry-After":"20"})))
            with self.subTest(status=status), self.assertRaises(PVGISError) as error:
                SolarService(self.store,client).fetch(self.request,self.source)
            self.assertEqual(error.exception.status,expected)
            if expected == 429: self.assertEqual(error.exception.retry_after,"20")
            client.close()
        for exception, expected in ((httpx.ReadTimeout("test timeout"),504),(httpx.ConnectError("test offline"),503)):
            def fail(req): raise exception
            with httpx.Client(transport=httpx.MockTransport(fail)) as client:
                with self.assertRaises(PVGISError) as error: SolarService(self.store,client).fetch(self.request,self.source)
                self.assertEqual(error.exception.status,expected)
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM solar_raw").fetchone()[0],0)

    def test_comparison_identical_except_location_and_inspection_only_year(self):
        result = self.service.compare(SolarComparison(site_a=self.request.site, site_b=SolarSite(latitude=30.04,longitude=31.24,utc_offset_hours=2),design=self.request.design),self.source)
        p,q = [r["metadata"]["request_parameters"] for r in (result["a"],result["b"])]
        self.assertEqual({k:v for k,v in p.items() if k not in ('lat','lon')},{k:v for k,v in q.items() if k not in ('lat','lon')})
        self.assertEqual(result["a"]["metadata"]["period_start"], result["b"]["metadata"]["period_start"])
        other = self.request.model_copy(update={"design":self.request.design.model_copy(update={"year":2020})})
        run = self.service.fetch(other,self.source)
        self.assertEqual(len(self.service.load(run["id"])["values"]),8784)
        self.assertFalse(run["attachable_to_building_year"])
        with self.assertRaises(ValueError): self.service.save(run["id"],self.source)
        first = self.request.model_copy(update={"design":self.request.design.model_copy(update={"year":2005})})
        with self.assertRaises(ValueError): provider_params(first,7)

    def test_response_echo_and_missing_contract_rejected(self):
        for mode in ('wrong_echo','missing_contract','invalid_json'):
            def bad_response(req):
                payload = fixture(dict(req.url.params))
                if mode == 'wrong_echo': payload['inputs']['pv_module']['peak_power'] = 7
                if mode == 'missing_contract': del payload['meta']
                return httpx.Response(200,content=b'bad json') if mode == 'invalid_json' else httpx.Response(200,json=payload)
            with httpx.Client(transport=httpx.MockTransport(bad_response)) as client:
                with self.subTest(mode=mode), self.assertRaises(PVGISError): SolarService(self.store,client).fetch(self.request,self.source)

    def test_http_attach_isolated_stale_and_design_mismatch(self):
        app = create_app(source_loader=lambda _:self.source,db_path=self.path)
        app.state.solar_service.client = self.client
        with TestClient(app) as client:
            create = lambda name: client.post('/api/scenarios',json={'name':name,'base_scenario':'S1'}).json()
            a,b = create('A'),create('B')
            client.post(f"/api/scenarios/{a['id']}/calculate",json={'expected_revision':1}).raise_for_status()
            load,tariff = deepcopy(a['config']['inputs']),deepcopy(a['config']['inputs']['tariff'])
            run = client.post('/api/solar/fetch',json=self.request.model_dump()).json()
            saved = client.post(f"/api/solar/runs/{run['id']}/save").json()
            payload = {'scenario_id':a['id'],'expected_revision':1,'asset_id':'added_rooftop','production_id':saved['id'],'inverter_kw':80}
            attached = client.post('/api/solar/attach',json=payload).json()
            self.assertTrue(attached['stale'])
            self.assertEqual(attached['revision'],2)
            self.assertEqual(attached['config']['inputs']['tariff'],tariff)
            self.assertEqual(attached['source'],a['source'])
            self.assertIsNone(client.get(f"/api/scenarios/{b['id']}").json()['config']['asset_sources']['added_rooftop'])
            self.assertEqual(client.post('/api/solar/attach',json=payload).status_code,409)
            payload['scenario_id']='S0'
            self.assertEqual(client.post('/api/solar/attach',json=payload).status_code,403)
            self.assertEqual(client.get(f"/api/scenarios/{a['id']}/results").status_code,409)
            response = client.post(f"/api/scenarios/{a['id']}/calculate",json={'expected_revision':2})
            self.assertEqual(response.status_code,200,response.text[:500])
            result = client.get(f"/api/scenarios/{a['id']}/results?date=2019-04-29").json()
            self.assertTrue(result['physical_checks']['passed'])
            self.assertEqual(result['assets'][1]['production_source']['kind'],'pvgis_modeled_historical')
            attached['config']['asset_sources']['added_rooftop']['tilt_deg'] += 1
            updated = client.put(f"/api/scenarios/{a['id']}",json={'name':'A','expected_revision':2,'config':attached['config']}).json()
            self.assertTrue(updated['stale'])
            failed = client.post(f"/api/scenarios/{a['id']}/calculate",json={'expected_revision':3})
            self.assertEqual(failed.status_code,422)
            self.assertIn('differs',failed.text)
            self.assertEqual(client.post('/api/solar/fetch',json={**self.request.model_dump(),'site':{'latitude':91,'longitude':10}}).status_code,422)

    def test_pvgis_ground_modes_missing_money_and_zero_export(self):
        from test_ground import example_ground
        app = create_app(source_loader=lambda _:self.source,db_path=self.path)
        app.state.solar_service.client = self.client
        with TestClient(app) as client:
            item = client.post('/api/scenarios',json={'name':'Ground PVGIS fixture','base_scenario':'S2'}).json()
            config = item['config']
            config['ground'] = example_ground()
            config['ground']['tilt_deg'] = 15
            config['ground']['sale_price_thb_kwh'] = None
            config['ground']['annual_om_thb'] = None
            config['building_export_limit_kw'] = 0
            config['ground']['enabled'] = False
            item = client.put(f"/api/scenarios/{item['id']}",json={'name':item['name'],'expected_revision':1,'config':config}).json()
            baseline = client.post(f"/api/scenarios/{item['id']}/calculate",json={'expected_revision':2}).json()['last_result']['summary']
            run = self.service.fetch(self.request,self.source)
            saved = self.service.save(run['id'],self.source)
            attached = client.post('/api/solar/attach',json={'scenario_id':item['id'],'expected_revision':2,'asset_id':'ground_plant','production_id':saved['id'],'inverter_kw':60}).json()
            self.assertFalse(attached['config']['ground']['enabled'])
            for connection in ('separate_export_meter','behind_building_meter'):
                config = attached['config']; config['ground']['enabled'] = True
                config['ground']['connection_mode'] = connection
                config['ground']['export_limit_kw'] = 0
                attached = client.put(f"/api/scenarios/{item['id']}",json={'name':item['name'],'expected_revision':attached['revision'],'config':config}).json()
                calculated = client.post(f"/api/scenarios/{item['id']}/calculate",json={'expected_revision':attached['revision']})
                self.assertEqual(calculated.status_code,200,calculated.text[:300])
                result=calculated.json()['last_result']['summary']
                self.assertTrue(result['physical_checks']['passed'])
                self.assertEqual(result['annual']['export_kwh'],0)
                self.assertIsNone(result['annual']['npv_thb'])
                self.assertIsNone(result['accounting']['combined_net_energy_expenditure_thb'])
                if connection == 'separate_export_meter':
                    self.assertEqual(result['annual']['import_kwh'],baseline['annual']['import_kwh'])
                    self.assertEqual([m['demand_thb'] for m in result['monthly']],[m['demand_thb'] for m in baseline['monthly']])
                    self.assertGreater(result['assets'][2]['curtailed_kwh'],0)
                else:
                    self.assertLess(result['annual']['import_kwh'],baseline['annual']['import_kwh'])
                    self.assertTrue(result['accounting']['plant_revenue_already_in_building_bill'])

    def test_http_rate_limit_contract(self):
        app = create_app(source_loader=lambda _:self.source,db_path=self.path)
        with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(429,headers={'Retry-After':'60'}))) as provider:
            app.state.solar_service.client=provider
            with TestClient(app) as client:
                response=client.post('/api/solar/fetch',json=self.request.model_dump())
                self.assertEqual(response.status_code,429)
                self.assertEqual(response.headers['Retry-After'],'60')
                self.assertEqual(response.json()['detail']['code'],'pvgis_unavailable')

    def test_corrected_finance_includes_selected_final_year(self):
        fm = dict(capex_thb=1000,saving_thb=200,om_thb=10,replacement_thb=100)
        for horizon in (1,10,25):
            finance = replace(self.source.inputs.finance,horizon_years=horizon)
            values, flows = corrected_financial(fm,finance)
            expected = cashflows(1000,200,10,100,finance)[:horizon+1]
            self.assertEqual(len(flows),horizon+1)
            self.assertEqual(flows,expected)
            self.assertEqual(values['npv_thb'],npv(finance.discount_rate,expected))
            if horizon == 25:
                self.assertAlmostEqual(values['npv_thb']-npv(finance.discount_rate,flows[:25]),flows[25]/(1+finance.discount_rate)**25)
        values,_ = corrected_financial({**fm,'capex_thb':0},self.source.inputs.finance)
        self.assertEqual(values['payback']['status'],'not_applicable_zero_capex')

    def test_cyclic_boundaries_for_both_dispatch_strategies_and_legacy(self):
        baseline = run_model(self.source)
        profile = tuple(a+b for a,b in zip(baseline.pv_existing_kw,baseline.pv_new_kw,strict=True))
        for grid_charge in (False,True):
            battery = replace(self.source.inputs.battery,grid_charge=grid_charge)
            rows,initial = periodic_dispatch(self.source.hours,profile,self.source.inputs.tariff,battery)
            self.assertAlmostEqual(rows[-1].stored_kwh,initial,places=6)
            previous = initial
            for h in rows:
                self.assertAlmostEqual(h.stored_kwh,previous+h.charge_kw*battery.efficiency-h.discharge_kw/battery.efficiency,places=7)
                self.assertFalse(h.charge_kw>1e-8 and h.discharge_kw>1e-8)
                previous=h.stored_kwh
        a = self.store.create('Corrected','S2',self.source)
        corrected = self.store.calculate(a['id'],1,self.source)['last_result']['summary']
        self.assertEqual(corrected['economics_mode'],'corrected')
        self.assertEqual(corrected['physical_checks']['terminal_energy_credit_thb'],0)
        config = a['config']; config['economics_mode']='workbook_compatible'
        self.store.save(a['id'],'Compatible',1,config,self.source)
        legacy = self.store.calculate(a['id'],2,self.source)['last_result']['summary']
        self.assertAlmostEqual(legacy['annual']['bill_thb'],baseline.scenarios['S2'].metrics['bill_thb'],places=6)
        self.assertAlmostEqual(legacy['annual']['npv_thb'],baseline.scenarios['S2'].metrics['npv_thb'],places=6)

    def test_milestone_four_schema_two_keeps_compatibility_after_restart(self):
        item=self.store.create('Legacy schema-2 test fixture','S2',self.source)
        legacy={k:v for k,v in item['config'].items() if k not in ('economics_mode','asset_sources')}
        legacy['schema_version']=2
        with self.store.connection() as db:
            db.execute('UPDATE revisions SET config=? WHERE scenario_id=?',(encode(legacy),item['id']))
        reopened=ScenarioStore(self.path)
        result=reopened.calculate(item['id'],1,self.source)
        self.assertEqual(result['config'],legacy)
        summary=result['last_result']['summary']
        self.assertEqual(summary['economics_mode'],'workbook_compatible')
        self.assertAlmostEqual(summary['annual']['bill_thb'],9409067.949082999,places=6)
        with reopened.connection() as db:
            db.execute("UPDATE results SET engine='custom-v2-metered-1' WHERE scenario_id=?",(item['id'],))
        retained=ScenarioStore(self.path).get(item['id'],self.source)
        self.assertTrue(retained['stale'])
        self.assertEqual(retained['config'],legacy)
        self.assertEqual(retained['last_result']['summary']['annual'],summary['annual'])


if __name__ == '__main__': unittest.main()
