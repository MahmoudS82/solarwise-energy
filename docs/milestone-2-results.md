# Milestone 2 — independent baseline verification

Completed 2026-10-26 using Python 3.12.6 on Windows, openpyxl 3.1.5, NumPy
2.3.4 and et-xmlfile 2.0.0. The user authorized the alternative Python/FastAPI
and React/TypeScript stack; this authorization is user-confirmed and was not
verified from the assignment screenshot.

## Delivered behavior

- Explicit read-only input mappings and preserved original load/floor flags,
  local timestamps, source references, units and source SHA-256.
- Monthly/annual building and floor statistics plus quality summaries.
- Both active PV profiles reconstructed from the monthly typical-day tables;
  panel count and nameplate capacity derived from inputs.
- Independent sequential S0–S3 dispatch, no-PV reference and battery add-on
  comparison; monthly bill components and annual savings.
- Cash flows, NPV, simple payback and explicit baseline/analytical IRR statuses.
- Reconciliation CLI, JSON report, setup/run documentation and focused tests.

`workbook.py` imports only source sheets with `data_only=False` and known
formula links. `calculations.py` operates on the imported data and has no
workbook/cache access. `reconcile.py` reads cached comparison targets after
the complete calculation. The source workbook is never saved.

## Reproduced annual results

THB, supplied tariff/finance assumptions; savings are against existing-PV S0.
Rounded table values are presentation only. Full precision is in the report.

| Case | Annual bill (THB) | Annual gross saving (THB) | Simple payback (years) | NPV (THB) | Baseline IRR |
| --- | ---: | ---: | ---: | ---: | --- |
| S0 existing PV | 9,917,063.466599 | 0 | Not applicable | 0 | Not applicable |
| S1 added PV | 9,480,521.285668 | 436,542.180932 | 4.626865 | 3,002,287.492356 | 22.586493% |
| S2 added PV + battery | 9,409,067.949083 | 507,995.517516 | 10.590106 | -214,765.648609 | 6.403552% |
| S3 existing PV + battery | 9,846,974.693097 | 70,088.773503 | 99.683954 | -3,233,215.715801 | Unresolved from 5% guess (`n/a`) |
| Battery add-on S2−S1 | — | 71,453.336585 | 95.065630 | -3,217,053.140965 | Unresolved from 5% guess (`n/a`) |

Other independent outputs: annual load **2,183,946.150447155 kWh**, peak
**843.851986245 kW** at **2019-04-29 14:00, assumed UTC+07:00**, load factor
**0.295441529258**; existing PV **27,908.7 kWh**, new PV **93,707.955 kWh**.
No-PV bill is **10,047,287.013682086 THB**; existing PV saving versus no PV is
**130,223.547082702 THB**. These are reconstructed workbook estimates, not
verified bills or instantaneous/live measurements.

## Verification performed

The runnable reconciliation passed **175,913 comparisons**, including:

| Comparison/check | Result / maximum observed absolute difference |
| --- | --- |
| All 48 monthly scenario bills | PASS; 5.821e-10 THB |
| Annual scenario monetary outputs | PASS; 2.553e-8 THB (largest NPV difference) |
| Annual scenario energy outputs | PASS; 1.863e-9 kWh |
| Monthly load energy | PASS; 3.784e-10 kWh |
| Both active hourly PV outputs/shapes | PASS; 0 kW existing output; 5.552e-17 kW/kWp new shape |
| All hourly scenario PV/import/export/charge/discharge/energy targets | PASS; zero difference at inspected float precision |
| 104 cash-flow cells (4 cases × years 0..25) | PASS; 3.376e-9 THB |
| Numeric IRRs / undefined target displays | PASS; 6.94e-15 rate difference for numeric outputs |
| All hourly energy balances | PASS; maximum residual 1.137e-13 kW |
| Battery energy recurrence and limits | PASS; recurrence residual zero; no power/energy limit violations |
| Simultaneous charging/discharging | PASS; zero intervals |
| Initial/final energy | Both batteries start ~20 kWh and end 200 kWh; 180 kWh unmatched increase retained explicitly |
| 15 focused unittest tests | PASS |
| Dependency consistency (`pip check`) | PASS; no broken requirements |
| Python bytecode compilation (`compileall`) | PASS |
| Source preservation | Original workbook and both reference image SHA-256 values match the source audit |

Absolute tolerances: 1e-6 kW/kWp/kW-per-kWp; 1e-5 kWh; 0.01 THB;
1e-8 dimensionless fractions; 1e-7 years and IRR rate; 1e-6 counts/cycles.
Physical residual/limit tolerance is 1e-6; simultaneous-power threshold 1e-9 kW.

Tests use hand-checkable battery efficiency, threshold/surplus operation,
monthly demand billing and VAT/export ordering examples. They verify input
changes affect computed outputs and isolate PV equipment cost from energy
operation. Temporary workbook copies test missing flags, duplicate time and
unsupported solar source rejection. Another temporary copy poisons cached
engine/result values: independent outputs stay identical while reconciliation
fails. A deliberately wrong monthly bill target makes the CLI return failure.
Original files are not changed by these tests.

## Interpretation and limits

The baseline retains all supplied simplifications: 135 panels despite the
area mismatch, the weekday/holiday tariff treatment and hourly demand,
initial/final energy mismatch, existing-array retention and financial rules.
The 25th-year valuation omission is also preserved and tested; it does not
affect the supplied 20-year case. No corrected mode is implemented.

The independent root solver found negative IRRs for S3 (**−29.421270585%**)
and battery add-on (**−28.772759582%**), although the supplied workbook and
baseline solve from 5% display unresolved results. Both interpretations are
recorded separately. The guess solver reproduces the supplied case; it is not
a general Excel IRR emulator. Long payback ratios exceed the analysis horizon.
See `baseline-issues.md` for proposed corrections and required evidence.

Unsupported/deferred: inactive PVGIS/provisional profiles, original upstream
fill validation, external summary refresh, dynamic sizing optimization,
flexible-load models, FastAPI endpoints, frontend, PVGIS/FX/ESP32 integrations.
No UI was changed or tested in this milestone.

## Inspect and continue

From the repository root, use the exact setup commands in `README.md`, then:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.reconcile --output ../data/processed/reconciliation.json
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Inspect `data/processed/reconciliation.json` for input references, all detailed
monthly/annual comparisons, worst differences and calculated results.

Next milestone: connect the validated calculation path to thin FastAPI
endpoints and one React/TypeScript Overview, preserving source/quality/time
labels and handling loading, empty and error states. Integration and corrected
assumptions remain separately scoped work.
