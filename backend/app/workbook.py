"""Explicit, read-only source mappings; no engine output sheets are imported here."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from math import isclose, isfinite, sqrt
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.datetime import CALENDAR_WINDOWS_1900


class SourceError(ValueError):
    """A source is missing, incompatible, or unsupported; never silently fill it."""


@dataclass(frozen=True)
class SourceCell:
    reference: str
    raw_value: object
    unit: str


@dataclass(frozen=True)
class LoadHour:
    source_row: int
    source_wall_time: datetime
    timestamp: datetime
    building_kw: float
    floor_kw: tuple[float, ...]
    floor_sources: tuple[str, ...]

    @property
    def building_source(self) -> str:
        # Hourly_Load F is a derived formula, not a new measurement label.
        return "all_orig" if all(s == "orig2019" for s in self.floor_sources) else "mixed"


@dataclass(frozen=True)
class PVInputs:
    existing_kwp: float
    roof_m2: float
    usable_m2: float
    module_m2: float
    module_kw: float
    new_profile_switch: int
    added_kwp_override: float | None = None

    @property
    def panel_count(self) -> int:
        # Excel ROUND(x,0) for positive areas, explicitly not floor division.
        from decimal import Decimal, ROUND_HALF_UP
        ratio = Decimal(str(self.usable_m2)) / Decimal(str(self.module_m2))
        return int(ratio.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @property
    def added_kwp(self) -> float:
        if self.added_kwp_override is not None:
            return self.added_kwp_override
        return self.panel_count * self.module_kw


@dataclass(frozen=True)
class Tariff:
    demand_thb_kw: float
    onpeak_thb_kwh: float
    offpeak_thb_kwh: float
    service_thb: float
    ft_thb_kwh: float
    vat: float
    peak_start: int
    peak_end: int
    export_thb_kwh: float


@dataclass(frozen=True)
class Battery:
    capacity_kwh: float
    power_kw: float
    roundtrip_efficiency: float
    depth_of_discharge: float
    discharge_threshold_kw: float
    grid_charge: bool
    target_fraction: float

    @property
    def efficiency(self) -> float:
        return sqrt(self.roundtrip_efficiency)

    @property
    def minimum_kwh(self) -> float:
        return self.capacity_kwh * (1 - self.depth_of_discharge)

    @property
    def target_kwh(self) -> float:
        return self.minimum_kwh + self.target_fraction * (self.capacity_kwh - self.minimum_kwh)


@dataclass(frozen=True)
class Finance:
    pv_cost_thb_kwp: float
    pv_om_thb_kwp: float
    battery_cost_thb_kwh: float
    battery_om_fraction: float
    battery_life_years: int
    replacement_fraction: float
    discount_rate: float
    escalation: float
    degradation: float
    horizon_years: int


@dataclass(frozen=True)
class ModelInputs:
    pv: PVInputs
    tariff: Tariff
    battery: Battery
    finance: Finance
    transformer_kva: float
    power_factor: float
    connected_kw: float
    floor_area_m2: float


@dataclass(frozen=True)
class WorkbookSource:
    path: Path
    sha256: str
    hours: tuple[LoadHour, ...]
    # Tables retain their original Wh/kWp per one-hour interval, hour-major.
    existing_profile_wh: tuple[tuple[float, ...], ...]
    new_profile_wh: tuple[tuple[float, ...], ...]
    inputs: ModelInputs
    mapped_cells: dict[str, SourceCell]
    utc_offset_hours: float
    timezone_basis: str = "User-visible assumption: source wall time interpreted as fixed UTC+07:00 (Bangkok in 2019); no timezone encoded in XLSX."
    power_basis: str = "Hourly-average kW as described by workbook; not instantaneous telemetry."


# field -> (worksheet, cell, unit); derived cells are resolved below, never cached.
INPUT_MAP = {
    "existing_kwp": ("T1_Inputs", "B3", "kWp"),
    "transformer_kva": ("T1_Inputs", "B8", "kVA"),
    "power_factor": ("T1_Inputs", "B9", "fraction"),
    "connected_kw": ("T1_Inputs", "B10", "kW"),
    "floor_area_m2": ("T1_Inputs", "B11", "m2"),
    **{field: ("T1_Inputs", f"B{row}", unit) for field, row, unit in [
        ("demand_thb_kw", 14, "THB/kW/month"), ("onpeak_thb_kwh", 15, "THB/kWh"),
        ("offpeak_thb_kwh", 16, "THB/kWh"), ("service_thb", 17, "THB/month"),
        ("ft_thb_kwh", 18, "THB/kWh"), ("vat", 19, "fraction"),
        ("peak_start", 20, "hour"), ("peak_end", 21, "hour"),
    ]},
    **{field: ("Strategy_Inputs", f"B{row}", unit) for field, row, unit in [
        ("pv_cost_thb_kwp", 7, "THB/kWp"), ("pv_om_thb_kwp", 8, "THB/kWp/year"),
        ("capacity_kwh", 10, "kWh"), ("power_kw", 11, "kW"),
        ("roundtrip_efficiency", 12, "fraction"), ("depth_of_discharge", 13, "fraction"),
        ("battery_cost_thb_kwh", 14, "THB/kWh"), ("battery_om_fraction", 15, "fraction/year"),
        ("battery_life_years", 16, "year"), ("replacement_fraction", 17, "fraction"),
        ("discharge_threshold_kw", 19, "kW"), ("grid_charge", 20, "boolean 0/1"),
        ("target_fraction", 21, "fraction"), ("export_thb_kwh", 22, "THB/kWh"),
        ("discount_rate", 24, "fraction/year"), ("escalation", 25, "fraction/year"),
        ("degradation", 26, "fraction/year"), ("horizon_years", 27, "year"),
    ]},
    **{field: ("PV_From_SheetFinal", f"B{row}", unit) for field, row, unit in [
        ("roof_m2", 5, "m2"), ("usable_m2", 6, "m2"), ("module_m2", 7, "m2"),
        ("module_kw", 8, "kW/module"), ("new_profile_switch", 12, "switch 1/2"),
        ("profile_source_switch", 13, "switch 0/1"),
    ]},
}


def number(value: object, reference: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise SourceError(f"{reference}: expected a finite literal number, got {value!r}")
    return float(value)


def validate_inputs(i: ModelInputs) -> None:
    # Also called for programmatic overrides, before any calculation.
    for group in (i.pv, i.tariff, i.battery, i.finance):
        for name, value in vars(group).items():
            if value is not None and not isfinite(value):
                raise SourceError(f"{name}: must be finite")
    p, t, b, f = i.pv, i.tariff, i.battery, i.finance
    if min(p.roof_m2, p.module_m2) <= 0 or min(p.usable_m2, p.existing_kwp, p.added_kwp, p.module_kw) < 0:
        raise SourceError("PV area/capacity inputs outside supported range")
    if p.new_profile_switch not in (1, 2):
        raise SourceError("Only Sheet_final profile switches 1 and 2 are supported")
    if not (0 <= t.peak_start < t.peak_end <= 24) or any(x != int(x) for x in (t.peak_start, t.peak_end)):
        raise SourceError("TOU hours must be integer boundaries within one day")
    if min(t.demand_thb_kw, t.onpeak_thb_kwh, t.offpeak_thb_kwh, t.service_thb, t.export_thb_kwh, t.vat) < 0:
        raise SourceError("Negative base tariff/export/VAT is unsupported")
    if b.capacity_kwh < 0 or b.power_kw < 0 or not 0 < b.roundtrip_efficiency <= 1:
        raise SourceError("Battery capacity/power/efficiency outside supported range")
    if not 0 < b.depth_of_discharge <= 1 or not 0 <= b.target_fraction <= 1 or b.discharge_threshold_kw < 0:
        raise SourceError("Invalid battery usable range/target/discharge threshold")
    if b.grid_charge not in (True, False):
        raise SourceError("Grid charge must be boolean")
    if f.horizon_years != int(f.horizon_years) or not 1 <= f.horizon_years <= 25:
        raise SourceError("Workbook baseline horizon must be an integer in 1..25")
    if f.battery_life_years != int(f.battery_life_years) or f.battery_life_years < 1:
        raise SourceError("Battery life must be a positive integer")
    if f.discount_rate <= -1 or f.escalation <= -1 or not 0 <= f.degradation <= 1:
        raise SourceError("Invalid financial rate")
    if min(f.pv_cost_thb_kwp, f.pv_om_thb_kwp, f.battery_cost_thb_kwh, f.battery_om_fraction, f.replacement_fraction) < 0:
        raise SourceError("Negative equipment cost/O&M/replacement is unsupported")
    if min(i.transformer_kva, i.power_factor, i.connected_kw, i.floor_area_m2) <= 0:
        raise SourceError("Load factor assumptions must be positive")


def import_workbook(path: Path, *, utc_offset_hours: float = 7) -> WorkbookSource:
    """Import source literals and known formula links, never cached engine results.

    Only the active Sheet_final route is supported. Other routes fail explicitly.
    Local times remain available unchanged alongside offset-aware timestamps.
    """
    path = Path(path).resolve()
    digest = sha256(path.read_bytes()).hexdigest()
    offset = timezone(timedelta(hours=utc_offset_hours))
    book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        if book.epoch != CALENDAR_WINDOWS_1900:
            raise SourceError("Expected the supplied workbook's 1900 date system")
        sheets = {}
        for name in ("T1_Inputs", "Strategy_Inputs", "PV_From_SheetFinal"):
            if name not in book.sheetnames:
                raise SourceError(f"Missing required worksheet {name}")
            sheets[name] = {c.coordinate: c.value for row in book[name].iter_rows() for c in row if c.value is not None}
        mapped = {}
        values = {}
        for field, (sheet, cell, unit) in INPUT_MAP.items():
            raw = sheets[sheet].get(cell)
            mapped[field] = SourceCell(f"{sheet}!{cell}", raw, unit)
            values[field] = number(raw, f"{sheet}!{cell}")
        for field in ("peak_start", "peak_end", "battery_life_years", "horizon_years", "new_profile_switch", "profile_source_switch"):
            if values[field] != int(values[field]):
                raise SourceError(f"{field} must be an integer")
            values[field] = int(values[field])
        if values["profile_source_switch"] != 1:
            raise SourceError("PV_From_SheetFinal!B13: only active Sheet_final profiles are implemented; no fallback substitution")
        if values["grid_charge"] not in (0, 1):
            raise SourceError("Strategy_Inputs!B20 must be 0 or 1")
        values["grid_charge"] = bool(values["grid_charge"])

        # Resolve just the audited dependency graph. Reject unexpected formulas.
        expected = {
            ("Strategy_Inputs", "B5"): "=T1_Inputs!B3",
            ("PV_From_SheetFinal", "B9"): "=ROUND(B6/B7,0)",
            ("PV_From_SheetFinal", "B10"): "=B9*B8",
        }
        for (sheet, cell), formula in expected.items():
            raw = sheets[sheet].get(cell)
            mapped[f"derived_{sheet}_{cell}"] = SourceCell(f"{sheet}!{cell}", raw, "derived; recalculated")
            if raw != formula:
                raise SourceError(f"{sheet}!{cell}: unsupported edit; expected {formula}")
        added = sheets["Strategy_Inputs"].get("B6")
        mapped["added_pv"] = SourceCell("Strategy_Inputs!B6", added, "kWp; formula or explicit override")
        override = None if added == "=PV_From_SheetFinal!B10" else number(added, "Strategy_Inputs!B6")

        def group(cls):
            return cls(**{name: values[name] for name in cls.__dataclass_fields__})

        pv = PVInputs(**{k: values[k] for k in PVInputs.__dataclass_fields__ if k != "added_kwp_override"}, added_kwp_override=override)
        inputs = ModelInputs(pv, group(Tariff), group(Battery), group(Finance), **{
            k: values[k] for k in ("transformer_kva", "power_factor", "connected_kw", "floor_area_m2")
        })
        validate_inputs(inputs)
        tables = []
        for start in (17, 48):
            table = []
            for r in range(start, start + 24):
                row = []
                for col in range(2, 14):
                    cell = f"{chr(64 + col)}{r}"
                    raw = sheets["PV_From_SheetFinal"].get(cell)
                    val = number(raw, f"PV_From_SheetFinal!{cell}")
                    if val < 0:
                        raise SourceError(f"Negative PV production at {cell}")
                    mapped[f"pv_{cell}"] = SourceCell(f"PV_From_SheetFinal!{cell}", raw, "Wh/kWp per hour")
                    row.append(val)
                table.append(tuple(row))
            tables.append(tuple(table))

        if "Hourly_Load" not in book.sheetnames:
            raise SourceError("Missing required worksheet Hourly_Load")
        rows = book["Hourly_Load"].iter_rows(min_col=1, max_col=20, values_only=True)
        expected_headers = ["Datetime", "Date", "Hour", "Month", "Building_Total_kW", "Building_Source"]
        for floor in range(1, 8):
            expected_headers.extend((f"Floor{floor}_Total_kW", f"Floor{floor}_Source"))
        if list(next(rows, ())) != expected_headers:
            raise SourceError("Hourly_Load column layout has changed")
        hours = []
        for r, row in enumerate(rows, start=2):
            wall = row[0]
            if not isinstance(wall, datetime) or wall.tzinfo is not None:
                raise SourceError(f"Hourly_Load!A{r}: expected a timezone-free Excel datetime")
            if wall.minute or wall.second or wall.microsecond:
                raise SourceError(f"Hourly_Load!A{r}: expected exact hour boundary")
            if hours and wall - hours[-1].source_wall_time != timedelta(hours=1):
                raise SourceError(f"Hourly_Load!A{r}: gap, duplicate, or out-of-order timestamp")
            total = number(row[4], f"Hourly_Load!E{r}")
            floors = tuple(number(row[c], f"Hourly_Load!{chr(65+c)}{r}") for c in range(6, 20, 2))
            labels = tuple(row[c] for c in range(7, 20, 2))
            if any(s not in {"orig2019", "interp", "pattern", "from2018"} for s in labels):
                raise SourceError(f"Hourly_Load row {r}: unknown or missing quality label")
            if min(total, *floors) < 0 or not isclose(sum(floors), total, abs_tol=1e-8, rel_tol=0):
                raise SourceError(f"Hourly_Load row {r}: negative load or inconsistent floor totals")
            hours.append(LoadHour(r, wall, wall.replace(tzinfo=offset), total, floors, labels))
        if len(hours) != 8760 or hours[0].source_wall_time != datetime(2019, 1, 1) or hours[-1].source_wall_time != datetime(2019, 12, 31, 23):
            raise SourceError("Workbook baseline requires all 8,760 hours of 2019; no gap filling is performed")
        return WorkbookSource(path, digest, tuple(hours), tables[0], tables[1], inputs, mapped, utc_offset_hours,
                              f"Assumed fixed UTC offset {utc_offset_hours:+g} hours; XLSX has no timezone. Original wall times retained.")
    finally:
        book.close()
