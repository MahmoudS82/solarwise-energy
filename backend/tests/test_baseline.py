"""Focused physical, financial, import, independence and reconciliation tests."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from app.calculations import (DispatchHour, cashflows, dispatch, financial_result,
                              irr, monthly_bills, npv, onpeak, physical_checks,
                              reconstruct_pv, run_model, simple_payback)
from app.reconcile import DEFAULT_WORKBOOK, compare, main, read_targets
from app.workbook import LoadHour, SourceError, import_workbook


class BaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = import_workbook(DEFAULT_WORKBOOK)
        cls.result = run_model(cls.source)
        cls.targets = read_targets(DEFAULT_WORKBOOK)

    def synthetic_load(self, wall, power):
        return LoadHour(2, wall, wall.replace(tzinfo=timezone(timedelta(hours=7))),
                        power, (power, 0, 0, 0, 0, 0, 0), ("orig2019",) * 7)

    def test_all_monthly_annual_hourly_and_cashflow_targets(self):
        report = compare(self.result, self.targets)
        self.assertTrue(report["passed"], report["failures"])
        self.assertEqual(report["groups"]["monthly_scenario [THB]"]["count"], 48)
        self.assertEqual(report["groups"]["cashflows [THB]"]["count"], 104)
        self.assertGreater(report["count"], 175000)

    def test_import_preserves_measurements_flags_and_time_basis(self):
        s = self.source
        self.assertEqual(len(s.hours), 8760)
        self.assertEqual(s.hours[0].source_wall_time, datetime(2019, 1, 1))
        self.assertEqual(s.hours[-1].timestamp.utcoffset(), timedelta(hours=7))
        self.assertAlmostEqual(s.hours[0].building_kw, 97.229)
        self.assertEqual(s.hours[0].floor_sources, ("orig2019",) * 7)
        q = self.result.load_statistics["quality"]
        self.assertEqual(q["building_hours"], {"all_orig": 4005, "mixed": 4755})
        self.assertEqual(q["floor_hours"][5]["from2018"], 1671)
        self.assertAlmostEqual(q["filled_floor_energy_kwh"], 164983.222611822, places=6)
        self.assertEqual(s.mapped_cells["added_pv"].raw_value, "=PV_From_SheetFinal!B10")
        self.assertEqual(s.inputs.pv.panel_count, 135)
        self.assertEqual(s.inputs.pv.panel_count * s.inputs.pv.module_m2, 351)

    def test_input_and_engine_do_not_depend_on_cached_output_values(self):
        # Change caches and even introduce errors in an engine sheet, in a TEMP copy.
        # A formula/value importer of those sheets would now produce invalid outputs.
        with TemporaryDirectory() as directory:
            target = Path(directory) / "poisoned.xlsx"
            import xml.etree.ElementTree as ET
            with ZipFile(DEFAULT_WORKBOOK) as original:
                ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                relations = {e.attrib["Id"]: e.attrib["Target"] for e in ET.fromstring(original.read("xl/_rels/workbook.xml.rels"))}
                poisoned = set()
                for sheet in ET.fromstring(original.read("xl/workbook.xml")).find("s:sheets", ns):
                    if sheet.attrib["name"] in {"Dispatch", "Scenario_Results", "Calc_Hourly", "PV_Hourly", "Scen_Monthly"}:
                        rel = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
                        path = relations[rel]
                        poisoned.add(path.lstrip("/") if path.startswith("/") else "xl/" + path)
                self.assertEqual(len(poisoned), 5)
                with ZipFile(target, "w") as output:
                    for item in original.infolist():
                        data = original.read(item.filename)
                        if item.filename in poisoned:
                            root = ET.fromstring(data)
                            for c in root.findall("s:sheetData/s:row/s:c", ns):
                                v = c.find("s:v", ns)
                                if v is not None and c.attrib.get("t") != "s" and not c.attrib["r"].startswith("A"):
                                    v.text = "999999999"
                            data = ET.tostring(root)
                        output.writestr(item, data)
            calculated = run_model(import_workbook(target))
            for name in self.result.scenarios:
                self.assertEqual(calculated.scenarios[name].metrics, self.result.scenarios[name].metrics)
            mismatch = compare(calculated, read_targets(target))
            self.assertFalse(mismatch["passed"])

    def test_missing_flags_duplicate_time_and_unsupported_pv_are_rejected(self):
        # Patch literal input cells in temporary ZIP copies, never the original.
        import xml.etree.ElementTree as ET
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with ZipFile(DEFAULT_WORKBOOK) as original:
            parts = {item.filename: original.read(item.filename) for item in original.infolist()}
        with TemporaryDirectory() as directory:
            relations = {e.attrib["Id"]: e.attrib["Target"] for e in ET.fromstring(parts["xl/_rels/workbook.xml.rels"])}
            sheets = ET.fromstring(parts["xl/workbook.xml"]).find("s:sheets", ns)
            for name, cell, value in [("Hourly_Load", "H2", None), ("Hourly_Load", "A3", "43466"),
                                      ("PV_From_SheetFinal", "B13", "0")]:
                sh = next(s for s in sheets if s.attrib["name"] == name)
                rel = sh.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
                path = relations[rel]
                path = path.lstrip("/") if path.startswith("/") else "xl/" + path
                root = ET.fromstring(parts[path])
                c = root.find(f".//s:c[@r='{cell}']", ns)
                if value is None:
                    c.remove(c.find("s:v", ns))
                else:
                    c.find("s:v", ns).text = value
                altered = Path(directory) / f"{name}.xlsx"
                with ZipFile(altered, "w") as output:
                    for part_name, data in parts.items():
                        output.writestr(part_name, ET.tostring(root) if part_name == path else data)
                with self.assertRaises(SourceError):
                    import_workbook(altered)

    def test_hourly_physics_and_terminal_energy_are_explicit(self):
        checks = physical_checks(self.result)
        self.assertTrue(all(c["passed"] for c in checks.values()))
        for name in ("S2", "S3"):
            self.assertAlmostEqual(checks[name]["initial_energy_kwh"], 20)
            self.assertAlmostEqual(checks[name]["final_energy_kwh"], 200)
            h = self.result.scenarios[name].hours
            b = self.source.inputs.battery
            charged = fsum(x.charge_kw for x in h)
            discharged = fsum(x.discharge_kw for x in h)
            self.assertAlmostEqual(charged * b.efficiency - discharged / b.efficiency, 180, places=7)

    def test_known_battery_efficiency_and_limits(self):
        battery = replace(self.source.inputs.battery, capacity_kwh=10, power_kw=20,
                          roundtrip_efficiency=.81, depth_of_discharge=1)
        hours = (self.synthetic_load(datetime(2019, 1, 2, 8), 20),
                 self.synthetic_load(datetime(2019, 1, 2, 9), 20))
        h = dispatch(hours, (0, 0), self.source.inputs.tariff, battery)
        self.assertAlmostEqual(h[0].charge_kw, 10 / .9)
        self.assertAlmostEqual(h[0].stored_kwh, 10)
        self.assertAlmostEqual(h[1].discharge_kw, 9)
        self.assertAlmostEqual(h[1].stored_kwh, 0)
        self.assertAlmostEqual(h[1].discharge_kw / h[0].charge_kw, .81)
        self.assertEqual(h[0].discharge_kw, 0)
        self.assertEqual(h[1].charge_kw, 0)

    def test_surplus_only_and_threshold_dispatch(self):
        battery = replace(self.source.inputs.battery, grid_charge=False, discharge_threshold_kw=350)
        hours = tuple(self.synthetic_load(datetime(2019, 1, 2, hour), power) for hour, power in [(8, 20), (9, 400), (10, 300)])
        h = dispatch(hours, (200, 0, 0), self.source.inputs.tariff, battery)
        self.assertEqual(h[0].charge_kw, 100)
        self.assertEqual(h[0].export_kw, 80)
        self.assertEqual(h[1].discharge_kw, 50)
        self.assertEqual(h[1].grid_import_kw, 350)
        self.assertEqual(h[2].discharge_kw, 0)
        no_surplus = dispatch(hours, (0, 0, 0), self.source.inputs.tariff, battery)
        self.assertTrue(all(x.charge_kw == x.discharge_kw == 0 for x in no_surplus))

    def test_monthly_peak_billing_and_vat_before_export_credit(self):
        tariff = replace(self.source.inputs.tariff, demand_thb_kw=2, onpeak_thb_kwh=3,
                         offpeak_thb_kwh=1, service_thb=4, ft_thb_kwh=.5, vat=.1, export_thb_kwh=2)
        def hour(month, power, peak, export=0):
            return DispatchHour(datetime(2019, month, 2, 10, tzinfo=timezone.utc), 0, 0, peak, 0, 0, None, power, export)
        bills = monthly_bills((hour(1, 10, True, 2), hour(1, 100, False), hour(2, 20, True)), tariff)
        self.assertEqual(bills[0].peak_kw, 10)  # 100 kW off-peak is not billed demand.
        self.assertEqual(sum(b.demand_thb for b in bills), 60)  # Sum of monthly peaks, not annual peak × 12.
        self.assertAlmostEqual(bills[0].bill_thb, (20 + 30 + 100 + 4 + 55) * 1.1 - 4)
        t = self.source.inputs.tariff
        self.assertFalse(onpeak(datetime(2019, 1, 5, 12), t))  # Saturday
        self.assertTrue(onpeak(datetime(2019, 1, 1, 9), t))  # Holiday treated as weekday in baseline.
        self.assertFalse(onpeak(datetime(2019, 1, 1, 22), t))

    def test_input_changes_propagate_to_energy_bills_finance_and_dispatch(self):
        i = self.source.inputs
        larger_pv = replace(i, pv=replace(i.pv, usable_m2=400))
        changed = run_model(self.source, larger_pv)
        self.assertGreater(changed.scenarios["S1"].metrics["pv_kwh"], self.result.scenarios["S1"].metrics["pv_kwh"])
        self.assertLess(changed.scenarios["S1"].metrics["bill_thb"], self.result.scenarios["S1"].metrics["bill_thb"])
        self.assertEqual(changed.scenarios["S0"].metrics, self.result.scenarios["S0"].metrics)
        expensive = run_model(self.source, replace(i, finance=replace(i.finance, pv_cost_thb_kwp=52000)))
        self.assertEqual(expensive.scenarios["S1"].metrics["bill_thb"], self.result.scenarios["S1"].metrics["bill_thb"])
        self.assertLess(expensive.scenarios["S1"].metrics["npv_thb"], self.result.scenarios["S1"].metrics["npv_thb"])
        no_grid = run_model(self.source, replace(i, battery=replace(i.battery, grid_charge=False)))
        self.assertEqual(no_grid.scenarios["S3"].metrics["discharge_kwh"], 0)
        tariff_changed = run_model(self.source, replace(i, tariff=replace(i.tariff, onpeak_thb_kwh=5)))
        self.assertGreater(tariff_changed.scenarios["S0"].metrics["bill_thb"], self.result.scenarios["S0"].metrics["bill_thb"])

    def test_new_profile_switch_changes_only_new_array_shape(self):
        i = replace(self.source.inputs, pv=replace(self.source.inputs.pv, new_profile_switch=2))
        old, new = reconstruct_pv(self.source, i)
        self.assertEqual(old, self.result.pv_existing_kw)
        self.assertAlmostEqual(fsum(new) / i.pv.added_kwp, fsum(old) / i.pv.existing_kwp)
        self.assertNotAlmostEqual(fsum(new), fsum(self.result.pv_new_kw))

    def test_financial_timing_replacement_and_year25_compatibility(self):
        f = replace(self.source.inputs.finance, escalation=0, degradation=0,
                    horizon_years=25, battery_life_years=12)
        cf = cashflows(1000, 200, 10, 300, f)
        self.assertEqual(cf[0], -1000)
        self.assertEqual(cf[1], 190)
        self.assertEqual(cf[12], -110)
        self.assertEqual(cf[24], 190)
        self.assertEqual(cf[25], 190)
        metrics = {"capex_thb": 1000, "saving_thb": 200, "om_thb": 10, "replacement_thb": 300}
        s = financial_result("example", (), (), metrics, f)
        self.assertAlmostEqual(s.metrics["npv_thb"], npv(f.discount_rate, cf[:25]))
        self.assertAlmostEqual(npv(f.discount_rate, cf) - s.metrics["npv_thb"], 190 / 1.07**25)
        self.assertIsNone(simple_payback(0, 10).value)
        self.assertEqual(simple_payback(100, -1).status, "never_nonpositive_year_one_benefit")

    def test_irr_unique_negative_multiple_and_unresolved(self):
        self.assertAlmostEqual(irr((-100, 110)).value, .1)
        self.assertAlmostEqual(irr((-100, 90)).value, -.1)
        ambiguous = irr((-100, 230, -132))
        self.assertEqual(ambiguous.status, "ambiguous_multiple_irrs")
        self.assertAlmostEqual(ambiguous.candidates[0], .1)
        self.assertAlmostEqual(ambiguous.candidates[1], .2)
        self.assertEqual(irr((0, 0)).status, "not_applicable_zero_cashflows")
        self.assertEqual(irr((-10, -10)).status, "undefined_no_sign_change")
        self.assertEqual(irr((-100, 10, -100)).status, "undefined_no_real_rate_above_minus_one")
        for s in (self.result.scenarios["S3"], self.result.battery_increment):
            self.assertIsNone(s.irr.value)
            self.assertEqual(s.irr.status, "unresolved_from_5_percent_guess")
            self.assertLess(s.analytical_irr.value, 0)
            self.assertAlmostEqual(npv(s.analytical_irr.value, s.cashflows_thb[:25]), 0, places=4)

    def test_invalid_parameters_and_unimplemented_mode_fail_explicitly(self):
        i = self.source.inputs
        for invalid in [replace(i, battery=replace(i.battery, roundtrip_efficiency=0)),
                        replace(i, finance=replace(i.finance, horizon_years=26)),
                        replace(i, pv=replace(i.pv, new_profile_switch=3)),
                        replace(i, tariff=replace(i.tariff, peak_start=9.5))]:
            with self.assertRaises(SourceError):
                run_model(self.source, invalid)
        with self.assertRaises(ValueError):
            run_model(self.source, mode="corrected")

    def test_cli_returns_failure_for_mismatched_target(self):
        targets = {name: dict(cells) for name, cells in self.targets.items()}
        targets["Scen_Monthly"]["F5"] += 1
        with patch("app.reconcile.import_workbook", return_value=self.source), \
             patch("app.reconcile.run_model", return_value=self.result), \
             patch("app.reconcile.read_targets", return_value=targets), \
             patch("builtins.print"):
            self.assertEqual(main([]), 1)

    def test_original_workbook_hash_is_unchanged(self):
        self.assertEqual(sha256(DEFAULT_WORKBOOK.read_bytes()).hexdigest(),
                         "8e5a4ad64c8d053145248c2b25d6d4cb26c6b60de18f523eecba38b80548802a")


if __name__ == "__main__":
    unittest.main()
