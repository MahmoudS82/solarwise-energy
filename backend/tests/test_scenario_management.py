"""Deletion isolation/races and explicit custom panel/capacity sizing; no hardware."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import httpx

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.ems import CreateComparison, EMSSettings, EMSStore
from app.main import create_app
from app.metered import calculate_metered
from app.pv_assets import GroundAsset, HypotheticalProduction, ProductionDesign
from app.pv_sizing import panel_capacity_kwp
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioConflict, ScenarioNotFound, ScenarioStore, encode, validate_config
from app.workbook import import_workbook
from test_ground import example_ground
from pvgis_fixture import fixture
from app.pvgis import SolarDesign, SolarRequest, SolarSite


def sizing(existing=None, added=None):
    return {'existing_rooftop':existing or {'mode':'capacity','module_count':None,'module_rating_wp':None},
            'added_rooftop':added or {'mode':'workbook_default','module_count':None,'module_rating_wp':None}}


class ScenarioManagementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.source=import_workbook(DEFAULT_WORKBOOK)

    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'scenarios.sqlite3';self.store=ScenarioStore(self.path)
        self.item=self.store.create('PV design fixture','S1',self.source)

    def test_delete_revisions_results_only_preserves_other_scenarios_and_shared_production(self):
        other=self.store.create('Other scenario','S1',self.source)
        production=self.store.hypothetical(HypotheticalProduction(design=ProductionDesign(latitude=13.74,longitude=100.53,utc_offset_hours=7,tilt_deg=25,azimuth_deg=180)),self.source)
        self.store.calculate(self.item['id'],1,self.source)
        self.store.save(self.item['id'],'Changed',1,self.item['config'],self.source)
        self.store.calculate(self.item['id'],2,self.source)
        archive=EMSStore(self.store)
        comparison=archive.create(CreateComparison(name='Independent archive',scenario_id=self.item['id'],expected_revision=2,settings=EMSSettings()),self.source)
        original=encode(self.store.get(other['id'],self.source));prod=encode(self.store.production(production['id']))
        deleted=self.store.delete(self.item['id'],2)
        self.assertEqual(deleted['deleted_revisions'],2);self.assertEqual(deleted['deleted_results'],2)
        self.assertEqual(encode(self.store.get(other['id'],self.source)),original)
        self.assertEqual(encode(self.store.production(production['id'])),prod)
        self.assertTrue(archive.get(comparison['id'],self.source)['stale'])
        self.assertEqual(archive.get(comparison['id'],self.source)['result_hash'],comparison['result_hash'])
        reopened=ScenarioStore(self.path)
        with self.assertRaises(ScenarioNotFound):reopened.get(self.item['id'],self.source)
        with reopened.connection() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM results WHERE scenario_id=?',(self.item['id'],)).fetchone()[0],0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM revisions WHERE scenario_id=?',(self.item['id'],)).fetchone()[0],0)

    def test_protected_missing_and_stale_revision_delete_never_mutate(self):
        for ident in ('S0','S1','S2','S3'):
            with self.assertRaises(PermissionError):self.store.delete(ident,1)
        self.store.save(self.item['id'],'New revision',1,self.item['config'],self.source)
        with self.assertRaises(ScenarioConflict):self.store.delete(self.item['id'],1)
        self.assertEqual(self.store.get(self.item['id'],self.source)['revision'],2)
        with self.assertRaises(ScenarioNotFound):self.store.delete('missing',1)

    def test_calculation_racing_deletion_cannot_recreate_orphan_results(self):
        original=calculate_metered
        def deleting(*args,**kwargs):
            result=original(*args,**kwargs)
            self.store.delete(self.item['id'],1)
            return result
        with patch('app.metered.calculate_metered',side_effect=deleting),self.assertRaises(ScenarioConflict):
            self.store.calculate(self.item['id'],1,self.source)
        with self.store.connection() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM results').fetchone()[0],0)

    def test_result_read_racing_deletion_returns_not_found_not_server_error(self):
        self.store.calculate(self.item['id'],1,self.source)
        original=self.store.get
        def deleted_after_read(ident,source):
            item=original(ident,source)
            self.store.delete(ident,item['revision'])
            return item
        with patch.object(self.store,'get',side_effect=deleted_after_read),self.assertRaises(ScenarioNotFound):
            self.store.result(self.item['id'],self.source)

    def test_source_changed_during_calculation_is_not_published(self):
        copied=Path(self.temp.name)/'source-copy.xlsx'
        copied.write_bytes(self.source.path.read_bytes())
        source=replace(self.source,path=copied)
        original=calculate_metered
        def changing_source(*args,**kwargs):
            result=original(*args,**kwargs)
            copied.write_bytes(b'TEST ONLY: source changed during calculation')
            return result
        with patch('app.metered.calculate_metered',side_effect=changing_source),self.assertRaises(ScenarioConflict):
            self.store.calculate(self.item['id'],1,source)
        with self.store.connection() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM results WHERE scenario_id=?',(self.item['id'],)).fetchone()[0],0)

    def test_result_read_racing_edit_rejects_previous_revision_as_current(self):
        self.store.calculate(self.item['id'],1,self.source)
        original=self.store.get
        def edited_once(ident,source):
            item=original(ident,source)
            with patch.object(self.store,'get',side_effect=original):
                self.store.save(ident,'Concurrent revision',item['revision'],item['config'],source)
            return item
        with patch.object(self.store,'get',side_effect=edited_once),self.assertRaises(ScenarioConflict):
            self.store.result(self.item['id'],self.source)

    def test_panel_sizing_resolved_in_python_persisted_isolated_and_changes_results(self):
        config=deepcopy(self.item['config'])
        config['rooftop_sizing']=sizing(added={'mode':'modules','module_count':100,'module_rating_wp':550})
        # Source-facing capacity is deliberately inconsistent: Python derives, never trusts the UI preview.
        config['inputs']['pv']['added_kwp_override']=999
        saved=self.store.save(self.item['id'],'100 panels',1,config,self.source)
        self.assertEqual(saved['config']['inputs']['pv']['added_kwp_override'],55.)
        self.store.calculate(self.item['id'],2,self.source)
        first=self.store.result(self.item['id'],self.source)
        config=saved['config'];config['rooftop_sizing']['added_rooftop']['module_count']=130
        self.store.save(self.item['id'],'130 panels',2,config,self.source)
        with self.assertRaises(ScenarioConflict):self.store.result(self.item['id'],self.source)
        reopened=ScenarioStore(self.path);self.assertEqual(reopened.get(self.item['id'],self.source)['config']['rooftop_sizing']['added_rooftop']['module_count'],130)
        reopened.calculate(self.item['id'],3,self.source)
        second=reopened.result(self.item['id'],self.source)
        self.assertGreater(second['annual']['pv_kwh'],first['annual']['pv_kwh'])
        self.assertNotEqual(second['annual']['bill_thb'],first['annual']['bill_thb'])
        self.assertTrue(second['physical_checks']['passed'])
        self.assertEqual(self.source.inputs.pv.panel_count,135)
        self.assertEqual(self.source.inputs.pv.added_kwp,74.25)

    def test_existing_array_panel_assumptions_are_independent_and_missing_is_not_inferred(self):
        config=deepcopy(self.item['config']);config['rooftop_sizing']=sizing(existing={'mode':'modules','module_count':None,'module_rating_wp':None})
        draft=validate_config(config)
        with self.assertRaisesRegex(ValueError,'enter panel count'):calculate_metered(self.source,draft)
        config['rooftop_sizing']['existing_rooftop'].update(module_count=40,module_rating_wp=500)
        resolved=validate_config(config)
        self.assertEqual(resolved['inputs']['pv']['existing_kwp'],20)
        self.assertEqual(resolved['inputs']['pv']['module_kw'],.55) # Added panel rating is unchanged.
        self.assertEqual(resolved['inputs']['pv']['added_kwp_override'],None)

    def test_roof_count_constraints_do_not_change_workbook_area_default(self):
        config=deepcopy(self.item['config']);config['rooftop_sizing']=sizing(added={'mode':'modules','module_count':135,'module_rating_wp':550})
        draft=validate_config(config)
        with self.assertRaisesRegex(ValueError,'surface area exceeds'):calculate_metered(self.source,draft)
        config['inputs']['pv']['usable_m2']=351
        self.assertTrue(calculate_metered(self.source,validate_config(config))['physical_checks']['passed'])
        config['rooftop_sizing']=sizing();config['inputs']['pv']['usable_m2']=350
        resolved=validate_config(config)
        self.assertIsNone(resolved['inputs']['pv']['added_kwp_override'])
        self.assertTrue(calculate_metered(self.source,resolved)['physical_checks']['passed'])

    def test_invalid_panel_counts_ratings_modes_and_direct_capacity_drafts(self):
        for count,rating in ((1.5,550),(True,550),(0,550),(100,0),(100,float('nan'))):
            config=deepcopy(self.item['config']);config['rooftop_sizing']=sizing(added={'mode':'modules','module_count':count,'module_rating_wp':rating})
            with self.subTest(count=count,rating=rating),self.assertRaises(ValueError):validate_config(config)
        config=deepcopy(self.item['config']);config['rooftop_sizing']=sizing(existing={'mode':'workbook_default'})
        with self.assertRaises(ValueError):validate_config(config)
        config['rooftop_sizing']=sizing(added={'mode':'capacity'})
        with self.assertRaisesRegex(ValueError,'explicit added-rooftop capacity'):calculate_metered(self.source,validate_config(config))
        self.assertEqual(panel_capacity_kwp(130,550),71.5)

    def test_ground_module_mode_derives_capacity_with_land_and_meter_constraints(self):
        config=deepcopy(self.item['config']);ground=example_ground()
        ground.update(sizing_mode='modules',module_count=100,module_rating_kw=.55,capacity_kwp=999)
        model=GroundAsset.model_validate(ground);self.assertEqual(model.capacity_kwp,55)
        production=self.store.hypothetical(HypotheticalProduction(design=ProductionDesign(**{k:ground[k] for k in ProductionDesign.model_fields})),self.source)
        config['ground']={**ground,'production_id':production['id']}
        resolved=validate_config(config);self.assertEqual(resolved['ground']['capacity_kwp'],55)
        result=calculate_metered(self.source,resolved,self.store.production(production['id']))
        self.assertTrue(result['physical_checks']['passed'])
        self.assertEqual(result['ground']['layout']['module_count'] if 'module_count' in result['ground'].get('layout',{}) else model.module_count,100)
        bad=deepcopy(resolved);bad['ground']['land_area_m2']=1
        with self.assertRaises(ValueError):calculate_metered(self.source,bad,self.store.production(production['id']))

    def test_api_deletion_persistence_and_complete_settings_removal(self):
        app=create_app(source_loader=lambda _:self.source,db_path=self.path)
        with TestClient(app) as client:
            self.assertEqual(client.get('/api/settings').status_code,404)
            self.assertFalse(any(path.startswith('/api/settings') for path in client.get('/openapi.json').json()['paths']))
            ident=self.item['id']
            self.assertEqual(client.request('DELETE','/api/scenarios/S0',json={'expected_revision':1}).status_code,403)
            self.assertEqual(client.request('DELETE',f'/api/scenarios/{ident}',json={'expected_revision':True}).status_code,422)
            self.assertEqual(client.request('DELETE',f'/api/scenarios/{ident}',json={'expected_revision':2}).status_code,409)
            # Removing saved custom inputs does not require a healthy calculation source.
            app.state.model=None
            self.assertEqual(client.request('DELETE',f'/api/scenarios/{ident}',json={'expected_revision':1}).status_code,200)
            self.assertEqual(client.request('DELETE',f'/api/scenarios/{ident}',json={'expected_revision':1}).status_code,404)
        with self.assertRaises(ScenarioNotFound):ScenarioStore(self.path).get(self.item['id'],self.source)

    def test_pvgis_attachment_must_match_panel_design_and_resizing_does_not_rescale_source(self):
        app=create_app(source_loader=lambda _:self.source,db_path=self.path)
        with httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,json=fixture(dict(request.url.params))))) as provider,TestClient(app) as client:
            app.state.solar_service.client=provider # Explicit synthetic provider fixture, no real network.
            config=deepcopy(self.item['config']);config['rooftop_sizing']=sizing(added={'mode':'modules','module_count':100,'module_rating_wp':550})
            saved=client.put(f"/api/scenarios/{self.item['id']}",json={'name':'Panel source binding','expected_revision':1,'config':config}).json()
            def production(capacity):
                request=SolarRequest(site=SolarSite(latitude=13.74,longitude=100.53),design=SolarDesign(capacity_kwp=capacity))
                run=app.state.solar_service.fetch(request,self.source)
                return app.state.solar_service.save(run['id'],self.source)['id']
            wrong=production(100);matching=production(55)
            attach={'scenario_id':self.item['id'],'expected_revision':2,'asset_id':'added_rooftop','production_id':wrong,'inverter_kw':100}
            self.assertEqual(client.post('/api/solar/attach',json=attach).status_code,422)
            self.assertEqual(self.store.get(self.item['id'],self.source)['revision'],2)
            attach['production_id']=matching
            response=client.post('/api/solar/attach',json=attach);self.assertEqual(response.status_code,200,response.text[:200])
            self.assertEqual(response.json()['config']['rooftop_sizing']['added_rooftop']['module_count'],100)
            self.assertEqual(client.post(f"/api/scenarios/{self.item['id']}/calculate",json={'expected_revision':3}).status_code,200)
            config=response.json()['config'];config['rooftop_sizing']['added_rooftop']['module_count']=120
            self.assertEqual(client.put(f"/api/scenarios/{self.item['id']}",json={'name':'Larger draft','expected_revision':3,'config':config}).status_code,200)
            failed=client.post(f"/api/scenarios/{self.item['id']}/calculate",json={'expected_revision':4})
            self.assertEqual(failed.status_code,422);self.assertIn('capacity differs',failed.text)
            self.assertEqual(self.store.get(self.item['id'],self.source)['config']['asset_sources']['added_rooftop']['capacity_kwp'],55)


if __name__=='__main__':unittest.main()
