"""Explicit custom economics and periodic battery boundary; baseline stays intact."""

from dataclasses import asdict

from .calculations import DispatchHour, cashflows, dispatch, irr, npv, onpeak, simple_payback


def periodic_dispatch(hours, pv_kw, tariff, battery):
    if battery is None:
        return dispatch(hours, pv_kw, tariff, None), None

    def simulate(initial, keep=False):
        energy, result = initial, []
        for h, pv in zip(hours, pv_kw, strict=True):
            peak, net = onpeak(h.timestamp, tariff), h.building_kw-pv
            charge = discharge = 0.
            if battery.grid_charge and not peak:
                charge = max(0., min(battery.power_kw, (battery.target_kwh-energy)/battery.efficiency))
            elif net < 0:
                charge = max(0., min(-net, battery.power_kw, (battery.capacity_kwh-energy)/battery.efficiency))
            if peak and net > battery.discharge_threshold_kw:
                discharge = max(0., min(battery.power_kw, net-battery.discharge_threshold_kw,
                                        (energy-battery.minimum_kwh)*battery.efficiency))
            energy += charge*battery.efficiency-discharge/battery.efficiency
            if keep:
                grid = net+charge-discharge
                result.append(DispatchHour(h.timestamp, h.building_kw, pv, peak, charge, discharge,
                                           energy, max(grid, 0.), max(-grid, 0.)))
        return energy, tuple(result)

    # Annual state transition is continuous and monotone on the finite SOC range.
    # Prefer the minimum fixed point when already cyclic; otherwise use a
    # deterministic endpoint/interior fixed point. No net annual energy gift.
    low, high = battery.minimum_kwh, battery.capacity_kwh
    initial = low
    if abs(simulate(low)[0]-low) > 1e-7:
        initial = high
        if abs(simulate(high)[0]-high) > 1e-7:
            for _ in range(55):
                initial = (low+high)/2
                residual = simulate(initial)[0]-initial
                if abs(residual) <= 1e-7:
                    break
                if residual > 0:
                    low = initial
                else:
                    high = initial
    final, rows = simulate(initial, True)
    if abs(final-initial) > 1e-6:
        raise ValueError("Could not establish a cyclic battery boundary; economics unavailable")
    return rows, initial


def corrected_financial(metrics, finance):
    flows = cashflows(metrics["capex_thb"], metrics["saving_thb"], metrics["om_thb"], metrics["replacement_thb"], finance)[:int(finance.horizon_years)+1]
    benefit = metrics["saving_thb"]-metrics["om_thb"]
    return {"npv_thb": npv(finance.discount_rate, flows), "net_benefit_thb": benefit,
            "payback": asdict(simple_payback(metrics["capex_thb"], benefit)), "irr": asdict(irr(flows))}, flows
