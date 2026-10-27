"""Custom multi-asset simulation and independent meter/economic ledgers.

The workbook baseline functions are reused unchanged; export caps and allocation
are applied in this separate custom mode. Every power value is an hourly average.
"""

from dataclasses import asdict, replace
from math import fsum

from .calculations import dispatch, financial_result, monthly_bills, reconstruct_pv, run_model
from .pv_assets import GroundAsset, RooftopSource, ground_power, validate_physical_design
from .custom_economics import corrected_financial, periodic_dispatch
from .scenarios import ENGINE_VERSION, decode_inputs
from .pv_sizing import resolve_rooftop_sizing


def known_sum(values):
    values = list(values)
    return None if any(v is None for v in values) else fsum(values)


def calculate_metered(source, config, production=None, rooftop_productions=None, *, dispatch_override=None):
    config = resolve_rooftop_sizing(config, require_complete=True)
    rooftop_productions = rooftop_productions or {}
    economics_mode = config.get("economics_mode", "workbook_compatible")
    inputs = decode_inputs(config["inputs"])
    enabled = config["asset_enabled"]
    ground = GroundAsset.model_validate(config["ground"])
    behind = ground.enabled and ground.connection_mode == "behind_building_meter"
    separate = ground.enabled and not behind
    layout = None
    ground_values = [0.0] * len(source.hours)
    clipping = [0.0] * len(source.hours)
    if ground.enabled:
        layout = validate_physical_design(ground, config["building_export_limit_kw"])
        if production is None:
            raise ValueError("Enabled ground plant needs its own validated production file or explicitly hypothetical profile")
        ground_values, clipping = ground_power(ground, production, source)
    old, added = reconstruct_pv(source, inputs)
    profiles = {"existing_rooftop": old if enabled["existing_rooftop"] else (0.0,) * len(old),
                "added_rooftop": added if enabled["added_rooftop"] else (0.0,) * len(added),
                "ground_plant": ground_values}
    rooftop_clipping = {}
    for asset, roof_production in rooftop_productions.items():
        link = RooftopSource.model_validate(config["asset_sources"][asset])
        capacity = inputs.pv.existing_kwp if asset == "existing_rooftop" else inputs.pv.added_kwp
        if abs(capacity-link.capacity_kwp) > 1e-8:
            raise ValueError("Rooftop capacity differs from attached PVGIS design. Fetch and attach matching production.")
        profiles[asset], rooftop_clipping[asset] = ground_power(link, roof_production, source)
    building_ids = ["existing_rooftop", "added_rooftop"] + (["ground_plant"] if behind else [])
    total = tuple(fsum(profiles[a][j] for a in building_ids) for j in range(len(source.hours)))
    battery = inputs.battery if enabled["battery"] else None
    initial = battery.minimum_kwh if battery else None
    if dispatch_override is not None:
        # Internal EMS seam: same asset/meter/billing rules, explicit common start.
        # Normal scenario APIs never accept a caller-supplied function.
        raw, initial = dispatch_override(source.hours, total, inputs.tariff, battery)
    elif economics_mode == "corrected":
        raw, initial = periodic_dispatch(source.hours, total, inputs.tariff, battery)
    else:
        raw = dispatch(source.hours, total, inputs.tariff, battery)
    rows, billing_rows = [], []
    max_balance = max_allocation = max_soc = max_cap_violation = 0.0
    previous_energy = initial
    simultaneous = 0
    for j, h in enumerate(raw):
        cap = config["building_export_limit_kw"]
        building_export = h.export_kw if cap is None else min(h.export_kw, cap)
        curtailed = max(0.0, h.export_kw - building_export)
        delivered = h.pv_kw - curtailed
        # Bill only actual meter exports, never potential or curtailed production.
        billing_rows.append(replace(h, pv_kw=delivered, export_kw=building_export))
        pv_to_load = min(h.load_kw, h.pv_kw)
        pv_to_charge = min(h.charge_kw, max(0.0, h.pv_kw - h.load_kw))
        allocations = {}
        for asset in building_ids:
            share = profiles[asset][j] / h.pv_kw if h.pv_kw > 0 else 0.0
            allocations[asset] = {"available_kw": profiles[asset][j], "to_load_kw": share * pv_to_load,
                                  "to_battery_kw": share * pv_to_charge, "export_kw": share * building_export,
                                  "curtailed_kw": share * curtailed}
        if separate:
            exported = min(ground_values[j], ground.export_limit_kw)
            allocations["ground_plant"] = {"available_kw": ground_values[j], "to_load_kw": 0.0,
                                            "to_battery_kw": 0.0, "export_kw": exported,
                                            "curtailed_kw": ground_values[j] - exported}
        if not ground.enabled:
            allocations["ground_plant"] = dict.fromkeys(["available_kw", "to_load_kw", "to_battery_kw", "export_kw", "curtailed_kw"], 0.0)
        for value in allocations.values():
            max_allocation = max(max_allocation, abs(value["available_kw"] - fsum(value[k] for k in ("to_load_kw", "to_battery_kw", "export_kw", "curtailed_kw"))))
        max_balance = max(max_balance, abs(h.load_kw + h.charge_kw - h.discharge_kw - delivered - h.grid_import_kw + building_export))
        if cap is not None:
            max_cap_violation = max(max_cap_violation, building_export - cap)
        if separate:
            max_cap_violation = max(max_cap_violation, allocations["ground_plant"]["export_kw"] - ground.export_limit_kw)
        simultaneous += h.charge_kw > 1e-9 and h.discharge_kw > 1e-9
        if enabled["battery"]:
            b = inputs.battery
            next_energy = previous_energy + h.charge_kw * b.efficiency - h.discharge_kw / b.efficiency
            max_soc = max(max_soc, abs(h.stored_kwh-next_energy), b.minimum_kwh-h.stored_kwh,
                          h.stored_kwh-b.capacity_kwh, h.charge_kw-b.power_kw, h.discharge_kw-b.power_kw)
            previous_energy = h.stored_kwh
        rows.append({**asdict(h), "timestamp": h.timestamp.isoformat(), "pv_kw": delivered,
                     "available_building_pv_kw": h.pv_kw, "building_export_kw": building_export,
                     "export_kw": building_export, "building_curtailed_kw": curtailed,
                     "plant_export_kw": allocations["ground_plant"]["export_kw"],
                     "plant_curtailed_kw": allocations["ground_plant"]["curtailed_kw"],
                     "plant_inverter_clipping_kw": clipping[j], "asset_flows": allocations,
                     "building_source": source.hours[j].building_source,
                     "floor_sources": source.hours[j].floor_sources,
                     "rooftop_quality_flags": {a: p["flags"][j] for a, p in rooftop_productions.items()},
                     "plant_quality_flag": production["flags"][j] if ground.enabled else "disabled"})
    physical = {"max_building_balance_residual_kw": max_balance, "max_asset_allocation_residual_kw": max_allocation,
                "max_battery_recurrence_or_limit_error": max_soc, "max_export_limit_violation_kw": max_cap_violation,
                "simultaneous_charge_discharge_intervals": simultaneous,
                "initial_battery_energy_kwh": initial,
                "final_battery_energy_kwh": rows[-1]["stored_kwh"] if enabled["battery"] else None,
                "boundary_method": ("explicit common initial; terminal condition checked by EMS comparison" if dispatch_override is not None else "cyclic annual steady state; same initial/final energy" if economics_mode == "corrected" else "workbook minimum initial; unmatched final retained"),
                "terminal_energy_credit_thb": 0.0,
                "passed": max(max_balance, max_allocation, max_soc, max_cap_violation) <= 1e-6 and not simultaneous}
    if not physical["passed"]:
        raise ValueError(f"Custom simulation failed physical checks: {physical}")

    # Generate import/demand charges independently from revenue. The workbook
    # tariff applies only to roof exports, never automatically to the ground plant.
    bills = monthly_bills(tuple(billing_rows), replace(inputs.tariff, export_thb_kwh=0.0))
    op_cost = known_sum([ground.annual_om_thb, ground.annual_land_lease_thb, ground.annual_connection_thb]) if ground.enabled else 0.0
    terms_known = ground.sale_price_thb_kwh is not None and ground.sale_tax_fraction is not None
    monthly = []
    for bill in bills:
        indexes = [j for j, h in enumerate(source.hours) if h.timestamp.month == bill.month]
        roof_export = fsum(rows[j]["asset_flows"][a]["export_kw"] for j in indexes for a in ("existing_rooftop", "added_rooftop"))
        plant_export = fsum(rows[j]["plant_export_kw"] for j in indexes)
        roof_credit = roof_export * inputs.tariff.export_thb_kwh
        plant_gross = plant_export * ground.sale_price_thb_kwh if ground.enabled and terms_known else (0.0 if not ground.enabled else None)
        plant_tax = plant_gross * ground.sale_tax_fraction if plant_gross is not None and ground.enabled else (0.0 if not ground.enabled else None)
        plant_net = plant_gross - plant_tax if plant_gross is not None else None
        export_credit = known_sum([roof_credit, plant_net]) if behind else roof_credit
        building_bill = bill.bill_thb - export_credit if export_credit is not None else None
        # Annual fixed operating costs allocated by actual calendar days, not energy.
        period_cost = op_cost * len(indexes) / len(source.hours) if op_cost is not None else None
        combined = None if building_bill is None or period_cost is None or (separate and plant_net is None) else building_bill + period_cost - (plant_net if separate else 0)
        monthly.append({**asdict(bill), "bill_thb": building_bill,
                        "building_import_charges_thb": bill.bill_thb, "rooftop_export_credit_thb": roof_credit,
                        "building_export_credit_thb": export_credit, "building_bill_thb": building_bill,
                        "plant_export_kwh": plant_export, "plant_sales_gross_thb": plant_gross,
                        "plant_sales_tax_thb": plant_tax, "plant_sales_revenue_thb": plant_net,
                        "plant_operating_costs_thb": period_cost, "combined_net_energy_expenditure_thb": combined,
                        "plant_revenue_already_in_building_bill": behind,
                        "building_curtailed_kwh": fsum(rows[j]["building_curtailed_kw"] for j in indexes),
                        "plant_curtailed_kwh": fsum(rows[j]["plant_curtailed_kw"] for j in indexes)})
    accounting_fields = ["building_import_charges_thb", "rooftop_export_credit_thb", "building_export_credit_thb",
                         "building_bill_thb", "plant_sales_gross_thb", "plant_sales_tax_thb", "plant_sales_revenue_thb",
                         "plant_operating_costs_thb", "combined_net_energy_expenditure_thb"]
    accounting = {k: known_sum(m[k] for m in monthly) for k in accounting_fields}
    accounting.update({"currency": "THB", "period": "2019", "plant_revenue_already_in_building_bill": behind,
                       "connection_mode": ground.connection_mode if ground.enabled else "plant_disabled",
                       "sale_price_status": ground.sale_price_status, "eligibility_status": ground.eligibility_status,
                       "costs_status": ground.costs_status, "evidence_basis": "user-supplied references, not independently verified or approval",
                       "operating_cost_allocation": "annual fixed costs pro rata by calendar hours/days; capex excluded",
                       "unavailable_reasons": ([] if not ground.enabled else
                           (["Ground sale price and/or sales-tax fraction missing"] if not terms_known else []) +
                           (["Ground operating-cost inputs missing"] if op_cost is None else []))})

    # Existing finance is recalculated against the same input-tariff S0 reference;
    # it is not copied from an unrelated protected result after adding a plant.
    base_model = run_model(source, inputs)
    rooftop_pv_kwp = (inputs.pv.existing_kwp if enabled["existing_rooftop"] else 0) + (inputs.pv.added_kwp if enabled["added_rooftop"] else 0)
    roof_capex = inputs.pv.added_kwp * inputs.finance.pv_cost_thb_kwp if enabled["added_rooftop"] else 0.0
    battery_capex = inputs.battery.capacity_kwh * inputs.finance.battery_cost_thb_kwh if enabled["battery"] else 0.0
    roof_battery_om = (inputs.pv.added_kwp * inputs.finance.pv_om_thb_kwp if enabled["added_rooftop"] else 0) + battery_capex * inputs.finance.battery_om_fraction
    total_capex = known_sum([roof_capex, battery_capex, ground.capex_thb if ground.enabled else 0])
    total_om = known_sum([roof_battery_om, op_cost])
    sale = accounting["plant_sales_revenue_thb"] if separate else 0.0
    gross_saving = None if accounting["building_bill_thb"] is None or sale is None else base_model.scenarios["S0"].metrics["bill_thb"] - accounting["building_bill_thb"] + sale
    annual = {"bill_thb": accounting["building_bill_thb"], "import_kwh": fsum(h.grid_import_kw for h in raw),
              "peak_kw": max(b.peak_kw for b in bills), "export_kwh": fsum(r["building_export_kw"] for r in rows),
              "pv_kwp": rooftop_pv_kwp + (ground.capacity_kwp if ground.enabled else 0),
              "pv_kwh": fsum(fsum(profiles[a]) for a in profiles), "saving_thb": gross_saving,
              "capex_thb": total_capex, "om_thb": total_om, "npv_thb": None,
              "payback": {"value": None, "status": "unavailable_missing_financial_inputs"},
              "irr": {"value": None, "status": "unavailable_missing_financial_inputs"},
              "reference_bill_thb": base_model.scenarios["S0"].metrics["bill_thb"]}
    cashflows = None
    if total_capex is not None and total_om is not None and gross_saving is not None:
        fm = {"capex_thb": total_capex, "saving_thb": gross_saving, "om_thb": total_om,
              "replacement_thb": battery_capex * inputs.finance.replacement_fraction}
        if economics_mode == "corrected":
            metrics, cashflows = corrected_financial(fm, inputs.finance)
            annual.update(metrics)
        else:
            finance = financial_result("custom", (), (), fm, inputs.finance)
            annual.update({"npv_thb": fm["npv_thb"], "net_benefit_thb": fm["net_benefit_thb"],
                           "payback": asdict(finance.payback), "irr": asdict(finance.irr)})
            cashflows = finance.cashflows_thb
    else:
        accounting["unavailable_reasons"].append("Lifecycle metrics need known capex, O&M and revenue inputs")
    assets = []
    for asset in profiles:
        flows = [r["asset_flows"][asset] for r in rows]
        assets.append({"id": asset, "enabled": ground.enabled if asset == "ground_plant" else enabled[asset],
                       "capacity_kwp": ground.capacity_kwp if asset == "ground_plant" else (inputs.pv.existing_kwp if asset == "existing_rooftop" else inputs.pv.added_kwp),
                       **{key.replace("_kw", "_kwh"): fsum(f[key] for f in flows) for key in flows[0]},
                       "inverter_clipping_kwh": known_sum(clipping) if asset == "ground_plant" else known_sum(rooftop_clipping[asset]) if asset in rooftop_clipping else None})
        if asset == "ground_plant":
            assets[-1].update({"mounting": "ground", "latitude": ground.latitude, "longitude": ground.longitude,
                               "tilt_deg": ground.tilt_deg, "azimuth_deg": ground.azimuth_deg,
                               "module_count": ground.module_count, "inverter_kw": ground.inverter_kw,
                               "production_source": production["metadata"] if ground.enabled else None,
                               "costs": {k: getattr(ground, k) for k in ("capex_thb", "annual_om_thb", "annual_land_lease_thb", "annual_connection_thb")}})
        else:
            reference = "B17:M40" if asset == "existing_rooftop" or inputs.pv.new_profile_switch == 2 else "B48:M71"
            assets[-1].update({"mounting": "rooftop", "latitude": 13.74, "longitude": 100.53,
                               "location_status": "approximate_workbook_site_unverified", "tilt_deg": None,
                               "azimuth_deg": None, "inverter_kw": None,
                               "module_count": inputs.pv.panel_count if asset == "added_rooftop" and inputs.pv.added_kwp_override is None else None,
                               "production_source": {"kind": "workbook_typical_day", "reference": f"PV_From_SheetFinal!{reference}", "design_metadata_status": "unverified"},
                               "costs": {"new_capex_thb": roof_capex if asset == "added_rooftop" else None,
                                         "status": "workbook_assumed_incremental_only; existing sunk costs excluded"}})
            if asset in rooftop_productions:
                link = config["asset_sources"][asset]
                assets[-1].update({**{k: v for k, v in link.items() if k != "production_id"},
                                   "location_status": "user_selected_counterfactual", "production_source": rooftop_productions[asset]["metadata"]})
    return {"mode": "custom_metered_simulation", "engine_version": ENGINE_VERSION, "annual": annual,
            "economics_mode": economics_mode,
            "counterfactual_basis": "Historical building load combined with selected-location modeled PV; not measured performance of a relocated building",
            "finance": asdict(inputs.finance),
            "accounting": accounting, "monthly": monthly, "hours": rows, "assets": assets,
            "ground": {**ground.model_dump(), "layout_result": layout, "production": {"id": production["id"], **production["metadata"]} if ground.enabled else None},
            "physical_checks": physical, "source_sha256": source.sha256, "cashflows_thb": cashflows,
            "assumptions": ["Hourly-average simulation; original load quality flags retained. No physical commands.",
                            "Building/shared-meter curtailment, direct PV consumption, PV charging and export are allocated proportionally to each asset's available AC power each interval.",
                            "Battery discharge covers positive building net demand only; battery energy is not sold as PV export. Grid charging is not counted as PV self-consumption.",
                            "Separate-meter plant has no storage/auxiliary-load model and cannot offset the building meter.",
                            "No virtual net metering. Sale/connection/cost evidence is user supplied, not independently verified or approved.",
                            "Annual plant costs are prorated by calendar days; disabled ground plant is assumed unbuilt and its incremental costs excluded.",
                            ("EMS uses explicit common initial energy; terminal feasibility is checked separately before any fair saving claim. No terminal credit." if dispatch_override is not None else "Corrected finance values every selected year 0..horizon. Battery annual boundary is cyclic with zero terminal credit; compare dispatch strategies only under the same boundary/economics mode." if economics_mode == "corrected" else "Explicit workbook_compatible finance omits year 25 from valuation and retains minimum initial/unmatched final battery energy."),
                            "Workbook escalation/degradation and one battery replacement are retained as assumptions. No plant replacement/salvage/financing model. Historical-load/new-location combinations are counterfactual simulations."]}
