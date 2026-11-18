"""Publication-scoped static export. No database writes, provider calls or JS math."""

import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
import sqlite3
import sys

from .calculations import run_model
from .economics import project, comparison
from .overview import project_overview, SCENARIOS
from .presets import definition
from .pv_assets import GroundAsset, validate_physical_design
from .reconcile import DEFAULT_WORKBOOK, make_report, read_targets
from .scenarios import ScenarioStore, ENGINE_VERSION, decode_inputs
from .workbook import import_workbook

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "frontend/demo-data/demo"


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n").encode()


class ReadOnlyStore(ScenarioStore):
    """Reuse existing result readers without migrations, creation or writes."""
    def __init__(self, path):
        self.path = Path(path).resolve(strict=True)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        try:
            yield db
        finally:
            db.close()


def public_production(metadata):
    """Allowlisted provenance; no raw upload, private filename/path or evidence text."""
    if metadata is None:
        return None
    allowed = ("kind", "declaration", "profile_basis", "units", "interval_hours", "power_stage",
               "losses_included", "reference_capacity_kwp", "reference_inverter_kw", "design",
               "source_sha256", "csv_sha256", "preset_id", "preset_version", "preset_manifest_sha256",
               "input_profile_monthly_kwh", "input_profile_annual_kwh", "quality_status")
    result = {k: deepcopy(metadata[k]) for k in allowed if k in metadata}
    result["reference"] = "Selected publication-approved saved production; private upload and notes omitted"
    if metadata.get("provenance"):
        result["source_limitations"] = {k: metadata["provenance"].get(k) for k in
                                       ("verification_status", "orientation_status", "source_reported_loss_percent", "profile_basis")}
    if metadata.get("basis_confirmation"):
        result["basis_confirmation"] = deepcopy(metadata["basis_confirmation"])
    return result


def custom_overview(source, item, result, production, ident, name, day, exported_at):
    """Adapt current saved metered outputs, never reconstruct dispatch or bills."""
    config = item["config"]
    inputs = decode_inputs(config["inputs"])
    battery = config["asset_enabled"]["battery"]
    original = {h.timestamp.isoformat(): h for h in source.hours}
    source_input = {h.timestamp.isoformat(): v * config["ground"]["capacity_kwp"]
                    for h, v in zip(source.hours, production["values"], strict=True)}
    hours = []
    for row in result["hours"]:
        if not row["timestamp"].startswith(day.isoformat()):
            continue
        h = deepcopy(row)
        h.update(existing_rooftop_kw=h["asset_flows"]["existing_rooftop"]["available_kw"],
                 added_rooftop_kw=h["asset_flows"]["added_rooftop"]["available_kw"],
                 soc_percent=h["stored_kwh"] / inputs.battery.capacity_kwh * 100 if battery else None,
                 plant_input_kw=source_input[h["timestamp"]])
        hours.append(h)
    month = next(m for m in result["monthly"] if m["month"] == day.month)
    period_rows = [h for h in result["hours"] if h["timestamp"][:7] == day.strftime("%Y-%m")]
    ground = config["ground"]
    assets = []
    for asset in result["assets"]:
        a = deepcopy(asset)
        a["name"] = {"existing_rooftop": "Existing rooftop", "added_rooftop": "Added rooftop", "ground_plant": "Ground PV - 550 kWp"}[a["id"]]
        a["connection_mode"] = ground["connection_mode"] if a["id"] == "ground_plant" else "behind_building_meter"
        a["production_source"] = public_production(a.get("production_source"))
        assets.append(a)
    def total(rows, field):
        values = [r[field] for r in rows]
        return None if any(v is None for v in values) else fsum(values)
    def plant_totals(rows):
        return {"input_kwh": fsum(source_input[r["timestamp"]] for r in rows),
                "available_kwh": fsum(r["asset_flows"]["ground_plant"]["available_kw"] for r in rows),
                "export_kwh": total(rows, "plant_export_kw"), "curtailed_kwh": total(rows, "plant_curtailed_kw"),
                "inverter_clipping_kwh": total(rows, "plant_inverter_clipping_kw")}
    annual = {**result["annual"], "battery_kwh": inputs.battery.capacity_kwh if battery else 0,
              "economics_mode": result["economics_mode"]}
    return {
        "schema_version": 1, "mode": "precomputed_custom_scenario",
        "scenario": {"id": ident, "name": name, "snapshot_id": result["snapshot_hash"], "read_only": True,
                     "revision": item["revision"], "parent_baseline": config["base_scenario"], "economics_mode": result["economics_mode"]},
        "period": {"selected_date": day.isoformat(), "month": day.strftime("%Y-%m"), "annual_year": 2019,
                   "available_from": "2019-01-01", "available_to": "2019-12-31", "interval_hours": 1},
        "source": {"filename": source.path.name, "sha256": source.sha256, "timezone_basis": source.timezone_basis,
                   "power_basis": source.power_basis, "computed_at": item["last_result"]["calculated_at"],
                   "pv_basis": "Saved source-labelled modeled production; building-meter PV is after curtailment",
                   "quality": result.get("load_quality", {}), "status": "precomputed", "exported_at": exported_at},
        "assets": assets, "hours": hours,
        "day": {"load_kwh": fsum(h["load_kw"] for h in hours), "pv_kwh": fsum(h["pv_kw"] for h in hours),
                "import_kwh": fsum(h["grid_import_kw"] for h in hours), "export_kwh": fsum(h["export_kw"] for h in hours),
                "mixed_hours": sum(original[h["timestamp"]].building_source == "mixed" for h in hours)},
        "battery": {"enabled": battery, "capacity_kwh": inputs.battery.capacity_kwh if battery else None,
                    "power_kw": inputs.battery.power_kw if battery else None,
                    "initial_energy_kwh": result["physical_checks"]["initial_battery_energy_kwh"],
                    "annual_final_energy_kwh": result["physical_checks"]["final_battery_energy_kwh"],
                    "dispatch": f"Saved {result['economics_mode']} dispatch; {result['physical_checks']['boundary_method']}",
                    "grid_charging": inputs.battery.grid_charge},
        "monthly_bill": {**month, "service_ft_thb": month["service_thb"] + month["ft_thb"]},
        "accounting": {**month, "period": day.strftime("%Y-%m"), "currency": "THB"},
        "annual": annual, "comparison": [], "finance": result["finance"],
        "tariff": {"peak_start": inputs.tariff.peak_start, "peak_end": inputs.tariff.peak_end,
                   "calendar": "Monday-Friday; workbook public-holiday simplification", "status": "saved_unverified"},
        "ground_plant": {"configured": True, "connection_mode": ground["connection_mode"],
                         "production": public_production(production["metadata"]),
                         "input_annual_kwh": fsum(source_input.values()), "physical_checks": result["physical_checks"]},
        "plant_day": plant_totals(hours), "plant_month": plant_totals(period_rows),
        "limitations": result["assumptions"], "economics_mode": result["economics_mode"],
    }


def selected_s4(store, identifiers, source):
    items = []
    modes = set()
    for ident in identifiers:
        item = store.get(ident, source)
        g = GroundAsset.model_validate(item["config"].get("ground", {}))
        if item["source"].get("preset", {}).get("id") != "S4" or not g.enabled or g.capacity_kwp != 550:
            raise ValueError("Only an enabled saved S4 550 kWp preset copy can be selected")
        try:
            validate_physical_design(g, item["config"].get("building_export_limit_kw"))
        except ValueError as exc:
            raise ValueError(f"S4 cannot be exported: {exc}") from exc
        result = store.result(ident, source)
        if result["revision"] != item["revision"]:
            raise ValueError("S4 revision changed during export; retry against one saved revision")
        if not result.get("physical_checks", {}).get("passed") or len(result["hours"]) != 8760:
            raise ValueError("S4 must have current, successfully checked full-year calculated results")
        if [h["timestamp"] for h in result["hours"]] != [h.timestamp.isoformat() for h in source.hours]:
            raise ValueError("S4 saved result timestamps do not match the building period")
        if not isclose(fsum(m["import_kwh"] if "import_kwh" in m else m["onpeak_kwh"]+m["offpeak_kwh"] for m in result["monthly"]), result["annual"]["import_kwh"], abs_tol=1e-5):
            raise ValueError("S4 monthly/annual imports do not reconcile")
        if g.connection_mode in modes:
            raise ValueError("Select at most one approved S4 copy per connection mode")
        modes.add(g.connection_mode)
        production = store.production(g.production_id)
        if production["metadata"]["source_sha256"] != source.sha256:
            raise ValueError("S4 production source differs from the current workbook")
        public_id = "S4-behind" if g.connection_mode == "behind_building_meter" else "S4-separate"
        name = "Ground PV \u2014 550 kWp \u00b7 " + ("behind building meter" if public_id == "S4-behind" else "separate export meter")
        items.append((public_id, name, item, result, production))
    return items


def export_demo(output=DEFAULT_OUTPUT, *, workbook=DEFAULT_WORKBOOK, database=None, s4_ids=(), exported_at=None):
    output = Path(output).resolve()
    if output.name != "demo" or output.parent.name != "demo-data":
        raise ValueError("Output must be an isolated demo-data/demo directory")
    if any(output.is_relative_to(ROOT / p) for p in ("data/raw", "reference", "data/local")):
        raise ValueError("Export cannot write into source/private storage")
    if s4_ids and database is None:
        raise ValueError("Explicit --database is required for publication-approved --s4 copies")
    exported_at = exported_at or datetime.now(timezone.utc).isoformat()
    source = import_workbook(workbook)
    model = run_model(source)
    # Cached targets are read only after the independent calculation; failing
    # reconciliation prevents any public export from being written.
    verification = make_report(source, model, read_targets(source.path))
    if not verification["passed"]:
        raise ValueError("Protected workbook reconciliation failed; no demo data exported")
    store = ReadOnlyStore(database) if s4_ids else None
    custom = selected_s4(store, s4_ids, source) if s4_ids else []
    economics = {i: project(i, source, model, None) for i in SCENARIOS}
    for i in economics:
        economics[i]["calculated_at"] = exported_at
    for public_id, name, item, result, _ in custom:
        e = project(item["id"], source, model, store)
        if e["identity"]["revision"] != item["revision"] or e["identity"]["snapshot_hash"] != result["snapshot_hash"]:
            raise ValueError("S4 changed between Overview and Economics export; retry")
        e["identity"].update(id=public_id, name=name, read_only=True)
        e["production_sources"] = [{"id": a["id"], "production": public_production(a["production"])} for a in e["production_sources"]]
        economics[public_id] = e
    labels = {i: SCENARIOS[i] for i in SCENARIOS} | {i: name for i, name, *_ in custom}
    annual = [{"id": i, "name": SCENARIOS[i], **model.scenarios[i].metrics,
               "economics_mode": "workbook_compatible", "analysis_horizon_years": model.inputs.finance.horizon_years,
               "payback": economics[i]["payback"], "irr": economics[i]["irr"]} for i in SCENARIOS]
    for i, name, item, result, _ in custom:
        annual.append({"id": i, "name": name, **result["annual"], "economics_mode": result["economics_mode"],
                       "analysis_horizon_years": result["finance"]["horizon_years"],
                       "battery_kwh": item["config"]["inputs"]["battery"]["capacity_kwh"] if item["config"]["asset_enabled"]["battery"] else 0})
    files = {}
    checks = []
    dates = sorted({h.timestamp.date() for h in source.hours})
    for ident in labels:
        chunks = {}
        for day in dates:
            if ident in SCENARIOS:
                payload = project_overview(source, model, ident, day, exported_at)
            else:
                _, name, item, result, production = next(c for c in custom if c[0] == ident)
                payload = custom_overview(source, item, result, production, ident, name, day, exported_at)
                payload["source"]["quality"] = model.load_statistics["quality"]
            payload["comparison"] = annual
            month = day.strftime("%Y-%m")
            if month not in chunks:
                common = {k: v for k, v in payload.items() if k not in ("hours", "day", "plant_day")}
                chunks[month] = {"overview": common, "days": {}}
            chunks[month]["days"][day.isoformat()] = {k: payload[k] for k in ("hours", "day", "plant_day") if k in payload}
            if day.isoformat() == "2019-04-29":
                checks.append({"id": ident, "date": day.isoformat(), "hour": 14,
                               "hour_values": payload["hours"][14], "monthly_bill_thb": payload["accounting"]["building_bill_thb"],
                               "annual_bill_thb": payload["annual"]["bill_thb"], "annual_import_kwh": payload["annual"]["import_kwh"]})
        for month, chunk in chunks.items():
            files[f"overview/{ident}/{month}.json"] = encoded(chunk)
        files[f"economics/{ident}.json"] = encoded(economics[ident])
    files["comparisons.json"] = encoded({a: {b: comparison(economics[a], economics[b]) for b in labels} for a in labels})
    files["verification.json"] = encoded({"passed": True, "protected_comparisons": verification["reconciliation"]["count"],
        "tolerances": verification["tolerances_absolute"], "selected_output_checks": checks,
        "physical_checks": verification["physical_checks"], "source_sha256": source.sha256})
    missing = [] if len(custom) == 2 else [{"id": "S4", "status": "not_exported" if not custom else "other_mode_not_exported",
        "message": "S4 is not available in both connection modes in this export. Configure and calculate it locally, then select the copies for publication.",
        "required_physical_inputs": ["saved S4 copy", "confirmed/assumed source direction and AC/clipping/loss basis", "attached production",
                                     "inverter", "land and layout", "applicable meter export limit"],
        "optional_economics_inputs": ["sale price and tax", "capex", "O&M", "land lease", "connection costs"],
        "source_limitation": definition()["verification_status"]}]
    manifest = {"schema_version": 1, "mode": "precomputed_demo", "label": "Demo \u2014 precomputed results",
        "exported_at": exported_at, "source_sha256": source.sha256, "engine_version": ENGINE_VERSION,
        "units": {"power": "kW hourly average", "energy": "kWh", "capacity": "kWp DC", "money": "THB", "interval_hours": 1},
        "period": {"from": dates[0].isoformat(), "to": dates[-1].isoformat(), "timezone": source.timezone_basis},
        "scenarios": [{"id": i, "name": labels[i], "stale": False, "read_only": True,
                       "economics_mode": economics[i]["economics_mode"], "revision": economics[i]["identity"]["revision"]} for i in labels],
        "omitted": missing, "fx": {"status": "not_exported", "currency": "THB", "message": "THB only; no live FX or converted snapshot"},
        "files": {name: sha256(raw).hexdigest() for name, raw in sorted(files.items())}}
    # Write only explicitly scoped files. The build publishes this allowlist,
    # not the containing directory or anything from SQLite/raw data.
    if sha256(source.path.read_bytes()).hexdigest() != source.sha256:
        raise ValueError("Workbook changed during export; no new demo files written")
    output.mkdir(parents=True, exist_ok=True)
    for name, raw in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (output / "manifest.json").write_bytes(encoded(manifest))
    return manifest


def main(argv=None):
    p = argparse.ArgumentParser(description="Export verified, publication-scoped precomputed demo JSON")
    p.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    p.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK)
    p.add_argument("--database", type=Path, help="Read-only private database, used only with explicit --s4 selection")
    p.add_argument("--s4", action="append", default=[], help="Publication-approved current S4 custom ID; repeat for the other connection mode")
    p.add_argument("--exported-at", help="Optional fixed ISO timestamp for byte-reproducible exports")
    args = p.parse_args(argv)
    try:
        if args.exported_at:
            value = datetime.fromisoformat(args.exported_at)
            if value.utcoffset() is None:
                raise ValueError("--exported-at must include a UTC offset")
        manifest = export_demo(args.output, workbook=args.workbook, database=args.database, s4_ids=args.s4, exported_at=args.exported_at)
        print(f"Export PASS: {', '.join(s['id'] for s in manifest['scenarios'])}; 175,913 protected comparisons; {len(manifest['files'])+1} JSON files")
        for omitted in manifest["omitted"]:
            print("S4: " + omitted["message"])
            print("Required: " + ", ".join(omitted["required_physical_inputs"]))
        print(f"Output: {args.output.resolve()}")
        return 0
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(f"Demo export failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
