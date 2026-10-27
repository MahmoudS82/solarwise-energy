# Baseline issues and proposed corrections

The protected `workbook_baseline` retains the following behavior unchanged.
Some corrections now exist only in explicit custom mode (see below); none is
applied to S0–S3. Exact source references are in `source-audit.md`.

| Issue | Baseline behavior retained | Proposed separate correction / required evidence |
| --- | --- | --- |
| Rooftop sizing | Excel positive half-up rounding gives 135 modules, 351 m² on 350 m² usable area; 74.25 kWp is added to existing 20 kWp. | Validate layout, setbacks, structure and inverter; floor module count only after explicitly selecting corrected design. Confirm addition versus replacement. |
| Time/source quality | 2019 original and filled load values and flags are preserved. Hour starts and fixed UTC+07:00 are recorded assumptions. | Obtain source metadata and original CSV/fill process; never treat filled hours as original or silently fill future gaps. |
| Solar source | Repeated typical-day hourly tables; unclear active-array azimuth/tilt/losses and AC/DC basis. | Obtain upstream Sheet_final and measured production; identify provider conventions before re-estimation. Do not apply reference PVGIS losses again. |
| Tariff/calendar | Supplied rates, weekday 09:00–22:00; no public-holiday exceptions; hourly demand maxima. | Obtain actual bills/category, price/Ft period, holiday calendar and 15-minute demand; implement a separately versioned tariff scenario. |
| Export | Unrestricted residual export paid after VAT at 2.20 THB/kWh. | Confirm connection agreement, export caps/curtailment and tax treatment. Setting price to zero is not an export ban. |
| Battery terminal energy | Initial minimum ~20 kWh; supplied run ends at 200 kWh without settlement. | Compare equal terminal energy or explicitly value the stored-energy difference. Do not back-credit baseline silently. |
| Battery degradation/life | No hourly aging; one replacement in year 12; AC discharge divided by usable energy is the reported cycle convention. | Use documented cell-side throughput/aging, replacement timing and terminal salvage if supported by equipment evidence. |
| Financial simplifications | Whole saving degraded 0.5%/year, including battery-only savings; O&M escalates 2%; no yearly dispatch rerun, financing or salvage. | Separate PV aging, dispatch, tariff escalation, battery economics and other costs in a corrected model. |
| Year-25 omission | Cash-flow table includes years 0..25; NPV/IRR use only years 0..24 to match `Scenario_Results!C21:F22`. Current 20-year case is unaffected. | Value every year of the chosen horizon; compare with `Export_Sensitivity`, which already includes year 25. |
| IRR solver failure | Guarded Newton from 5% reproduces the supplied numeric/`n/a` outputs. It is a documented approximation, not a general Excel emulator. | Show analytical negative IRR as a distinct interpretation after review; distinguish solver failure from no mathematical root or multiple roots. Never select an arbitrary root for an ambiguous cash flow. |
| Long simple paybacks | 99.68 years (S3) and 95.07 years (battery add-on) are capex/year-one-net-benefit ratios, beyond the 20-year horizon. | Label them as ratios beyond the modeled horizon; use full cash-flow recovery analysis for lifecycle decisions. |
| External summaries/static sweeps | Externally linked `T1_Summary_After` and static sizing snapshots are not calculation inputs. | Generate summaries/sweeps from validated Python functions; do not infer an optimizer from static values. |
| Dashboard illustration | Image figures, 17:00–21:00 tariff shading and EMS savings are not calculation inputs. | Render computed values/calendar and evaluate controls on identical equipment with documented flexibility. |

Independent IRR diagnostics for the supplied cash flows (rates > -1): S3 has a unique root of approximately **−29.421270585%**; S2−S1 has approximately **−28.772759582%**. Their cash flows are mathematically solvable despite the workbook's `n/a` display. Baseline output retains the unresolved result from the 5% guess and records these roots separately with NPV-residual checks. No positive-return claim follows from these roots.

Milestone 5 implements full-horizon NPV/unique-root IRR and equal initial/final
annual battery energy **only** in explicit corrected custom mode. It also offers
new PVGIS sources through deliberate custom asset attachment. These do not
verify source tariffs, fill history, rooftop fit, sale agreements or costs, nor
resolve the remaining aging/finance simplifications. See `production-contract.md`
and `calculation-methodology.md`; original baseline results remain unchanged.

On 2026-10-26 the user confirmed that alternative tools are permitted and authorized Python/FastAPI and React/TypeScript. The technology question is resolved for this project by **user authorization**, not by interpreting the screenshot as granting permission. Hardware definitions and three live operating scenarios remain unresolved and outside milestone 2.
