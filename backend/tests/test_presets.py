"""S4 uses a labelled reconstruction, never invented screenshot readings."""

from copy import deepcopy
import csv
from io import StringIO
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import create_app
from app.presets import catalog, definition, representative_table, PresetProductionConfirmation, production_input
from app.pv_assets import ground_power, GroundAsset
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioStore, ScenarioConflict
from app.workbook import import_workbook


class PresetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = import_workbook(DEFAULT_WORKBOOK)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "scenarios.sqlite3"
        self.store = ScenarioStore(self.path)

    def confirmation(self, **changes):
        return PresetProductionConfirmation.model_validate({"design":{"latitude":13.738,"longitude":100.529,
            "utc_offset_hours":7,"tilt_deg":15,"azimuth_deg":180}, "power_stage":"ac_before_inverter_limit",
            "confirm_source_applicability":True,"losses_already_included":True, **changes})

    def production(self, **changes):
        metadata, values, flags, raw = production_input(self.confirmation(**changes), self.source)
        ident = self.store.store_production(metadata, values, flags, raw)["id"]
        return self.store.production(ident)

    def complete(self, mode="separate_export_meter"):
        item = self.store.create("S4 QA", "S0", self.source, preset_id="S4")
        config = deepcopy(item["config"])
        config["ground"].update(azimuth_deg=180, inverter_kw=550, connection_mode=mode, export_limit_kw=200,
            land_area_m2=15000, usable_fraction=.8, module_length_m=2, module_width_m=1.2,
            modules_per_row=25, row_pitch_m=4, setback_m=2, access_area_m2=100,
            production_id=self.production()["id"])
        config["building_export_limit_kw"] = 10
        return item, config

    def calculate(self, item, config):
        current = self.store.get(item["id"], self.source)
        saved = self.store.save(item["id"], item["name"], current["revision"], config, self.source)
        self.store.calculate(item["id"], saved["revision"], self.source)
        return self.store.result(item["id"], self.source)

    def test_source_controlled_reconstruction_and_monthly_energy(self):
        p, table = representative_table()
        workbook = load_workbook(DEFAULT_WORKBOOK, read_only=True, data_only=False)
        sheet = workbook["PV_From_SheetFinal"]
        rows = list(sheet.iter_rows(min_row=17,max_row=40,min_col=2,max_col=13,values_only=True))
        for h in range(24):
            for m in range(12):
                self.assertAlmostEqual(float(table[h][m]), rows[h][m] * .55)
        workbook.close()
        production = self.production()
        self.assertEqual(len(production["values"]),8760)
        self.assertEqual(len(production["flags"]),8760)
        self.assertEqual(set(production["flags"]),{"repeated_monthly_day_old_system_reconstruction"})
        for m, expected in enumerate(p["expected_monthly_kwh"],1):
            actual = fsum(v*550 for v,h in zip(production["values"],self.source.hours) if h.timestamp.month==m)
            self.assertAlmostEqual(actual,expected,places=7)
        self.assertAlmostEqual(fsum(production["values"])*550,767489.25,places=7)
        with self.store.connection() as db:
            raw = db.execute("SELECT original_csv FROM productions").fetchone()[0]
        csv_rows = list(csv.DictReader(StringIO(raw)))
        timestamps = [r["timestamp"] for r in csv_rows]
        self.assertEqual(len(set(timestamps)),8760)
        self.assertEqual(timestamps,[h.timestamp.isoformat() for h in self.source.hours])
        self.assertEqual(timestamps[0],"2019-01-01T00:00:00+07:00")
        self.assertEqual(timestamps[-1],"2019-12-31T23:00:00+07:00")
        self.assertIn("not_independently_verified",production["metadata"]["basis_confirmation"]["status"])
        self.assertIn("unavailable",p["verification_status"])

    def test_parent_choices_clean_install_isolation_and_restart(self):
        self.assertEqual([p["id"] for p in catalog()],["S0","S1","S2","S3","S4"])
        self.assertEqual(self.store.list(self.source),[])
        for base in ("S0","S1","S2","S3"):
            normal = self.store.create("Ordinary",base,self.source)
            preset = self.store.create("Preset",base,self.source,preset_id="S4")
            for key in ("inputs","asset_enabled","economics_mode","base_scenario","asset_sources"):
                self.assertEqual(preset["config"][key],normal["config"][key])
            self.assertEqual(preset["source"]["preset"]["id"],"S4")
            self.assertEqual(preset["config"]["ground"]["capacity_kwp"],550)
            for field in ("inverter_kw","azimuth_deg","land_area_m2","production_id","export_limit_kw","sale_price_thb_kwh","capex_thb"):
                self.assertIsNone(preset["config"]["ground"][field])
            changed = deepcopy(preset["config"]); changed["ground"]["connection_mode"]="separate_export_meter"
            self.store.save(preset["id"],"Changed",1,changed,self.source)
            self.assertFalse(self.store.get(normal["id"],self.source)["config"]["ground"]["enabled"])
            reopened = ScenarioStore(self.path).get(preset["id"],self.source)
            self.assertEqual(reopened["revision"],2)
            self.assertEqual(reopened["source"]["preset"]["manifest_sha256"],definition()["manifest_sha256"])

    def test_basis_confirmation_clipping_and_capacity_binding(self):
        production = self.production()
        item, config = self.complete()
        g = GroundAsset.model_validate(config["ground"])
        values, clips = ground_power(g,production,self.source)
        self.assertAlmostEqual(fsum(values),767489.25,places=7)
        self.assertEqual(fsum(clips),0)
        capped = g.model_copy(update={"inverter_kw":100})
        clipped, losses = ground_power(capped,production,self.source)
        self.assertAlmostEqual(fsum(clipped)+fsum(losses),767489.25,places=7)
        after = self.production(power_stage="ac_after_inverter_limit",reference_inverter_kw=550)
        unchanged, unknown_loss = ground_power(g,after,self.source)
        self.assertEqual(values,unchanged)
        self.assertTrue(all(v is None for v in unknown_loss))
        for changed in (g.model_copy(update={"capacity_kwp":600}),g.model_copy(update={"loss_percent":10}),g.model_copy(update={"azimuth_deg":0})):
            with self.assertRaises(ValueError): ground_power(changed,production,self.source)
        with self.assertRaises(ValueError): production_input(self.confirmation(power_stage="ac_after_inverter_limit"),self.source)

    def test_both_meter_modes_caps_missing_money_and_stale(self):
        item, config = self.complete()
        disabled = deepcopy(config); disabled["ground"]["enabled"] = False
        baseline = self.calculate(item,disabled)
        separate = self.calculate(item,config)
        self.assertTrue(separate["physical_checks"]["passed"])
        for a,b in zip(baseline["hours"],separate["hours"]):
            self.assertEqual(a["grid_import_kw"],b["grid_import_kw"])
            self.assertLessEqual(b["plant_export_kw"],200+1e-8)
        for a,b in zip(baseline["monthly"],separate["monthly"]): self.assertEqual(a["demand_thb"],b["demand_thb"])
        self.assertIsNone(separate["accounting"]["plant_sales_revenue_thb"])
        self.assertIsNone(separate["accounting"]["combined_net_energy_expenditure_thb"])
        self.assertIsNotNone(separate["accounting"]["building_bill_thb"])
        # Explicit hypothetical test costs/price only; never preset defaults.
        config["ground"].update(connection_mode="behind_building_meter",sale_price_thb_kwh=2,sale_tax_fraction=0,
            capex_thb=10000000,annual_om_thb=10000,annual_land_lease_thb=0,annual_connection_thb=0)
        behind = self.calculate(item,config)
        self.assertTrue(behind["physical_checks"]["passed"])
        self.assertLess(behind["annual"]["import_kwh"],separate["annual"]["import_kwh"])
        for row in behind["hours"]:
            self.assertLessEqual(row["building_export_kw"],10+1e-8)
            self.assertAlmostEqual(row["building_export_kw"],fsum(a["export_kw"] for a in row["asset_flows"].values()))
        ledger=behind["accounting"]
        self.assertAlmostEqual(ledger["combined_net_energy_expenditure_thb"],ledger["building_bill_thb"]+10000)
        self.assertTrue(ledger["plant_revenue_already_in_building_bill"])
        config["building_export_limit_kw"]=0
        zero = self.calculate(item,config)
        self.assertEqual(zero["annual"]["export_kwh"],0)
        config["ground"]["connection_mode"]="separate_export_meter";config["ground"]["export_limit_kw"]=0
        zero = self.calculate(item,config)
        self.assertEqual(fsum(r["plant_export_kw"] for r in zero["hours"]),0)
        current=self.store.get(item["id"],self.source)
        self.store.save(item["id"],"Edited",current["revision"],config,self.source)
        with self.assertRaises(ScenarioConflict): self.store.result(item["id"],self.source)

    def test_http_templates_creation_and_explicit_confirmation(self):
        app=create_app(source_loader=lambda _:self.source,db_path=self.path)
        with TestClient(app) as c:
            self.assertEqual(c.get('/api/scenarios/templates').json()[-1]['id'],'S4')
            self.assertEqual(c.get('/api/scenarios').json(),[])
            created=c.post('/api/scenarios',json={'name':'S4 API','base_scenario':'S1','preset_id':'S4'})
            self.assertEqual(created.status_code,201)
            self.assertEqual(c.post('/api/scenarios',json={'name':'Invalid','base_scenario':'S4'}).status_code,422)
            request=self.confirmation().model_dump()
            request['confirm_source_applicability']=False
            self.assertEqual(c.post('/api/scenarios/production/presets/S4',json=request).status_code,422)
            self.assertEqual(c.get('/api/scenarios/production/sources').json(),[])
            request['confirm_source_applicability']=True
            first=c.post('/api/scenarios/production/presets/S4',json=request)
            second=c.post('/api/scenarios/production/presets/S4',json=request)
            self.assertEqual(first.status_code,201)
            self.assertEqual(first.json()['id'],second.json()['id'])
            self.assertEqual(first.json()['hour_count'],8760)
            ident=created.json()['id']
            self.assertEqual(c.post(f'/api/scenarios/{ident}/calculate',json={'expected_revision':1}).status_code,422)
