"""CLI and comparison-only access to cached workbook targets.

Run from backend: python -m app.reconcile --output ../data/processed/reconciliation.json
"""

import argparse
from collections import defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path
import sys
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

from .calculations import BASELINE_MODE, ModelResult, physical_checks, run_model
from .workbook import SourceError, WorkbookSource, import_workbook


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WORKBOOK = PROJECT_ROOT / "data/raw/Chamchuri5_Solar_Strategy_v5_final.xlsx"
TOLERANCES = {"kW": 1e-6, "kWp": 1e-6, "kW/kWp": 1e-6, "kWh": 1e-5, "THB": 0.01,
              "fraction": 1e-8, "years": 1e-7, "IRR": 1e-7, "count": 1e-6}
TARGET_SHEETS = ("Factors", "Monthly_Energy", "Data_Quality", "PV_From_SheetFinal",
                 "PV_Hourly", "Dispatch", "Scen_Monthly", "Scenario_Results", "Tariff_Cost", "Solar_Savings")


def read_targets(path: Path) -> dict:
    """Cached values only; this function is never called by run_model/import."""
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        return {name: {c.coordinate: c.value for row in book[name].iter_rows() for c in row if c.value is not None}
                for name in TARGET_SHEETS}
    finally:
        book.close()


class Comparison:
    def __init__(self, targets):
        self.targets = targets
        self.details = []
        self.groups = defaultdict(lambda: {"count": 0, "failed": 0, "max_absolute_difference": 0.0, "worst_reference": None})
        self.failures = []

    def check(self, group, sheet, cell, actual, unit, *, detail=True):
        expected = self.targets.get(sheet, {}).get(cell)
        difference = None
        if isinstance(actual, (int, float)) and not isinstance(actual, bool):
            passed = isinstance(expected, (int, float)) and not isinstance(expected, bool) and isfinite(actual) and isfinite(expected)
            if passed:
                difference = abs(actual - expected)
                passed = difference <= TOLERANCES[unit]
        else:
            passed = actual == expected
        row = {"reference": f"{sheet}!{cell}", "calculated": actual, "cached_target": expected,
               "unit": unit, "absolute_difference": difference, "passed": passed}
        g = self.groups[f"{group} [{unit}]"]
        g["count"] += 1
        g["failed"] += not passed
        if difference is not None and (g["worst_reference"] is None or difference > g["max_absolute_difference"]):
            g["max_absolute_difference"] = difference
            g["worst_reference"] = row["reference"]
        if detail:
            self.details.append(row)
        if not passed and len(self.failures) < 50:
            self.failures.append(row)


def compare(result: ModelResult, targets: dict) -> dict:
    c = Comparison(targets)
    stats = result.load_statistics
    for key, cell, unit in [
        ("energy_kwh", "B4", "kWh"), ("average_kw", "B5", "kW"), ("peak_kw", "B6", "kW"),
        ("minimum_kw", "B8", "kW"), ("load_factor", "B9", "fraction"), ("diversity_factor", "B11", "fraction"),
        ("transformer_capacity_factor", "B14", "fraction"), ("reserve_factor", "B15", "fraction"),
        ("utilization_factor", "B16", "fraction"), ("demand_factor", "B18", "fraction"),
    ]:
        c.check("annual_load", "Factors", cell, stats["annual"][key], unit)
    for m in range(1, 13):
        c.check("monthly_load", "Monthly_Energy", f"D{m+3}", stats["monthly"][str(m)]["energy_kwh"], "kWh")
    for floor, counts in enumerate(stats["quality"]["floor_hours"], start=12):
        for label, col in [("orig2019", "B"), ("interp", "C"), ("pattern", "D"), ("from2018", "E")]:
            c.check("quality", "Data_Quality", f"{col}{floor}", counts.get(label, 0), "count")
    for label, row in [("all_orig", 6), ("mixed", 7)]:
        c.check("quality", "Data_Quality", f"B{row}", stats["quality"]["building_hours"].get(label, 0), "count")
    c.check("pv_sizing", "PV_From_SheetFinal", "B9", result.inputs.pv.panel_count, "count")
    c.check("pv_sizing", "PV_From_SheetFinal", "B10", result.inputs.pv.added_kwp, "kWp")
    c.check("pv_yield", "PV_From_SheetFinal", "B79", fsum(result.pv_existing_kw), "kWh")
    c.check("pv_yield", "PV_From_SheetFinal", "B80", fsum(result.pv_new_kw), "kWh")
    for r, (old, new) in enumerate(zip(result.pv_existing_kw, result.pv_new_kw, strict=True), start=2):
        c.check("hourly_pv", "PV_Hourly", f"D{r}", old, "kW", detail=False)
        c.check("hourly_pv", "PV_Hourly", f"E{r}", new / result.inputs.pv.added_kwp if result.inputs.pv.added_kwp else 0.0, "kW/kWp", detail=False)

    metric_rows = {
        "pv_kwp": (5, "kWp"), "battery_kwh": (6, "kWh"), "battery_kw": (7, "kW"),
        "pv_kwh": (8, "kWh"), "export_kwh": (9, "kWh"), "discharge_kwh": (10, "kWh"),
        "cycles": (11, "count"), "import_kwh": (12, "kWh"), "peak_kw": (13, "kW"),
        "bill_thb": (14, "THB"), "saving_thb": (15, "THB"), "bill_reduction": (16, "fraction"),
        "capex_thb": (17, "THB"), "om_thb": (18, "THB"), "net_benefit_thb": (19, "THB"),
        "npv_thb": (21, "THB"), "replacement_thb": (23, "THB"),
    }
    for index, name in enumerate(("S0", "S1", "S2", "S3", "S2_minus_S1")):
        s = result.battery_increment if index == 4 else result.scenarios[name]
        col = chr(66 + index)
        for key, (row, unit) in metric_rows.items():
            c.check("annual_scenario", "Scenario_Results", f"{col}{row}", s.metrics[key], unit)
        payback_display = s.payback.value if s.payback.value is not None else ("-" if s.metrics["capex_thb"] == 0 else "never")
        irr_display = s.irr.value if s.irr.value is not None else ("-" if index == 0 else "n/a")
        c.check("payback", "Scenario_Results", f"{col}20", payback_display, "years")
        c.check("IRR", "Scenario_Results", f"{col}22", irr_display, "IRR")
        if index > 0:
            for year, cf in enumerate(s.cashflows_thb):
                c.check("cashflows", "Scenario_Results", f"{get_column_letter(year+2)}{27+index}", cf, "THB")
        if index == 4:
            continue
        for monthly in s.months:
            start = 2 + index * 5
            for offset, (value, unit) in enumerate([
                (monthly.onpeak_kwh, "kWh"), (monthly.offpeak_kwh, "kWh"), (monthly.peak_kw, "kW"),
                (monthly.export_kwh, "kWh"), (monthly.bill_thb, "THB"),
            ]):
                c.check("monthly_scenario", "Scen_Monthly", f"{chr(64+start+offset)}{monthly.month+4}", value, unit)
        cols = {
            "S0": ("F", None, None, None, "G", "H"),
            "S1": ("I", None, None, None, "J", "K"),
            "S2": ("L", "N", "O", "P", "Q", "R"),
            "S3": ("S", "U", "V", "W", "X", "Y"),
        }[name]
        for r, h in enumerate(s.hours, start=2):
            for col, value in zip(cols, (h.pv_kw, h.charge_kw, h.discharge_kw, h.stored_kwh, h.grid_import_kw, h.export_kw), strict=True):
                if col:
                    c.check("hourly_dispatch", "Dispatch", f"{col}{r}", value, "kWh" if col in ("P", "W") else "kW", detail=False)
    for offset, months in [(6, result.no_pv_months), (24, result.scenarios["S0"].months)]:
        for m in months:
            row = m.month - 1 + offset
            for col, value, unit in [
                ("B", m.onpeak_kwh, "kWh"), ("C", m.offpeak_kwh, "kWh"), ("D", m.peak_kw, "kW"),
                ("E", m.demand_thb, "THB"), ("F", m.energy_thb, "THB"), ("G", m.service_thb, "THB"),
                ("H", m.ft_thb, "THB"), ("J", m.vat_thb, "THB"), ("K", m.bill_thb, "THB"),
            ]:
                c.check("tariff_breakdown", "Tariff_Cost", f"{col}{row}", value, unit)
    before = fsum(m.bill_thb for m in result.no_pv_months)
    c.check("no_pv", "Tariff_Cost", "K18", before, "THB")
    c.check("existing_pv_savings", "Solar_Savings", "B14", before - result.scenarios["S0"].metrics["bill_thb"], "THB")
    return {"passed": all(g["failed"] == 0 for g in c.groups.values()), "groups": dict(c.groups),
            "comparisons": c.details, "failures": c.failures,
            "count": sum(g["count"] for g in c.groups.values())}


def make_report(source: WorkbookSource, result: ModelResult, targets: dict) -> dict:
    comparison = compare(result, targets)
    physical = physical_checks(result)
    preserved = sha256(source.path.read_bytes()).hexdigest() == source.sha256
    def scenario(s):
        return {"metrics": s.metrics, "monthly_bills": [asdict(m) for m in s.months],
                "cashflows_thb_year_0_to_25": s.cashflows_thb, "payback": asdict(s.payback),
                "baseline_irr": asdict(s.irr), "analytical_irr_diagnostic": asdict(s.analytical_irr)}
    return {
        "mode": result.mode, "passed": comparison["passed"] and all(x["passed"] for x in physical.values()) and preserved,
        "source": {"path": str(source.path), "sha256": source.sha256, "unchanged": preserved,
                   "timezone_basis": source.timezone_basis, "power_basis": source.power_basis,
                   "utc_offset_hours": source.utc_offset_hours,
                   "data_kind": "2019 load including flagged fills; modeled typical-day PV and dispatch; not live measurements",
                   "mapped_cells": {k: asdict(v) for k, v in source.mapped_cells.items()}},
        "inputs": asdict(result.inputs), "load_statistics": result.load_statistics,
        "no_pv_annual_bill_thb": fsum(m.bill_thb for m in result.no_pv_months),
        "scenarios": {name: scenario(s) for name, s in result.scenarios.items()},
        "battery_increment": scenario(result.battery_increment),
        "tolerances_absolute": TOLERANCES, "reconciliation": comparison, "physical_checks": physical,
        "limitations": [
            "Timezone UTC+07:00 and hourly-start interpretation are explicit assumptions, not encoded source metadata.",
            "Filled load is retained; PV repeats a monthly typical day without weather variation.",
            "Supplied tariff/price assumptions are unverified; holidays and 15-minute peaks are not modeled.",
            "135 modules retained despite 351 m2 footprint versus 350 m2 usable area.",
            "Battery starts at minimum energy and ends at 200 kWh without terminal credit in this supplied case.",
            "Baseline NPV/IRR omit year 25, matching Scenario_Results B:Z; table still includes AA/year25.",
            "IRR guess solver is a documented compatibility approximation, not a general Excel emulator; analytical roots are diagnostics.",
            "No external workbook, inactive solar fallback, dynamic sizing sweep, flexible loads, API or hardware integration.",
        ],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Independently reproduce and reconcile the supplied workbook baseline")
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK)
    parser.add_argument("--mode", choices=[BASELINE_MODE], default=BASELINE_MODE)
    parser.add_argument("--source-utc-offset-hours", type=float, default=7, help="Explicit assumed source offset, default +7; original local times retained")
    parser.add_argument("--output", type=Path, help="Optional JSON reconciliation artifact (must end .json)")
    args = parser.parse_args(argv)
    if args.output and (args.output.suffix.lower() != ".json" or args.output.resolve().is_relative_to(PROJECT_ROOT / "data/raw") or args.output.resolve().is_relative_to(PROJECT_ROOT / "reference")):
        parser.error("Output must be a .json file outside immutable data/raw and reference directories")
    try:
        source = import_workbook(args.workbook, utc_offset_hours=args.source_utc_offset_hours)
        result = run_model(source, mode=args.mode)
        # Engine has completed before any cached targets are read.
        report = make_report(source, result, read_targets(source.path))
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf8")
        print(f"{result.mode}: {'PASS' if report['passed'] else 'FAIL'}; {report['reconciliation']['count']:,} comparisons")
        for name, s in result.scenarios.items():
            rate = f"{s.irr.value:.9%}" if s.irr.value is not None else s.irr.status
            print(f"{name}: bill {s.metrics['bill_thb']:,.6f} THB; saving {s.metrics['saving_thb']:,.6f}; NPV {s.metrics['npv_thb']:,.6f}; IRR {rate}")
        for name, group in report["reconciliation"]["groups"].items():
            print(f"  {name}: {group['count']} checks, {group['failed']} failed, max difference {group['max_absolute_difference']:.3g}")
        for failure in report["reconciliation"]["failures"]:
            print(f"  MISMATCH {failure}")
        print(f"Physical checks: {'PASS' if all(v['passed'] for v in report['physical_checks'].values()) else 'FAIL'}; original workbook unchanged: {report['source']['unchanged']}")
        if args.output:
            print(f"Report: {args.output.resolve()}")
        return 0 if report["passed"] else 1
    except (SourceError, OSError, ValueError, KeyError, BadZipFile, InvalidFileException) as exc:
        print(f"Reconciliation failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
