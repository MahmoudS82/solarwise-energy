"""Source-controlled templates; no protected baseline or inferred source approval."""

from calendar import monthrange
import csv
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
from math import isclose
from pathlib import Path
from typing import Literal

from pydantic import Field

from .pv_assets import GroundAsset, ProductionDesign, ProductionImport, StrictModel, parse_production

DIRECTORY = Path(__file__).with_name("presets")


def definition(ident="S4"):
    if ident != "S4":
        raise ValueError("Unknown scenario preset")
    raw = (DIRECTORY / "S4.json").read_bytes()
    result = json.loads(raw)
    result["manifest_sha256"] = sha256(raw).hexdigest()
    return result


def representative_table():
    preset = definition()
    raw = (DIRECTORY / preset["production_table"]).read_bytes()
    if sha256(raw).hexdigest() != preset["table_sha256"]:
        raise ValueError("S4 production table hash changed; version the preset explicitly")
    rows = list(csv.reader(StringIO(raw.decode("utf-8"))))
    if rows[0] != ["hour_start"] + [str(m) for m in range(1, 13)] or len(rows) != 25:
        raise ValueError("S4 requires all 24 hours and 12 months")
    table = []
    for hour, row in enumerate(rows[1:]):
        if len(row) != 13 or row[0] != str(hour):
            raise ValueError("S4 representative hours must be unique, ordered interval starts")
        values = [Decimal(v) for v in row[1:]]
        if any(not v.is_finite() or v < 0 for v in values):
            raise ValueError("S4 plant energy must be finite nonnegative kWh")
        table.append(values)
    monthly = [sum(table[h][m-1] for h in range(24)) * monthrange(2019, m)[1] for m in range(1, 13)]
    if monthly != [Decimal(str(v)) for v in preset["expected_monthly_kwh"]] or sum(monthly) != Decimal(str(preset["expected_annual_kwh"])):
        raise ValueError("S4 monthly/annual plant input energy reconciliation failed")
    return preset, table


def catalog():
    preset, _ = representative_table()
    return [{"id": s, "name": s, "kind": "protected_baseline"} for s in ("S0", "S1", "S2", "S3")] + [
        {**preset, "kind": "source_controlled_preset", "parent_choices": ["S0", "S1", "S2", "S3"]}]


def ground_defaults():
    p, _ = representative_table()
    return GroundAsset(enabled=True, name=p["name"], sizing_mode="modules", capacity_kwp=p["capacity_kwp"],
                       module_count=p["module_count"], module_rating_kw=p["module_rating_kw"],
                       latitude=p["latitude"], longitude=p["longitude"], utc_offset_hours=7,
                       tilt_deg=p["tilt_deg"], loss_percent=p["source_reported_loss_percent"]).model_dump()


class PresetProductionConfirmation(StrictModel):
    design: ProductionDesign
    power_stage: Literal["ac_before_inverter_limit", "ac_after_inverter_limit"]
    reference_inverter_kw: float | None = Field(None, ge=0)
    confirm_source_applicability: Literal[True]
    losses_already_included: Literal[True]


def production_input(request: PresetProductionConfirmation, source):
    p, table = representative_table()
    if source.sha256 != p["workbook_sha256"] or len(source.hours) != 8760 or source.utc_offset_hours != 7:
        raise ValueError("S4 reconstruction requires its audited 2019 workbook and +07:00 building clock")
    for key in ("latitude", "longitude", "utc_offset_hours", "tilt_deg"):
        if not isclose(getattr(request.design, key), p[key], abs_tol=1e-8, rel_tol=0):
            raise ValueError(f"S4 source {key} differs; supply a matching new production source")
    lines = ["timestamp,power_kw_per_kwp,quality_flag"]
    for h in source.hours:
        if h.timestamp.year != 2019:
            raise ValueError("S4 requires the exact 2019 source year")
        # Absolute plant interval energy is already sized to 550 kWp in the
        # bundled table. Normalize once; never multiply it by 550 again here.
        value = table[h.timestamp.hour][h.timestamp.month-1] / Decimal("550")
        lines.append(f"{h.timestamp.isoformat()},{value},repeated_monthly_day_old_system_reconstruction")
    imported = ProductionImport(name=p["name"] + " - repeated monthly representative day", declaration="simulation",
                                reference=p["source_reference"], design=request.design,
                                power_stage=request.power_stage, reference_capacity_kwp=550,
                                reference_inverter_kw=request.reference_inverter_kw,
                                csv_text="\n".join(lines) + "\n")
    metadata, values, flags = parse_production(imported, source)
    metadata.update({"preset_id": "S4", "preset_version": p["version"], "preset_manifest_sha256": p["manifest_sha256"],
                     "profile_basis": p["profile_basis"], "provenance": p,
                     "basis_confirmation": {**request.model_dump(), "status": "user_confirmed_assumption_not_independently_verified"},
                     "input_profile_monthly_kwh": p["expected_monthly_kwh"], "input_profile_annual_kwh": p["expected_annual_kwh"]})
    return metadata, values, flags, imported.csv_text
