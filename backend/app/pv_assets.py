"""Asset design and immutable production boundary; no implicit source substitution."""

import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import StringIO
import json
from math import ceil, cos, isclose, isfinite, pi, sin
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from .pv_sizing import panel_capacity_kwp


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class GroundAsset(StrictModel):
    id: Literal["ground_plant"] = "ground_plant"
    enabled: bool = False
    name: str = "Ground-mounted plant"
    connection_mode: Literal["behind_building_meter", "separate_export_meter"] = "behind_building_meter"
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    utc_offset_hours: float | None = Field(None, ge=-12, le=14)
    tilt_deg: float | None = Field(None, ge=0, le=90)
    azimuth_deg: float | None = Field(None, ge=0, lt=360)
    orientation_convention: Literal["clockwise_from_north"] = "clockwise_from_north"
    capacity_kwp: float | None = Field(None, gt=0)
    sizing_mode: Literal["capacity", "modules"] = "capacity"
    module_count: int | None = Field(None, gt=0, strict=True)
    module_rating_kw: float | None = Field(None, gt=0)
    inverter_kw: float | None = Field(None, ge=0)
    loss_percent: float | None = Field(None, ge=0, lt=100)
    mountingplace: Literal["free", "building"] | None = None
    export_limit_kw: float | None = Field(None, ge=0)
    land_area_m2: float | None = Field(None, gt=0)
    usable_fraction: float | None = Field(None, gt=0, le=1)
    module_length_m: float | None = Field(None, gt=0)
    module_width_m: float | None = Field(None, gt=0)
    modules_per_row: int | None = Field(None, gt=0, strict=True)
    row_pitch_m: float | None = Field(None, gt=0)
    setback_m: float | None = Field(None, ge=0)
    access_area_m2: float | None = Field(None, ge=0)
    layout_method: Literal["rectangular_rows_conservative_last_row"] = "rectangular_rows_conservative_last_row"
    production_id: str | None = None
    capex_thb: float | None = Field(None, ge=0)
    annual_om_thb: float | None = Field(None, ge=0)
    annual_land_lease_thb: float | None = Field(None, ge=0)
    annual_connection_thb: float | None = Field(None, ge=0)
    sale_price_thb_kwh: float | None = Field(None, ge=0)
    sale_tax_fraction: float | None = Field(None, ge=0, le=1)
    sale_price_status: Literal["unverified", "hypothetical", "evidence_supplied"] = "unverified"
    sale_evidence: str = Field("", max_length=2000)
    eligibility_status: Literal["unverified", "evidence_supplied"] = "unverified"
    eligibility_evidence: str = Field("", max_length=2000)
    costs_status: Literal["unverified", "hypothetical", "evidence_supplied"] = "unverified"
    costs_evidence: str = Field("", max_length=2000)
    currency: Literal["THB"] = "THB"
    sale_price_basis: Literal["fixed_thb_per_exported_kwh_in_source_year_before_sales_tax"] = "fixed_thb_per_exported_kwh_in_source_year_before_sales_tax"
    disabled_cost_treatment: Literal["unbuilt_disabled_plant_excluded"] = "unbuilt_disabled_plant_excluded"

    @model_validator(mode="after")
    def evidence(self):
        for status, evidence in [(self.sale_price_status, self.sale_evidence),
                                 (self.eligibility_status, self.eligibility_evidence),
                                 (self.costs_status, self.costs_evidence)]:
            if status == "evidence_supplied" and not evidence.strip():
                raise ValueError("Evidence-supplied status requires an evidence reference; no approval is inferred")
        return self


    @model_validator(mode="after")
    def resolve_module_capacity(self):
        if self.sizing_mode == "modules":
            self.capacity_kwp = panel_capacity_kwp(self.module_count, self.module_rating_kw * 1000) if self.module_count is not None and self.module_rating_kw is not None else None
        return self


class ProductionDesign(StrictModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    utc_offset_hours: float = Field(ge=-12, le=14)
    tilt_deg: float = Field(ge=0, le=90)
    azimuth_deg: float = Field(ge=0, lt=360)


class RooftopSource(ProductionDesign):
    production_id: str
    capacity_kwp: float = Field(gt=0)
    inverter_kw: float = Field(ge=0)
    loss_percent: float = Field(ge=0, lt=100)
    mountingplace: Literal["free", "building"]


class ProductionImport(StrictModel):
    name: str = Field(min_length=1, max_length=150)
    kind: Literal["user_hourly_file"] = "user_hourly_file"
    declaration: Literal["simulation", "hypothetical", "user_declared_measurement_unverified"]
    reference: str = Field(min_length=1, max_length=2000)
    design: ProductionDesign
    power_stage: Literal["ac_before_inverter_limit", "ac_after_inverter_limit"]
    units: Literal["kW_per_kWp"] = "kW_per_kWp"
    losses_included: Literal[True] = True
    reference_capacity_kwp: float | None = Field(None, gt=0)
    reference_inverter_kw: float | None = Field(None, ge=0)
    csv_text: str = Field(max_length=2_000_000)

    @model_validator(mode="after")
    def clipped_basis(self):
        if self.power_stage == "ac_after_inverter_limit" and (self.reference_capacity_kwp is None or self.reference_inverter_kw is None):
            raise ValueError("Already-clipped imports require reference capacity and inverter power")
        return self


class HypotheticalProduction(StrictModel):
    design: ProductionDesign
    name: str = Field("Hypothetical daylight profile", min_length=1, max_length=150)
    peak_kw_per_kwp: float = Field(0.75, gt=0, le=1)


def validate_physical_design(ground: GroundAsset, building_export_limit_kw):
    required = ["latitude", "longitude", "utc_offset_hours", "tilt_deg", "azimuth_deg", "capacity_kwp",
                "module_count", "module_rating_kw", "inverter_kw", "land_area_m2", "usable_fraction",
                "module_length_m", "module_width_m", "modules_per_row", "row_pitch_m", "setback_m", "access_area_m2"]
    missing = [key for key in required if getattr(ground, key) is None]
    if missing:
        raise ValueError("Enabled plant physical inputs missing: " + ", ".join(missing))
    if not isclose(ground.capacity_kwp, ground.module_count * ground.module_rating_kw, rel_tol=0, abs_tol=1e-6):
        raise ValueError("Plant capacity must equal module_count × module_rating_kw; no silent rounding")
    if ground.row_pitch_m < ground.module_length_m * cos(ground.tilt_deg * pi / 180):
        raise ValueError("Row pitch is smaller than the projected module length")
    rows = ceil(ground.module_count / ground.modules_per_row)
    footprint = ((rows * ground.row_pitch_m + 2 * ground.setback_m)
                 * (min(ground.modules_per_row, ground.module_count) * ground.module_width_m + 2 * ground.setback_m)
                 + ground.access_area_m2)
    usable = ground.land_area_m2 * ground.usable_fraction
    if footprint > usable + 1e-6:
        raise ValueError(f"Ground layout needs {footprint:.3f} m2, exceeding {usable:.3f} m2 usable land; rooftop area is independent")
    limit = building_export_limit_kw if ground.connection_mode == "behind_building_meter" else ground.export_limit_kw
    if limit is None:
        raise ValueError("Enabled plant requires an explicit export power limit at its connection meter")
    return {"rows": rows, "footprint_m2": footprint, "usable_land_m2": usable,
            "module_surface_m2": ground.module_count * ground.module_length_m * ground.module_width_m,
            "method": ground.layout_method, "shading_model": "not_modelled; layout fit is not a shading guarantee"}


def parse_production(request: ProductionImport, source):
    reader = csv.DictReader(StringIO(request.csv_text.lstrip("\ufeff")))
    if reader.fieldnames != ["timestamp", "power_kw_per_kwp", "quality_flag"]:
        raise ValueError("CSV header must be timestamp,power_kw_per_kwp,quality_flag")
    expected = {h.timestamp.astimezone(timezone.utc): i for i, h in enumerate(source.hours)}
    values, flags = [None] * len(expected), [None] * len(expected)
    for row_number, row in enumerate(reader, 2):
        if None in row or any(row.get(k) is None for k in reader.fieldnames):
            raise ValueError(f"Malformed CSV row {row_number}")
        timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError(f"Row {row_number}: production timestamps need explicit UTC offsets")
        index = expected.get(timestamp.astimezone(timezone.utc))
        if index is None or values[index] is not None:
            raise ValueError(f"Row {row_number}: timestamp outside source intervals, duplicated, or not aligned")
        value = float(row["power_kw_per_kwp"])
        flag = row["quality_flag"].strip()
        if not isfinite(value) or value < 0 or not flag or len(flag) > 100:
            raise ValueError(f"Row {row_number}: finite nonnegative average power and a quality flag are required")
        values[index], flags[index] = value, flag
    if any(v is None for v in values):
        raise ValueError("Production file must cover every one of the 8,760 source hours; gaps are not filled")
    metadata = request.model_dump(exclude={"csv_text"})
    metadata.update({"source_sha256": source.sha256, "csv_sha256": sha256(request.csv_text.encode()).hexdigest(),
                     "period_start": source.hours[0].timestamp.isoformat(), "period_end": source.hours[-1].timestamp.isoformat(),
                     "interval_hours": 1, "quality_status": "user_supplied_not_independently_verified"})
    return metadata, values, flags


def hypothetical_production(request: HypotheticalProduction, source):
    offset = timezone(timedelta(hours=request.design.utc_offset_hours))
    values = []
    for h in source.hours:
        local = h.timestamp.astimezone(offset)
        # Deliberate synthetic curve: not a solar-position, irradiance or weather model.
        daylight = max(0, sin(pi * (local.hour + local.minute / 60 + .5 - 6) / 12))
        values.append(daylight * request.peak_kw_per_kwp)
    metadata = {"name": request.name, "kind": "hypothetical", "declaration": "hypothetical",
                "reference": "synthetic daylight sine wave, 06:00–18:00 local; no weather, tilt or orientation yield model",
                "design": request.design.model_dump(), "units": "kW_per_kWp", "power_stage": "ac_before_inverter_limit",
                "losses_included": True, "source_sha256": source.sha256, "interval_hours": 1,
                "peak_kw_per_kwp": request.peak_kw_per_kwp,
                "period_start": source.hours[0].timestamp.isoformat(), "period_end": source.hours[-1].timestamp.isoformat()}
    return metadata, values, ["hypothetical"] * len(values)


def ground_power(ground: GroundAsset, production, source):
    meta = production["metadata"]
    if meta.get("preset_id") == "S4":
        if not isclose(ground.capacity_kwp, meta["reference_capacity_kwp"], rel_tol=0, abs_tol=1e-8):
            raise ValueError("S4 is an absolute 550 kWp plant profile; resizing requires a new matching source, not another scaling")
        if ground.loss_percent != meta["provenance"]["source_reported_loss_percent"]:
            raise ValueError("S4 reported losses differ from source provenance; no second loss multiplier is applied")
    if meta["source_sha256"] != source.sha256:
        raise ValueError("Production source is aligned to a different load-source revision")
    if len(production["values"]) != len(source.hours) or meta["period_start"] != source.hours[0].timestamp.isoformat() or meta["period_end"] != source.hours[-1].timestamp.isoformat():
        raise ValueError("Production must cover the exact building-source period; no weather-year remapping")
    for field, value in meta["design"].items():
        actual = getattr(ground, field, None)
        matches = actual == value if isinstance(value, str) else actual is not None and isclose(value, actual, rel_tol=0, abs_tol=1e-8)
        if not matches:
            raise ValueError(f"Production {field} differs from plant design. Import/generate a matching profile; no silent reuse.")
    before = [value * ground.capacity_kwp for value in production["values"]]
    if not all(isfinite(value) for value in before):
        raise ValueError("Scaled plant production must remain finite")
    if meta["power_stage"] == "ac_after_inverter_limit":
        if not isclose(ground.capacity_kwp, meta["reference_capacity_kwp"]) or not isclose(ground.inverter_kw, meta["reference_inverter_kw"]):
            raise ValueError("Already-clipped profile capacity/inverter must match its reference design")
        if max(before) > ground.inverter_kw + 1e-6:
            raise ValueError("Already-clipped profile exceeds its declared inverter power")
        return before, [None] * len(before)  # Source clipping amount cannot be recovered.
    available = [min(v, ground.inverter_kw) for v in before]
    return available, [a-b for a, b in zip(before, available, strict=True)]
