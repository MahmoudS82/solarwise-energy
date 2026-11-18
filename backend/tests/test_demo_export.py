"""Verify public projections against the Python engines and preserve private stores."""

from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.calculations import run_model
from app.export_demo import export_demo, ReadOnlyStore, selected_s4
from app.presets import PresetProductionConfirmation, production_input
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioStore, ScenarioConflict
from app.workbook import import_workbook

STAMP = "2026-11-09T12:00:00+00:00"  # Explicit deterministic test metadata, not live provider time.


class DemoExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.output = cls.root / "demo-data/demo"
        cls.source = import_workbook(DEFAULT_WORKBOOK)
        cls.model = run_model(cls.source)
        cls.manifest = export_demo(cls.output, exported_at=STAMP)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def read(self, path):
        return json.loads((self.output / path).read_bytes())

    def test_hour_month_annual_and_every_interval_match_python(self):
        for ident, scenario in self.model.scenarios.items():
            all_hours = []
            for month in range(1, 13):
                data = self.read(f"overview/{ident}/2019-{month:02}.json")
                expected = scenario.months[month-1]
                self.assertEqual(data["overview"]["accounting"]["building_bill_thb"], expected.bill_thb)
                for day, payload in data["days"].items():
                    self.assertEqual(len(payload["hours"]),24)
                    self.assertEqual(payload["day"]["load_kwh"],fsum(h["load_kw"] for h in payload["hours"]))
                    self.assertTrue(all(h["timestamp"].startswith(day) for h in payload["hours"]))
                    all_hours.extend(payload["hours"])
            self.assertEqual(len(all_hours),8760)
            self.assertEqual(len({h['timestamp'] for h in all_hours}),8760)
            self.assertAlmostEqual(fsum(h['grid_import_kw'] for h in all_hours),scenario.metrics['import_kwh'])
            for index, (actual, expected) in enumerate(zip(all_hours,scenario.hours,strict=True)):
                for key in ('load_kw','pv_kw','grid_import_kw','export_kw','charge_kw','discharge_kw','stored_kwh'):
                    self.assertEqual(actual[key],getattr(expected,key))
                self.assertEqual(actual['floor_sources'],list(self.source.hours[index].floor_sources))
            selected=self.read(f'overview/{ident}/2019-04.json')
            hour=selected['days']['2019-04-29']['hours'][14]
            index=next(i for i,h in enumerate(self.source.hours) if h.timestamp.date()==date(2019,4,29) and h.timestamp.hour==14)
            self.assertEqual(hour['grid_import_kw'],scenario.hours[index].grid_import_kw)
            self.assertEqual(selected['overview']['annual']['bill_thb'],scenario.metrics['bill_thb'])
            self.assertEqual(self.read(f'economics/{ident}.json')['money_thb']['building_bill'],scenario.metrics['bill_thb'])

    def test_manifest_publication_scope_hashes_missing_irr_and_comparisons(self):
        self.assertEqual([s['id'] for s in self.manifest['scenarios']],['S0','S1','S2','S3'])
        self.assertEqual(self.manifest['fx']['currency'],'THB')
        self.assertTrue(self.manifest['omitted'])
        self.assertEqual(self.read('verification.json')['protected_comparisons'],175913)
        for name, digest in self.manifest['files'].items():
            self.assertEqual(sha256((self.output/name).read_bytes()).hexdigest(),digest)
            self.assertEqual(Path(name).suffix,'.json')
        self.assertIsNone(self.read('economics/S3.json')['irr']['value'])
        self.assertFalse(self.read('comparisons.json')['S0']['S2']['compatible']) # Unsettled battery boundaries preserved.
        self.assertTrue(self.read('comparisons.json')['S0']['S1']['compatible'])
        self.assertNotIn(str(self.source.path), (self.output/'manifest.json').read_text())

    def test_fixed_timestamp_reproduces_exact_files(self):
        other=self.root/'repeat/demo-data/demo'
        manifest=export_demo(other,exported_at=STAMP)
        self.assertEqual(manifest,self.manifest)
        for name in ['manifest.json',*manifest['files']]:
            self.assertEqual((self.output/name).read_bytes(),(other/name).read_bytes())

    def test_s4_opt_in_both_modes_null_money_and_read_only_database(self):
        path=self.root/'private.sqlite3'
        store=ScenarioStore(path)
        request=PresetProductionConfirmation(design={'latitude':13.738,'longitude':100.529,'utc_offset_hours':7,'tilt_deg':15,'azimuth_deg':180},
            power_stage='ac_before_inverter_limit',confirm_source_applicability=True,losses_already_included=True)
        metadata,values,flags,csv_text=production_input(request,self.source)
        prod=store.store_production(metadata,values,flags,csv_text)
        identifiers=[]
        for mode in ('behind_building_meter','separate_export_meter'):
            item=store.create('PRIVATE_NAME_DO_NOT_PUBLISH','S0',self.source,preset_id='S4')
            config=deepcopy(item['config'])
            # All completions are hypothetical QA inputs, not approved public S4 design facts.
            config['ground'].update(connection_mode=mode,azimuth_deg=180,inverter_kw=550,export_limit_kw=200,
                land_area_m2=15000,usable_fraction=.8,module_length_m=2,module_width_m=1.2,modules_per_row=25,
                row_pitch_m=4,setback_m=2,access_area_m2=100,production_id=prod['id'],sale_evidence='PRIVATE_EVIDENCE_DO_NOT_PUBLISH')
            config['building_export_limit_kw']=10
            store.save(item['id'],item['name'],1,config,self.source)
            store.calculate(item['id'],2,self.source)
            identifiers.append(item['id'])
        before=sha256(path.read_bytes()).hexdigest()
        output=self.root/'s4/demo-data/demo'
        manifest=export_demo(output,database=path,s4_ids=identifiers,exported_at=STAMP)
        self.assertEqual(sha256(path.read_bytes()).hexdigest(),before)
        self.assertFalse(manifest['omitted'])
        self.assertEqual([s['id'] for s in manifest['scenarios']][-2:],['S4-behind','S4-separate'])
        for name in ['manifest.json',*manifest['files']]:
            text=(output/name).read_text()
            self.assertNotIn('PRIVATE_',text)
            self.assertNotIn(str(path),text)
        data=json.loads((output/'overview/S4-separate/2019-04.json').read_bytes())
        self.assertAlmostEqual(data['overview']['ground_plant']['input_annual_kwh'],767489.25,places=6)
        for day,payload in data['days'].items():
            for hour in payload['hours']:
                self.assertLessEqual(hour['plant_export_kw'],200)
                self.assertAlmostEqual(hour['load_kw']+hour['charge_kw'],hour['pv_kw']+hour['grid_import_kw']+hour['discharge_kw']-hour['export_kw'])
            self.assertGreaterEqual(payload['plant_day']['input_kwh'],payload['plant_day']['export_kwh'])
            expected=self.read('overview/S0/2019-04.json')['days'][day]
            self.assertEqual([h['grid_import_kw'] for h in payload['hours']],[h['grid_import_kw'] for h in expected['hours']])
        econ=json.loads((output/'economics/S4-separate.json').read_bytes())
        self.assertIsNone(econ['money_thb']['plant_sales_revenue'])
        self.assertIsNone(econ['money_thb']['combined_net_energy_expenditure'])
        self.assertEqual(econ['identity']['revision'],2)
        self.assertEqual(econ['money_thb']['building_bill'],self.model.scenarios['S0'].metrics['bill_thb'])
        behind=json.loads((output/'overview/S4-behind/2019-04.json').read_bytes())
        self.assertTrue(all(h['export_kw']<=10+1e-8 for d in behind['days'].values() for h in d['hours']))
        # An input edit invalidates export; missing money alone did not.
        current=store.get(identifiers[0],self.source)
        store.save(current['id'],current['name'],current['revision'],current['config'],self.source)
        with self.assertRaises(ScenarioConflict): selected_s4(ReadOnlyStore(path),[current['id']],self.source)

    def test_unconfigured_s4_is_rejected_and_output_path_is_scoped(self):
        path=self.root/'incomplete.sqlite3';store=ScenarioStore(path)
        item=store.create('Incomplete','S0',self.source,preset_id='S4')
        with self.assertRaisesRegex(ValueError,'missing'):
            selected_s4(ReadOnlyStore(path),[item['id']],self.source)
        with self.assertRaises(ValueError):export_demo(self.root)
        with self.assertRaises(ValueError):export_demo(self.output,s4_ids=[item['id']])
