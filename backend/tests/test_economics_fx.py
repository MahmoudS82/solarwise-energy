"""SYNTHETIC FX fixtures; real network validation is a separate opt-in tool."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import httpx
from fastapi.testclient import TestClient

from app.fx import FXService, convert, cross_rate
from app.economics import project, comparison
from app.calculations import run_model
from app.main import create_app
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioStore, encode
from app.workbook import import_workbook


def fixture():
    return [{'date':'2026-10-26','base':'USD','quote':'THB','rate':40,'providers':[{'key':'SYNTHETIC_TEST_ONLY','date':'2026-10-26'}]},
            {'date':'2026-10-26','base':'USD','quote':'EGP','rate':50,'providers':[{'key':'SYNTHETIC_TEST_ONLY','date':'2026-10-26'}]}]


class EconomicsFXTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=import_workbook(DEFAULT_WORKBOOK)
        cls.model=run_model(cls.source)

    def setUp(self):
        self.temp=TemporaryDirectory();self.path=Path(self.temp.name)/'qa.sqlite3'
        self.store=ScenarioStore(self.path);self.current=datetime(2026,10,26,15,tzinfo=timezone.utc)
        self.calls=0;self.failure=False
        def response(request):
            self.calls+=1
            self.assertEqual(request.url.host,'api.frankfurter.dev')
            self.assertEqual(request.url.params['base'],'USD')
            self.assertEqual(request.url.params['quotes'],'THB,EGP')
            return httpx.Response(503) if self.failure else httpx.Response(200,json=fixture())
        self.client=httpx.Client(transport=httpx.MockTransport(response))
        self.fx=FXService(self.store,self.client,lambda:self.current)

    def tearDown(self):
        self.client.close();self.temp.cleanup()

    def test_direction_cross_rates_rounding_and_missing(self):
        rates={'THB':40,'EGP':50,'USD':1}
        self.assertEqual(float(cross_rate(rates,'THB','EGP')),1.25)
        self.assertEqual(convert(100,rates,target='USD'),2.5)
        self.assertEqual(convert(125,rates,source='EGP',target='THB'),100)
        self.assertEqual(convert(1.005,rates,rounded=True),1.01)
        self.assertEqual(convert(-2.675,rates,rounded=True),-2.68)
        self.assertIsNone(convert(None,rates,target='EGP'))
        for bad in ({'USD':1,'THB':0,'EGP':50},{'USD':1,'THB':40},{'USD':1,'THB':40,'EGP':float('nan')}):
            with self.assertRaises((ValueError,KeyError)):convert(10,bad,target='EGP')

    def test_persistent_cache_single_snapshot_and_no_mutation(self):
        a=self.fx.display('EGP');self.assertEqual(a['thb_rate'],1.25)
        ident=a['snapshot']['id']
        reopened=FXService(ScenarioStore(self.path),self.client,lambda:self.current)
        b=reopened.display('USD',ident)
        self.assertEqual(b['snapshot']['id'],ident);self.assertEqual(b['thb_rate'],.025)
        self.assertEqual(reopened.display('THB')['thb_rate'],1)
        self.assertEqual(reopened.display('EGP',ident)['thb_rate'],1.25)
        self.assertEqual(self.calls,1)
        self.assertEqual(reopened.load(ident)['rates'],{'THB':40,'EGP':50,'USD':1})
        before=encode(self.model.scenarios['S2'].metrics)
        convert(self.model.scenarios['S2'].metrics['bill_thb'],b['snapshot']['rates'],target='USD')
        self.assertEqual(encode(self.model.scenarios['S2'].metrics),before)

    def test_failed_provider_cached_stale_and_cooldown_survives_restart(self):
        original=self.fx.display('EGP');self.current+=timedelta(days=2);self.failure=True
        stale=self.fx.display('EGP')
        self.assertEqual(stale['status'],'stale');self.assertEqual(stale['snapshot']['id'],original['snapshot']['id'])
        self.assertEqual(stale['currency'],'EGP');self.assertEqual(self.calls,2)
        reopened=FXService(ScenarioStore(self.path),self.client,lambda:self.current)
        self.assertEqual(reopened.display('USD')['status'],'stale');self.assertEqual(self.calls,2)

    def test_no_cache_failure_retains_thb_and_rejects_bad_snapshot(self):
        self.failure=True
        response=self.fx.display('EGP')
        self.assertEqual(response['currency'],'THB');self.assertEqual(response['status'],'unavailable')
        self.assertEqual(response['thb_rate'],1);self.assertIsNone(response['snapshot']['id'])
        with self.assertRaises(ValueError):self.fx.display('USD','fx-missing')

    def test_invalid_provider_values_dates_units_and_missing_rates(self):
        mutations=['missing','duplicate','wrong_base','zero','nan','future','mixed_dates','old','malformed','timeout','rate_limit']
        for index,mode in enumerate(mutations):
            payload=fixture()
            if mode=='missing':payload.pop()
            elif mode=='duplicate':payload[1]['quote']='THB'
            elif mode=='wrong_base':payload[0]['base']='THB'
            elif mode=='zero':payload[0]['rate']=0
            elif mode=='nan':payload[0]['rate']='NaN'
            elif mode=='future':payload[0]['date']='2026-10-27'
            elif mode=='mixed_dates':payload[0]['date']='2026-10-25'
            elif mode=='old':payload[0]['date']='2026-10-01'
            def respond(request):
                if mode=='timeout':raise httpx.ReadTimeout('TEST timeout')
                return httpx.Response(429,headers={'Retry-After':'3600'}) if mode=='rate_limit' else httpx.Response(200,content=b'not json') if mode=='malformed' else httpx.Response(200,json=payload)
            with httpx.Client(transport=httpx.MockTransport(respond)) as client:
                service=FXService(ScenarioStore(Path(self.temp.name)/f'invalid-{index}.sqlite3'),client,lambda:self.current)
                with self.subTest(mode=mode):
                    self.assertEqual(service.display('USD')['status'],'unavailable')
                    if mode=='rate_limit':
                        with service.store.connection() as db:
                            self.assertEqual(datetime.fromisoformat(db.execute('SELECT next_attempt FROM fx_state').fetchone()[0]),self.current+timedelta(hours=1))

    def test_corrupt_cache_never_used_as_valid_conversion(self):
        self.fx.display('USD')
        with self.store.connection() as db:db.execute('UPDATE fx_snapshots SET raw=?',(b'corrupt',))
        self.assertEqual(self.fx.display('USD')['currency'],'THB')

    def test_protected_projection_complete_breakdown_statuses_and_compatibility(self):
        a=project('S0',self.source,self.model,self.store);b=project('S1',self.source,self.model,self.store)
        for record in (a,b):
            m=record['money_thb']
            self.assertAlmostEqual(m['building_import_charges']-m['building_export_credit'],m['building_bill'],places=6)
            self.assertEqual(m['combined_net_energy_expenditure'],m['building_bill'])
            self.assertEqual(m['total_operating_expenditure'],m['building_bill']+m['rooftop_battery_operating_costs'])
            self.assertEqual(len(record['cashflows_thb']),26)
            self.assertNotIn(25,record['valued_years'])
        self.assertTrue(comparison(a,b)['compatible'])
        s2=project('S2',self.source,self.model,self.store)
        self.assertFalse(comparison(a,s2)['compatible'])
        self.assertTrue(any('battery' in reason for reason in comparison(a,s2)['reasons']))
        self.assertIsNone(a['irr']['value'])
        self.assertIsNone(project('S3',self.source,self.model,self.store)['irr']['value'])

    def test_custom_missing_money_meter_accounting_and_stale_state(self):
        from test_ground import example_ground
        from app.pv_assets import HypotheticalProduction,ProductionDesign
        item=self.store.create('QA custom','S2',self.source)
        empty=project(item['id'],self.source,self.model,self.store)
        self.assertEqual(empty['status'],'empty')
        config=item['config'];config['ground']=example_ground();config['ground']['sale_price_thb_kwh']=None
        prod=self.store.hypothetical(HypotheticalProduction(design=ProductionDesign(**{k:config['ground'][k] for k in ProductionDesign.model_fields})),self.source)
        config['ground']['production_id']=prod['id']
        self.store.save(item['id'],'QA custom',1,config,self.source);self.store.calculate(item['id'],2,self.source)
        separate=project(item['id'],self.source,self.model,self.store)
        self.assertIsNotNone(separate['money_thb']['building_bill'])
        self.assertIsNone(separate['money_thb']['separate_meter_plant_revenue'])
        self.assertIsNone(separate['money_thb']['combined_net_energy_expenditure'])
        self.assertIsNone(separate['cashflows_thb'])
        config['ground']['sale_price_thb_kwh']=2;config['ground']['connection_mode']='behind_building_meter';config['building_export_limit_kw']=10
        self.store.save(item['id'],'QA custom',2,config,self.source);self.store.calculate(item['id'],3,self.source)
        behind=project(item['id'],self.source,self.model,self.store)
        m=behind['money_thb']
        self.assertTrue(behind['plant']['revenue_already_in_building_bill'])
        self.assertIsNone(m['separate_meter_plant_revenue'])
        self.assertAlmostEqual(m['combined_net_energy_expenditure'],m['building_bill']+m['plant_operating_costs'],places=6)
        config['inputs']['tariff']['demand_thb_kw']+=1
        self.store.save(item['id'],'QA changed',3,config,self.source)
        self.assertEqual(project(item['id'],self.source,self.model,self.store)['status'],'stale')

    def test_api_shared_display_does_not_mutate_scenario_or_pvgis_records(self):
        app=create_app(source_loader=lambda _:self.source,db_path=self.path)
        app.state.fx_service.client=self.client;app.state.fx_service.clock=lambda:self.current
        item=self.store.create('Persisted economics QA','S1',self.source)
        self.store.calculate(item['id'],1,self.source)
        before=encode(self.store.get(item['id'],self.source))
        with TestClient(app) as client:
            value=client.get('/api/economics?scenario=S1&baseline=S0').json()
            physical_before=client.get('/api/overview?scenario=S2&date=2019-04-29').json()
            hourly_before=encode(self.store.result(item['id'],self.source))
            for currency in ('EGP','USD','THB'):
                display=client.get('/api/fx/display',params={'currency':currency})
                self.assertEqual(display.status_code,200)
                self.assertEqual(client.get('/api/economics?scenario=S1&baseline=S0').json(),value)
            self.assertEqual(client.get('/api/overview?scenario=S2&date=2019-04-29').json(),physical_before)
            self.assertEqual(encode(self.store.result(item['id'],self.source)),hourly_before)
            self.assertEqual(client.get('/api/economics?scenario=missing').status_code,404)
            self.assertEqual(client.get('/api/fx/display?currency=EUR').status_code,422)
            self.assertTrue(client.get('/api/economics/options').json()['scenarios'])
            self.assertEqual(client.post('/api/economics').status_code,405)
        self.assertEqual(encode(self.store.get(item['id'],self.source)),before)

    def test_corrected_vs_compatible_and_tariff_horizon_mismatch_flagged(self):
        item=self.store.create('Corrected','S0',self.source);self.store.calculate(item['id'],1,self.source)
        current=project(item['id'],self.source,self.model,self.store)
        protected=project('S0',self.source,self.model,self.store)
        self.assertFalse(comparison(protected,current)['compatible'])
        self.assertTrue(any('mode' in r for r in comparison(protected,current)['reasons']))
        other=deepcopy(current);other['comparison_basis']['finance']['horizon_years']=25
        self.assertFalse(comparison(current,other)['compatible'])


if __name__=='__main__':unittest.main()
