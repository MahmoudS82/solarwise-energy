"""4B: independent meters, constrained exports, conservation and missing money."""

from copy import deepcopy
from datetime import timezone
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.pv_assets import (GroundAsset, HypotheticalProduction, ProductionDesign, ProductionImport,
                          ground_power, parse_production)
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioStore
from app.workbook import import_workbook


def example_ground():
    return GroundAsset(enabled=True, connection_mode="separate_export_meter", latitude=13.74, longitude=100.53,
                       utc_offset_hours=7, tilt_deg=25, azimuth_deg=180, capacity_kwp=100, module_count=200,
                       module_rating_kw=.5, inverter_kw=60, export_limit_kw=40, land_area_m2=2000,
                       usable_fraction=.8, module_length_m=2, module_width_m=1, modules_per_row=20,
                       row_pitch_m=4, setback_m=2, access_area_m2=100,
                       capex_thb=1000000, annual_om_thb=10000, annual_land_lease_thb=2000,
                       annual_connection_thb=1000, sale_price_thb_kwh=1.5, sale_tax_fraction=0,
                       sale_price_status="hypothetical", costs_status="hypothetical").model_dump()


class GroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = import_workbook(DEFAULT_WORKBOOK)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.store = ScenarioStore(Path(self.temp.name) / "scenarios.sqlite3")
        self.item = self.store.create("Ground test", "S2", self.source)
        self.config = deepcopy(self.item["config"])
        self.config["economics_mode"] = "workbook_compatible"  # Preserve the milestone-4 numeric regression fixture.
        self.config["ground"] = example_ground()
        design = ProductionDesign(**{k: self.config["ground"][k] for k in ProductionDesign.model_fields})
        production = self.store.hypothetical(HypotheticalProduction(design=design), self.source)
        self.config["ground"]["production_id"] = production["id"]

    def tearDown(self):
        self.temp.cleanup()

    def calculate(self, config):
        current = self.store.get(self.item["id"], self.source)
        saved = self.store.save(self.item["id"], "Ground test", current["revision"], config, self.source)
        self.store.calculate(self.item["id"], saved["revision"], self.source)
        return self.store.result(self.item["id"], self.source)

    def test_separate_meter_changes_never_reduce_building_imports_or_demand(self):
        disabled = deepcopy(self.config); disabled["ground"]["enabled"] = False
        base = self.calculate(disabled)
        separate = self.calculate(self.config)
        for before, after in zip(base["hours"], separate["hours"], strict=True):
            for key in ("grid_import_kw", "charge_kw", "discharge_kw", "stored_kwh", "building_export_kw"):
                self.assertEqual(before[key], after[key])
        for before, after in zip(base["monthly"], separate["monthly"], strict=True):
            self.assertEqual(before["demand_thb"], after["demand_thb"])
            self.assertEqual(before["building_bill_thb"], after["building_bill_thb"])
        ledger = separate["accounting"]
        self.assertAlmostEqual(ledger["combined_net_energy_expenditure_thb"], ledger["building_bill_thb"] + 13000 - ledger["plant_sales_revenue_thb"])
        self.assertGreater(ledger["plant_sales_revenue_thb"], 0)
        self.assertEqual(separate["ground"]["production"]["kind"], "hypothetical")
        self.assertTrue(separate["physical_checks"]["passed"])

    def test_zero_export_and_inverter_clipping_are_distinct(self):
        self.config["ground"]["export_limit_kw"] = 0
        result = self.calculate(self.config)
        ground = next(a for a in result["assets"] if a["id"] == "ground_plant")
        self.assertEqual(ground["export_kwh"], 0)
        self.assertAlmostEqual(ground["available_kwh"], ground["curtailed_kwh"])
        self.assertGreater(ground["inverter_clipping_kwh"], 0)
        self.assertEqual(result["accounting"]["plant_sales_revenue_thb"], 0)

    def test_shared_cap_allocation_and_no_double_credit(self):
        self.config["ground"]["connection_mode"] = "behind_building_meter"
        self.config["ground"]["capacity_kwp"] = 1000
        self.config["ground"]["module_count"] = 2000
        self.config["ground"]["land_area_m2"] = 20000
        self.config["ground"]["inverter_kw"] = 700
        self.config["building_export_limit_kw"] = 10
        result = self.calculate(self.config)
        for row in result["hours"]:
            self.assertLessEqual(row["building_export_kw"], 10 + 1e-8)
            self.assertAlmostEqual(row["building_export_kw"], fsum(a["export_kw"] for a in row["asset_flows"].values()))
            for asset in row["asset_flows"].values():
                self.assertAlmostEqual(asset["available_kw"], fsum(asset[k] for k in ("to_load_kw", "to_battery_kw", "export_kw", "curtailed_kw")), places=8)
        ledger = result["accounting"]
        self.assertTrue(ledger["plant_revenue_already_in_building_bill"])
        self.assertGreater(ledger["plant_sales_revenue_thb"], 0)
        self.assertGreater(fsum(row["building_curtailed_kw"] for row in result["hours"]), 0)
        self.assertAlmostEqual(ledger["combined_net_energy_expenditure_thb"], ledger["building_bill_thb"] + 13000)
        self.assertAlmostEqual(ledger["building_import_charges_thb"] - ledger["rooftop_export_credit_thb"] - ledger["plant_sales_revenue_thb"], ledger["building_bill_thb"])
        self.config["building_export_limit_kw"] = 0
        zero = self.calculate(self.config)
        self.assertEqual(zero["annual"]["export_kwh"], 0)
        self.assertTrue(zero["physical_checks"]["passed"])

    def test_missing_prices_and_costs_allow_physics_not_fabricated_economics(self):
        self.config["ground"]["sale_price_thb_kwh"] = None
        self.config["ground"]["annual_om_thb"] = None
        result = self.calculate(self.config)
        ledger = result["accounting"]
        self.assertIsNotNone(ledger["building_bill_thb"])
        self.assertIsNone(ledger["plant_sales_revenue_thb"])
        self.assertIsNone(ledger["plant_operating_costs_thb"])
        self.assertIsNone(ledger["combined_net_energy_expenditure_thb"])
        self.assertIsNone(result["annual"]["npv_thb"])
        self.assertGreater(fsum(row["plant_export_kw"] for row in result["hours"]), 0)
        self.config["ground"]["connection_mode"] = "behind_building_meter"
        self.config["building_export_limit_kw"] = 100
        behind = self.calculate(self.config)
        self.assertIsNone(behind["accounting"]["building_bill_thb"])

    def test_disabled_incomplete_plant_and_independent_area_constraints(self):
        self.config["ground"] = GroundAsset().model_dump()
        disabled = self.calculate(self.config)
        self.assertAlmostEqual(disabled["annual"]["bill_thb"], 9409067.949082999, places=6)
        self.assertEqual(disabled["accounting"]["plant_operating_costs_thb"], 0)
        self.config["ground"] = example_ground()
        self.config["ground"]["production_id"] = None
        with self.assertRaisesRegex(ValueError, "own validated production"):
            self.calculate(self.config)
        self.config["ground"]["land_area_m2"] = 10
        with self.assertRaisesRegex(ValueError, "exceeding"):
            self.calculate(self.config)
        self.assertEqual(self.config["inputs"]["pv"]["usable_m2"], 350)

    def test_csv_alignment_flags_validation_and_no_double_clipping(self):
        design = ProductionDesign(**{k: self.config["ground"][k] for k in ProductionDesign.model_fields})
        lines = ["timestamp,power_kw_per_kwp,quality_flag"] + [f"{h.timestamp.astimezone(timezone.utc).isoformat()},0.4,simulated_input" for h in self.source.hours]
        request = ProductionImport(name="Test hourly CSV", declaration="simulation", reference="Test fixture, not measured", design=design,
                                   power_stage="ac_after_inverter_limit", reference_capacity_kwp=100, reference_inverter_kw=60, csv_text="\n".join(lines))
        imported = self.store.import_production(request, self.source)
        production = self.store.production(imported["id"])
        self.assertEqual(production["flags"][0], "simulated_input")
        values, clips = ground_power(GroundAsset.model_validate(self.config["ground"]), production, self.source)
        self.assertEqual(values[0], 40)
        self.assertIsNone(clips[0])
        for bad in ["\n".join(lines[:-1]), "\n".join(lines + [lines[1]]), "\n".join(lines).replace(",0.4,", ",nan,", 1),
                    "\n".join(lines).replace(lines[1].split(',')[0], "2019-01-01T00:00:00", 1)]:
            with self.assertRaises(ValueError):
                parse_production(request.model_copy(update={"csv_text": bad}), self.source)
        changed = GroundAsset.model_validate({**self.config["ground"], "tilt_deg": 30})
        with self.assertRaisesRegex(ValueError, "differs"):
            ground_power(changed, production, self.source)

    def test_mode_switch_saved_stale_until_recalculation(self):
        first = self.calculate(self.config)
        item = self.store.get(self.item["id"], self.source)
        self.config["ground"]["connection_mode"] = "behind_building_meter"
        self.config["building_export_limit_kw"] = 20
        saved = self.store.save(item["id"], "Mode changed", item["revision"], self.config, self.source)
        self.assertTrue(saved["stale"])
        self.assertEqual(saved["last_result"]["summary"]["accounting"]["connection_mode"], "separate_export_meter")
        result = self.calculate(self.config)
        self.assertEqual(result["accounting"]["connection_mode"], "behind_building_meter")
        self.assertNotEqual(result["annual"]["import_kwh"], first["annual"]["import_kwh"])

    def test_module_capacity_design_and_meter_inputs_are_explicit(self):
        invalid = deepcopy(self.config)
        invalid["ground"]["module_count"] = 201
        with self.assertRaisesRegex(ValueError, "module_count"):
            self.calculate(invalid)
        invalid = deepcopy(self.config)
        invalid["ground"]["row_pitch_m"] = .1
        with self.assertRaisesRegex(ValueError, "Row pitch"):
            self.calculate(invalid)
        invalid = deepcopy(self.config)
        invalid["ground"]["connection_mode"] = "behind_building_meter"
        invalid["building_export_limit_kw"] = None
        with self.assertRaisesRegex(ValueError, "explicit export"):
            self.calculate(invalid)
        invalid = deepcopy(self.config)
        invalid["ground"]["sale_price_status"] = "evidence_supplied"
        with self.assertRaisesRegex(ValueError, "evidence reference"):
            self.calculate(invalid)

    def test_production_tampering_and_input_changes_remain_stale(self):
        production = self.store.production(self.config["ground"]["production_id"])
        self.assertEqual(len(production["flags"]), 8760)
        with self.store.connection() as db:
            db.execute("UPDATE productions SET flags=? WHERE id=?", ('["tampered"]', production["id"]))
        with self.assertRaisesRegex(ValueError, "changed or is corrupt"):
            self.calculate(self.config)


if __name__ == "__main__":
    unittest.main()
