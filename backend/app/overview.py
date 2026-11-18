"""Shared read-only Overview projection; API and demo exporter use identical figures."""

from dataclasses import asdict
from datetime import date as Date
from hashlib import sha256
import json
from math import fsum
from fastapi import HTTPException
from .calculations import BASELINE_MODE

SCENARIOS = {
    "S0": "Existing rooftop PV",
    "S1": "Existing + added rooftop PV",
    "S2": "Expanded rooftop PV + battery",
    "S3": "Existing rooftop PV + battery",
}


def project_overview(source, model, scenario, selected_date, computed_at):
    selected_date = selected_date or Date.fromisoformat(model.load_statistics["annual"]["peak_time"][:10])
    indexes = [j for j, h in enumerate(source.hours) if h.timestamp.date() == selected_date]
    if not indexes:
        raise HTTPException(404, {"code": "no_data_for_date", "message": "No workbook data for this date. Available period: 2019-01-01 through 2019-12-31."})
    result = model.scenarios[scenario]
    month = next(m for m in result.months if m.month == selected_date.month)
    baseline_month = next(m for m in model.scenarios["S0"].months if m.month == selected_date.month)
    has_added = scenario in ("S1", "S2")
    has_battery = scenario in ("S2", "S3")
    hours = []
    for index in indexes:
        h, original = result.hours[index], source.hours[index]
        hours.append({
            **asdict(h), "timestamp": h.timestamp.isoformat(),
            "existing_rooftop_kw": model.pv_existing_kw[index],
            "added_rooftop_kw": model.pv_new_kw[index] if has_added else 0,
            "soc_percent": h.stored_kwh / model.inputs.battery.capacity_kwh * 100 if has_battery and model.inputs.battery.capacity_kwh else None,
            "building_source": original.building_source,
            "floor_sources": original.floor_sources,
        })
    assets = []
    for asset_id, name, capacity, enabled, table in [
        ("existing_rooftop", "Existing rooftop", model.inputs.pv.existing_kwp, True, "B17:M40"),
        ("added_rooftop", "Added rooftop", model.inputs.pv.added_kwp, has_added, "B48:M71" if model.inputs.pv.new_profile_switch == 1 else "B17:M40"),
    ]:
        assets.append({
            "id": asset_id, "name": name, "mounting": "rooftop", "capacity_kwp": capacity,
            "enabled": enabled, "location": {"label": "Chamchuri 5, Bangkok", "latitude": 13.74, "longitude": 100.53, "verification_status": "approximate_workbook_location"},
            "tilt_deg": None, "orientation_deg": None,
            "design_status": "active_profile_design_metadata_unverified",
            "production_source": {"kind": "monthly_typical_day_simulation", "reference": f"PV_From_SheetFinal!{table}"},
            "connection_mode": "behind_building_meter", "meter_id": "building",
            "connection_eligibility_status": "unverified_simulation_assumption",
            "inverter_kw": None,
            "costs": {"currency": "THB", "status": "incremental_costs_only; existing costs excluded from baseline", "new_capex_thb": model.inputs.pv.added_kwp * model.inputs.finance.pv_cost_thb_kwp if asset_id == "added_rooftop" and enabled else None},
        })
    snapshot = {"schema_version": 1, "mode": BASELINE_MODE, "scenario_id": scenario,
                "inputs": asdict(model.inputs), "enabled_assets": [a["id"] for a in assets if a["enabled"]],
                "battery_enabled": has_battery, "meter_id": "building",
                "connection_mode": "behind_building_meter", "ground_plant": None}
    snapshot_id = sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    monthly_gross = month.demand_thb + month.energy_thb + month.service_thb + month.ft_thb + month.vat_thb
    return {
        "schema_version": 1, "mode": BASELINE_MODE,
        "scenario": {"id": scenario, "name": SCENARIOS[scenario], "snapshot_id": snapshot_id, "read_only": True, "assumptions": snapshot},
        "period": {"selected_date": selected_date.isoformat(), "month": f"{selected_date.year}-{selected_date.month:02d}", "annual_year": 2019,
                   "available_from": "2019-01-01", "available_to": "2019-12-31", "interval_hours": 1},
        "source": {"filename": source.path.name, "sha256": source.sha256, "timezone_basis": source.timezone_basis,
                   "power_basis": source.power_basis, "kind": "historical_simulation", "computed_at": computed_at,
                   "pv_basis": "Sheet_final monthly typical-day estimates; no measured PV production",
                   "quality": model.load_statistics["quality"], "status": "ready"},
        "assets": assets,
        "ground_plant": {"status": "not_configured_in_protected_baseline", "configured": False},
        "hours": hours,
        "day": {"load_kwh": fsum(h["load_kw"] for h in hours), "pv_kwh": fsum(h["pv_kw"] for h in hours),
                "import_kwh": fsum(h["grid_import_kw"] for h in hours), "export_kwh": fsum(h["export_kw"] for h in hours),
                "mixed_hours": sum(h["building_source"] == "mixed" for h in hours)},
        "battery": {"enabled": has_battery, "capacity_kwh": model.inputs.battery.capacity_kwh if has_battery else None,
                    "power_kw": model.inputs.battery.power_kw if has_battery else None,
                    "initial_energy_kwh": model.inputs.battery.minimum_kwh if has_battery else None,
                    "annual_final_energy_kwh": result.hours[-1].stored_kwh,
                    "dispatch": f"On-peak discharge above {model.inputs.battery.discharge_threshold_kw:g} kW; off-peak grid charging {'enabled' if model.inputs.battery.grid_charge else 'disabled'}",
                    "grid_charging": model.inputs.battery.grid_charge},
        "monthly_bill": {**asdict(month), "service_ft_thb": month.service_thb + month.ft_thb},
        "accounting": {"currency": "THB", "period": f"{selected_date.year}-{selected_date.month:02d}",
                       "building_import_charges_thb": monthly_gross, "building_export_credit_thb": month.export_revenue_thb,
                       "building_bill_thb": month.bill_thb, "plant_sales_revenue_thb": None,
                       "plant_operating_costs_thb": None, "combined_net_energy_expenditure_thb": month.bill_thb,
                       "plant_status": "not_configured; combined expenditure is the building bill only"},
        "annual": {**result.metrics, "payback": asdict(result.payback), "irr": asdict(result.irr), "analytical_irr": asdict(result.analytical_irr)},
        "finance": {"horizon_years": model.inputs.finance.horizon_years, "discount_rate": model.inputs.finance.discount_rate},
        "comparison": [{"id": key, "name": SCENARIOS[key], **s.metrics, "payback": asdict(s.payback), "irr": asdict(s.irr)} for key, s in model.scenarios.items()],
        "monthly_comparison": {"baseline_bill_thb": baseline_month.bill_thb, "selected_bill_thb": month.bill_thb,
                               "baseline_peak_kw": baseline_month.peak_kw, "selected_peak_kw": month.peak_kw},
        "tariff": {"peak_start": model.inputs.tariff.peak_start, "peak_end": model.inputs.tariff.peak_end,
                   "calendar": "Monday–Friday; public holidays treated as weekdays", "status": "supplied_unverified"},
        "limitations": ["Hourly demand approximates 15-minute billing peaks; supplied tariff and equipment costs are unverified.",
                        "PV repeats a typical day per month; filled load retains its quality flags.",
                        "Battery initial/final stored energy differs; no terminal energy credit is applied.",
                        "Rooftop panel rounding and year-25 finance omission are retained in baseline mode."],
    }
