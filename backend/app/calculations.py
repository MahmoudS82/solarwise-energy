"""Independent hourly-average energy model. No workbook or cache access here."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from math import fsum, isfinite

import numpy as np

from .workbook import Battery, Finance, LoadHour, ModelInputs, Tariff, WorkbookSource, validate_inputs


BASELINE_MODE = "workbook_baseline"
INTERVAL_HOURS = 1.0


@dataclass(frozen=True)
class FinancialMetric:
    value: float | None
    status: str
    candidates: tuple[float, ...] = ()


@dataclass(frozen=True)
class DispatchHour:
    timestamp: datetime
    load_kw: float
    pv_kw: float
    onpeak: bool
    charge_kw: float
    discharge_kw: float
    stored_kwh: float | None  # End of interval; not SOC percent.
    grid_import_kw: float
    export_kw: float


@dataclass(frozen=True)
class MonthlyBill:
    month: int
    onpeak_kwh: float
    offpeak_kwh: float
    peak_kw: float
    export_kwh: float
    demand_thb: float
    energy_thb: float
    service_thb: float
    ft_thb: float
    vat_thb: float
    export_revenue_thb: float
    bill_thb: float


@dataclass(frozen=True)
class ScenarioResult:
    name: str
    hours: tuple[DispatchHour, ...]
    months: tuple[MonthlyBill, ...]
    metrics: dict[str, float]
    # Always year 0..25, preserving the worksheet's cash-flow table shape.
    cashflows_thb: tuple[float, ...]
    payback: FinancialMetric
    irr: FinancialMetric
    analytical_irr: FinancialMetric


@dataclass(frozen=True)
class ModelResult:
    mode: str
    inputs: ModelInputs
    load_statistics: dict
    pv_existing_kw: tuple[float, ...]
    pv_new_kw: tuple[float, ...]
    no_pv_months: tuple[MonthlyBill, ...]
    scenarios: dict[str, ScenarioResult]
    battery_increment: ScenarioResult


def onpeak(timestamp: datetime, tariff: Tariff) -> bool:
    # Source wall-time weekday/hour, no holiday corrections in baseline mode.
    return timestamp.weekday() < 5 and tariff.peak_start <= timestamp.hour < tariff.peak_end


def load_statistics(hours: tuple[LoadHour, ...], inputs: ModelInputs) -> dict:
    if not hours:
        raise ValueError("Cannot aggregate empty load data")

    def summary(rows):
        energy = fsum(h.building_kw * INTERVAL_HOURS for h in rows)
        peak = max(rows, key=lambda h: h.building_kw)
        duration = len(rows) * INTERVAL_HOURS
        return {
            "hours": duration, "energy_kwh": energy, "average_kw": energy / duration,
            "peak_kw": peak.building_kw, "peak_time": peak.timestamp.isoformat(),
            "minimum_kw": min(h.building_kw for h in rows),
            "load_factor": energy / duration / peak.building_kw if peak.building_kw else None,
            "floor_energy_kwh": [fsum(h.floor_kw[f] * INTERVAL_HOURS for h in rows) for f in range(7)],
            "floor_peak_kw": [max(h.floor_kw[f] for h in rows) for f in range(7)],
        }

    annual = summary(hours)
    rated = inputs.transformer_kva * inputs.power_factor
    annual.update({
        "diversity_factor": sum(annual["floor_peak_kw"]) / annual["peak_kw"] if annual["peak_kw"] else None,
        "transformer_capacity_factor": annual["average_kw"] / rated,
        "reserve_factor": rated / annual["peak_kw"] if annual["peak_kw"] else None,
        "utilization_factor": annual["peak_kw"] / rated,
        "demand_factor": annual["peak_kw"] / inputs.connected_kw,
    })
    building_counts = dict(Counter(h.building_source for h in hours))
    floor_counts = [dict(Counter(h.floor_sources[f] for h in hours)) for f in range(7)]
    filled = fsum(h.floor_kw[f] * INTERVAL_HOURS for h in hours for f in range(7) if h.floor_sources[f] != "orig2019")
    return {
        "annual": annual,
        "monthly": {str(m): summary(tuple(h for h in hours if h.timestamp.month == m)) for m in sorted({h.timestamp.month for h in hours})},
        "quality": {
            "building_hours": building_counts, "floor_hours": floor_counts,
            "filled_floor_energy_kwh": filled,
            "filled_floor_energy_share": filled / annual["energy_kwh"] if annual["energy_kwh"] else None,
            "mixed_hour_energy_kwh": fsum(h.building_kw for h in hours if h.building_source == "mixed") * INTERVAL_HOURS,
        },
    }


def reconstruct_pv(source: WorkbookSource, inputs: ModelInputs) -> tuple[tuple[float, ...], tuple[float, ...]]:
    existing, new = [], []
    new_table = source.new_profile_wh if inputs.pv.new_profile_switch == 1 else source.existing_profile_wh
    for h in source.hours:
        hour, month = h.timestamp.hour, h.timestamp.month - 1
        # One-hour Wh/kWp -> hourly-average kW/kWp; do not add losses again.
        existing.append(source.existing_profile_wh[hour][month] / 1000 / INTERVAL_HOURS * inputs.pv.existing_kwp)
        new.append(new_table[hour][month] / 1000 / INTERVAL_HOURS * inputs.pv.added_kwp)
    return tuple(existing), tuple(new)


def dispatch(hours: tuple[LoadHour, ...], pv_kw: tuple[float, ...], tariff: Tariff, battery: Battery | None) -> tuple[DispatchHour, ...]:
    if len(hours) != len(pv_kw):
        raise ValueError("Load and PV interval counts differ")
    energy = battery.minimum_kwh if battery else None
    result = []
    for h, pv in zip(hours, pv_kw, strict=True):
        if not isfinite(pv) or pv < 0:
            raise ValueError("PV must contain finite nonnegative hourly-average power")
        peak = onpeak(h.timestamp, tariff)
        net = h.building_kw - pv
        charge = discharge = 0.0
        if battery is not None:
            eta, dt = battery.efficiency, INTERVAL_HOURS
            # Match Excel's charge priority and use previous-interval energy.
            if battery.grid_charge and not peak:
                charge = max(0.0, min(battery.power_kw, (battery.target_kwh - energy) / eta / dt))
            elif net < 0:
                charge = max(0.0, min(-net, battery.power_kw, (battery.capacity_kwh - energy) / eta / dt))
            if peak and net > battery.discharge_threshold_kw:
                discharge = max(0.0, min(battery.power_kw, net - battery.discharge_threshold_kw,
                                          (energy - battery.minimum_kwh) * eta / dt))
            energy += charge * eta * dt - discharge / eta * dt
        grid_net = net + charge - discharge
        result.append(DispatchHour(h.timestamp, h.building_kw, pv, peak, charge, discharge,
                                   energy, max(grid_net, 0.0), max(-grid_net, 0.0)))
    return tuple(result)


def monthly_bills(hours: tuple[DispatchHour, ...], tariff: Tariff) -> tuple[MonthlyBill, ...]:
    result = []
    for month in sorted({h.timestamp.month for h in hours}):
        rows = [h for h in hours if h.timestamp.month == month]
        peak_energy = fsum(h.grid_import_kw * INTERVAL_HOURS for h in rows if h.onpeak)
        off_energy = fsum(h.grid_import_kw * INTERVAL_HOURS for h in rows if not h.onpeak)
        demand = max((h.grid_import_kw for h in rows if h.onpeak), default=0.0)
        export = fsum(h.export_kw * INTERVAL_HOURS for h in rows)
        demand_cost = demand * tariff.demand_thb_kw
        energy_cost = peak_energy * tariff.onpeak_thb_kwh + off_energy * tariff.offpeak_thb_kwh
        ft = (peak_energy + off_energy) * tariff.ft_thb_kwh
        subtotal = demand_cost + energy_cost + tariff.service_thb + ft
        vat = subtotal * tariff.vat
        export_revenue = export * tariff.export_thb_kwh
        result.append(MonthlyBill(month, peak_energy, off_energy, demand, export, demand_cost,
                                  energy_cost, tariff.service_thb, ft, vat, export_revenue,
                                  subtotal + vat - export_revenue))
    return tuple(result)


def npv(rate: float, cashflows: tuple[float, ...]) -> float:
    if not isfinite(rate) or rate <= -1:
        raise ValueError("NPV requires a finite discount rate greater than -1")
    return fsum(c / (1 + rate) ** year for year, c in enumerate(cashflows))


def simple_payback(capex: float, year_one_net: float) -> FinancialMetric:
    if capex == 0:
        return FinancialMetric(None, "not_applicable_zero_capex")
    if year_one_net <= 0:
        return FinancialMetric(None, "never_nonpositive_year_one_benefit")
    return FinancialMetric(capex / year_one_net, "defined_year_one_ratio")


def irr(cashflows: tuple[float, ...]) -> FinancialMetric:
    """Find real rates > -1 using the polynomial in discount factor q=1/(1+r).

    Return all admissible roots. No arbitrary Excel-guess root is selected if
    the cash flow has multiple IRRs; failure/ambiguity is an explicit status.
    """
    if not cashflows or not any(cashflows):
        return FinancialMetric(None, "not_applicable_zero_cashflows")
    if not all(isfinite(c) for c in cashflows):
        raise ValueError("IRR cash flows must be finite")
    if not (any(c < 0 for c in cashflows) and any(c > 0 for c in cashflows)):
        return FinancialMetric(None, "undefined_no_sign_change")
    # Removing trailing zero years does not change roots.
    coefficients = np.trim_zeros(np.asarray(cashflows, dtype=float), trim="b")
    scale = float(np.max(np.abs(coefficients)))
    try:
        roots = np.polynomial.polynomial.polyroots(coefficients / scale)
    except np.linalg.LinAlgError:
        return FinancialMetric(None, "unresolved_polynomial_solver")
    rates = []
    rejected = False
    for root in roots:
        if abs(root.imag) <= 1e-8 * max(1.0, abs(root.real)) and root.real > 0:
            q = float(root.real)
            # Refine q with Newton steps; check residual before accepting.
            derivative = np.polynomial.polynomial.polyder(coefficients / scale)
            for _ in range(8):
                residual = float(np.polynomial.polynomial.polyval(q, coefficients / scale))
                slope = float(np.polynomial.polynomial.polyval(q, derivative))
                if abs(slope) < 1e-14:
                    break
                candidate = q - residual / slope
                if candidate <= 0 or not isfinite(candidate):
                    break
                q = candidate
            rate = 1 / q - 1
            try:
                residual_thb = abs(npv(rate, cashflows))
            except (OverflowError, ZeroDivisionError):
                rejected = True
                continue
            if residual_thb > max(1e-5, scale * 1e-10):
                rejected = True
                continue
            if not any(abs(rate - r) < 1e-7 for r in rates):
                rates.append(rate)
    rates.sort()
    if len(rates) == 1 and not rejected:
        return FinancialMetric(rates[0], "defined_unique_real_root", tuple(rates))
    if len(rates) > 1:
        return FinancialMetric(None, "ambiguous_multiple_irrs", tuple(rates))
    return FinancialMetric(None, "unresolved_root_residual" if rejected else "undefined_no_real_rate_above_minus_one", tuple(rates))


def cashflows(capex: float, saving: float, om: float, replacement: float, finance: Finance) -> tuple[float, ...]:
    flow = [-capex]
    for year in range(1, 26):
        if year > finance.horizon_years:
            flow.append(0.0)
            continue
        benefit = saving * ((1 + finance.escalation) * (1 - finance.degradation)) ** (year - 1)
        cost = om * (1 + finance.escalation) ** (year - 1)
        flow.append(benefit - cost - (replacement if year == finance.battery_life_years else 0.0))
    return tuple(flow)


def baseline_irr(cashflows: tuple[float, ...], analytical: FinancialMetric) -> FinancialMetric:
    """Guarded Newton solve from workbook's 5% guess, limited to 20 steps.

    A failed solve stays unresolved in compatibility output. Polynomial roots
    remain separate diagnostics, including negative roots missed by this guess.
    This is not a general emulation of Excel's proprietary IRR implementation.
    """
    if analytical.status != "defined_unique_real_root":
        return analytical
    rate = 0.05
    scale = max(abs(c) for c in cashflows)
    for _ in range(20):
        try:
            value = npv(rate, cashflows)
            derivative = fsum(-year * c / (1 + rate) ** (year + 1) for year, c in enumerate(cashflows))
            if abs(value) <= max(1e-7, scale * 1e-12):
                return FinancialMetric(rate, "defined_from_5_percent_guess", analytical.candidates)
            if abs(derivative) < 1e-14:
                break
            updated = rate - value / derivative
            if not isfinite(updated) or updated <= -1:
                break
            rate = updated
        except (OverflowError, ZeroDivisionError, ValueError):
            break
    return FinancialMetric(None, "unresolved_from_5_percent_guess", analytical.candidates)


def financial_result(name: str, hours: tuple[DispatchHour, ...], months: tuple[MonthlyBill, ...],
                     metrics: dict[str, float], finance: Finance, flows: tuple[float, ...] | None = None) -> ScenarioResult:
    benefit = metrics["saving_thb"] - metrics["om_thb"]
    metrics["net_benefit_thb"] = benefit
    if flows is None:
        flows = cashflows(metrics["capex_thb"], metrics["saving_thb"], metrics["om_thb"], metrics["replacement_thb"], finance)
    # Intentional compatibility with Scenario_Results B:Z (years 0..24).
    # AA/year 25 remains in the table, but is omitted from NPV/IRR valuation.
    valued_flows = flows[:25]
    metrics["npv_thb"] = npv(finance.discount_rate, valued_flows)
    analytical = irr(valued_flows)
    return ScenarioResult(name, hours, months, metrics, flows,
                          simple_payback(metrics["capex_thb"], benefit), baseline_irr(valued_flows, analytical), analytical)


def run_model(source: WorkbookSource, inputs: ModelInputs | None = None, *, mode: str = BASELINE_MODE) -> ModelResult:
    if mode != BASELINE_MODE:
        raise ValueError(f"Unsupported mode {mode!r}; corrected modes have not been implemented")
    i = source.inputs if inputs is None else inputs
    validate_inputs(i)
    existing, new = reconstruct_pv(source, i)
    expanded = tuple(a + b for a, b in zip(existing, new, strict=True))
    no_pv = monthly_bills(dispatch(source.hours, (0.0,) * len(source.hours), i.tariff, None), i.tariff)
    result = {}
    s0_bill = None
    for name, profile, added, has_battery in [
        ("S0", existing, False, False), ("S1", expanded, True, False),
        ("S2", expanded, True, True), ("S3", existing, False, True),
    ]:
        hours = dispatch(source.hours, profile, i.tariff, i.battery if has_battery else None)
        months = monthly_bills(hours, i.tariff)
        bill = fsum(m.bill_thb for m in months)
        if s0_bill is None:
            s0_bill = bill
        pv_capex = i.pv.added_kwp * i.finance.pv_cost_thb_kwp if added else 0.0
        battery_capex = i.battery.capacity_kwh * i.finance.battery_cost_thb_kwh if has_battery else 0.0
        discharge = fsum(h.discharge_kw * INTERVAL_HOURS for h in hours)
        usable = i.battery.capacity_kwh - i.battery.minimum_kwh
        metrics = {
            "pv_kwp": i.pv.existing_kwp + (i.pv.added_kwp if added else 0),
            "battery_kwh": i.battery.capacity_kwh if has_battery else 0,
            "battery_kw": i.battery.power_kw if has_battery else 0,
            "pv_kwh": fsum(profile) * INTERVAL_HOURS,
            "export_kwh": fsum(h.export_kw for h in hours) * INTERVAL_HOURS,
            "discharge_kwh": discharge,
            "cycles": discharge / usable if has_battery and usable > 0 else 0.0,
            "import_kwh": fsum(h.grid_import_kw for h in hours) * INTERVAL_HOURS,
            "peak_kw": max(m.peak_kw for m in months), "bill_thb": bill,
            "saving_thb": s0_bill - bill,
            "bill_reduction": (s0_bill - bill) / s0_bill if s0_bill else 0.0,
            "capex_thb": pv_capex + battery_capex,
            "om_thb": (i.pv.added_kwp * i.finance.pv_om_thb_kwp if added else 0) + battery_capex * i.finance.battery_om_fraction,
            "replacement_thb": battery_capex * i.finance.replacement_fraction,
        }
        result[name] = financial_result(name, hours, months, metrics, i.finance)
    s1, s2 = result["S1"], result["S2"]
    incremental = {k: s2.metrics[k] - s1.metrics[k] for k in s2.metrics}
    incremental["bill_reduction"] = incremental["saving_thb"] / s1.metrics["bill_thb"] if s1.metrics["bill_thb"] else 0.0
    flows = tuple(a - b for a, b in zip(s2.cashflows_thb, s1.cashflows_thb, strict=True))
    addon = financial_result("S2_minus_S1", (), (), incremental, i.finance, flows)
    return ModelResult(mode, i, load_statistics(source.hours, i), existing, new, no_pv, result, addon)


def physical_checks(result: ModelResult) -> dict:
    """Check every calculated interval, including initial/final stored energy."""
    output = {}
    b = result.inputs.battery
    for name, s in result.scenarios.items():
        max_balance = max_soc_error = max_power_error = max_energy_error = 0.0
        simultaneous = 0
        previous = b.minimum_kwh
        has_battery = name in ("S2", "S3")
        for h in s.hours:
            balance = h.load_kw + h.charge_kw - h.discharge_kw - h.pv_kw - h.grid_import_kw + h.export_kw
            max_balance = max(max_balance, abs(balance))
            simultaneous += h.charge_kw > 1e-9 and h.discharge_kw > 1e-9
            if has_battery:
                expected = previous + h.charge_kw * b.efficiency * INTERVAL_HOURS - h.discharge_kw / b.efficiency * INTERVAL_HOURS
                max_soc_error = max(max_soc_error, abs(h.stored_kwh - expected))
                max_energy_error = max(max_energy_error, b.minimum_kwh - h.stored_kwh, h.stored_kwh - b.capacity_kwh)
                max_power_error = max(max_power_error, h.charge_kw - b.power_kw, h.discharge_kw - b.power_kw,
                                      -h.charge_kw, -h.discharge_kw)
                previous = h.stored_kwh
        output[name] = {
            "max_balance_residual_kw": max_balance,
            "max_soc_recurrence_residual_kwh": max_soc_error,
            "max_power_limit_violation_kw": max_power_error,
            "max_energy_limit_violation_kwh": max_energy_error,
            "simultaneous_intervals": simultaneous,
            "initial_energy_kwh": b.minimum_kwh if has_battery else None,
            "final_energy_kwh": s.hours[-1].stored_kwh if has_battery else None,
            "terminal_energy_increase_kwh": s.hours[-1].stored_kwh - b.minimum_kwh if has_battery else None,
            "passed": max(max_balance, max_soc_error, max_power_error, max_energy_error) <= 1e-6 and simultaneous == 0,
        }
    return output
