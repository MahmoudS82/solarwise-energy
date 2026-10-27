# Source audit — milestone 1

Inspected 2026-10-25. Scope: supplied sources only; no application, dependency installation, API requests, or source edits. References below are to `data/raw/Chamchuri5_Solar_Strategy_v5_final.xlsx` unless stated otherwise. Numbers are workbook model outputs, not verified bills or measured PV production.

## Inventory and inspection limits

- Read `AGENTS.md`, `docs/project-spec.md`, and `docs/calculation-methodology.md`.
- Workbook: 6,924,803 bytes, 28 worksheets. SHA-256: `8e5a4ad64c8d053145248c2b25d6d4cb26c6b60de18f523eecba38b80548802a`.
- Images added and visually inspected on 2026-10-25: `reference/Project Details.png` (954 × 716 pixels, 226,443 bytes) and `reference/Chamchuri 5 Smart Energy Dashboard.png` (1475 × 1067 pixels, 1,520,484 bytes). No images are embedded in the workbook. Screenshot findings and source conflicts are recorded below.
- Upstream files mentioned inside the workbook are not supplied: `Sheet_final.xlsx`, processed hourly CSV, `source_quality_summary.csv`, original CU-BEMS records, PVGIS CSV, and `Chamchuri5_After_Expansion_Summary.xlsx`.
- Used Python standard-library ZIP/XML inspection of values, formulas, shared-formula metadata, and stored formula results. Excel was not opened or recalculated. Cached results were cross-checked selectively below; they are not proof that every formula or input switch works.
- No existing application code or dependency manifests were found. The workspace is not currently a Git repository (`git status` failed).

## Assignment screenshot and design reference

Image references use visible task rows and panel titles rather than spreadsheet cells.

### Assignment: `reference/Project Details.png`

Title: **Smart Energy Monitoring and Management for a Faculty Building with Rooftop Solar PV**.

| Screenshot location | Required work | Deliverable | Source coverage / gap |
| --- | --- | --- | --- |
| Task 1: Load Analysis row | Prepare 24-hour building load data; calculate load factors, energy and electricity cost; plot load curves and estimate solar savings. | Excel file and short report. | Workbook contains the data and calculation outputs mapped below. Its presence alone does not establish acceptance or completion of the short report. |
| Task 2: Energy Platform row | Model building loads and solar PV in MATLAB; design a dashboard for power, energy and cost; apply energy management rules and compare before/after results. | MATLAB model and dashboard / Open EMS platform. | Workbook provides a baseline; it does not supply a MATLAB model, application or a validated comparison of different controls on identical equipment. |
| Task 3: IoT Building Model row | Build at least a one-floor building model with rooftop PV; connect ESP32, sensors, relays and electrical loads; connect to the platform and test three operating scenarios. | Working model and live demonstration. | Minimum physical scope is now explicit. Hardware specifications, sensor/channel mapping, control constraints and the three scenario definitions remain absent. Workbook S0–S3 must not be assumed to be these hardware scenarios. |

**Technology clarification (user-confirmed, 2026-10-26):** the Task 2 screenshot explicitly names MATLAB. The user has since confirmed that alternative tools are permitted and authorized Python/FastAPI and React/TypeScript as specified. This resolves the technology choice for this project through user authorization; permission was not verified from the screenshot.

The task rows show date ranges 10/10–17/10, 17/10–31/10 and 31/10–27/11, with no year. The last range is labelled “Three Weeks,” although the printed dates span 27 days. Preserve the screenshot wording; do not infer current deadlines or correct the schedule silently.

### Design: `reference/Chamchuri 5 Smart Energy Dashboard.png`

- Visual direction matches the specification: dark navy sidebar, pale background, white bordered cards, dark blue type, rounded controls; solar orange, grid blue, battery/management teal, building demand navy. Active navigation has a teal accent. Use the appearance as a reference, with accessible labels and consistent units.
- Visible navigation: Overview, Load Analysis, Solar PV, Battery, Scenarios, Economics and Settings. The repository specification groups these differently and additionally requires Live Loads and location comparison; the image does not establish those behaviors.
- Main panels: date/scenario selection and Run simulation; five power/cost cards; Power profile; Energy flow; Before vs after management; Battery operation with SOC and signed charge/discharge; Management controls; Scenario comparison. A dispatch-schedule action is also shown. Keep Overview focused as required by the specification; detailed controls can live on their dedicated pages.
- The image explicitly labels itself **Simulation**, **Illustrative simulation**, and **Historical simulation · Hourly resolution · Currency: THB**. Its numeric examples are not project measurements, API responses, or baseline checkpoints. The top cards' 420 kW load, 60 kW solar, 310 kW import and 50 kW battery discharge form an illustrative balance only.
- Concrete mismatch: the Power profile shades **17:00–21:00** as the peak tariff period. Baseline workbook TOU is Monday–Friday **09:00–22:00** (`T1_Inputs!B20:B21`, `Calc_Hourly!D2`). Future charts must derive shading from the selected tariff/calendar, not copy the image.
- Concrete mismatch: Scenario comparison shows annual bills of **5,760,000 / 4,620,000 / 3,720,000 / 3,240,000 THB**, with a “PV + Battery + EMS” row. These differ from workbook results below and must not become validation targets. The image's 20/94.25 kWp and 200 kWh/100 kW labels happen to match workbook equipment assumptions; they do not verify them.
- “Instantaneous” labels on power cards conflict with the historical hourly-average source resolution. Display hourly-average power for workbook replay/simulation; reserve instantaneous labels for hardware that supports them. The sample date 29 Apr 2019 is a display example, not a required default.
- Auto EMS, load shifting, the illustrated 350 kW peak limit, SOC 68%, managed-load curves and savings are illustrative controls/results. No operating windows, task energy, device constraints or optimized dispatch are supplied. Do not invent flexible-load behavior or copy the implied savings. Equipment benefits and control benefits need separate comparisons on identical equipment.
- The reference only shows a populated simulation screen. Loading, empty, error, stale, offline, device acknowledgment and hardware/demo/replay states still come from the specification and need later implementation; their presence cannot be inferred from this static image.

Source image SHA-256 values: assignment `194c5c933041b58525a9962ec563213ea281076e1ba7786ce6d160e5271b045f`; dashboard `154be7ac070d601d9e99b1f0cb8023c13b5673453041aee6fff71e593bbf4dfe`.

## Worksheet map

Ranges are stored worksheet dimensions; some include formatting or empty cells.

| Sheet | Range | Role and important references |
| --- | --- | --- |
| `Data_Quality` | A1:J136 | Building quality B6:E8; floor counts B12:J18; component summaries A32:E136; provenance caveats A22:A29. |
| `Hourly_Load` | A1:T8761 | Authoritative supplied hourly building/floor totals and source flags; headers A1:T1. |
| `Factors` | A1:F60 | Annual load statistics B4:B18; floor peaks B22:B28; other floor/monthly operating factors. |
| `T1_Summary` | A1:C29 | Before-PV load/bill and existing-PV summary B4:B20; source qualifications A24:A29. |
| `Tariff_Cost` | A1:L54 | Monthly no-PV bills A6:L17, S0 bills A24:L35, annual totals rows 18/36, savings row 54. |
| `Profiles` | A1:H104 | Weekday/weekend profiles with PV and sampled load-duration curve. |
| `24h_Profile` | A1:J35 | Average hourly building/floor load profile. |
| `Day_Curves` | A1:E94 | Selected/representative daily load, energy and duration curves. |
| `Monthly_AC_Summary` | A1:E21 | Pasted monthly AC/building energy B5:C16; annual AC B17, share D17. Not hourly AC data. |
| `AC_By_Floor` | A1:C13 | Pasted annual floor AC energy B4:B10; total B11; monthly reconciliation B13. |
| `Scenario_Results` | A1:AA33 | S0–S3 comparison B4:E23; incremental battery F4:F23; cash flows B27:AA31. |
| `PV_From_SheetFinal` | A1:N80 | Roof sizing B5:B11, switches B12:B13; existing profile B17:M40; new profile B48:M71. |
| `T1_Summary_After` | A1:F37 | Secondary comparison; 44 formulas reference external workbook `[1]`, not the local engine. |
| `Export_Sensitivity` | A1:AA17 | Alternative export price B5; results B9:K11; cash flows B14:AA17. |
| `Sizing_Sweep` | A1:L41 | Static PV-size snapshot A7:L16; battery-size/threshold snapshot A20:H39. Does not recalculate. |
| `T1_Inputs` | A1:C26 | Existing PV, transformer/load assumptions, tariff and TOU hours. |
| `Strategy_Inputs` | A1:C33 | Added PV, battery, dispatch, export, finance; derived energy limits B29:B33. |
| `Dispatch` | A1:Y8761 | Hourly S0 F:H, S1 I:K, S2 L:R, S3 S:Y; battery SOC is stored energy in kWh. |
| `Calc_Hourly` | A1:J8761 | Existing-PV load balance and weekday/TOU classification. |
| `PV_Hourly` | A1:E8761 | Provisional profile B, active existing/new shapes C/E, existing PV output D. |
| `PVGIS_Monthly` | A1:P31 | Inactive reference/fallback solar estimate; source B3, monthly data C10:G21, empty measured-PV column M. |
| `Monthly_Energy` | A1:H18 | Monthly load totals D4:D15, annual D16, days/averages. |
| `Daily_Energy` | A1:K369 | 365 daily building/floor energy records A2:K366; interval explanation A369. |
| `Scen_Monthly` | A1:U19 | Monthly scenario imports, peaks, exports and bills rows 5:16; totals row 17; S0 reconciliation E19. |
| `Start_Here` | A1:D60 | Reading guide, results and open points; scenario definitions B49, units B51, trust B52. |
| `Change_Log` | A1:E35 | Profile changes and cached checkpoints; replacement/orientation alternatives B32:B35 are static claims. |
| `Solar_Savings` | A1:D28 | Existing PV production/use, savings B5:B19, sensitivity table B23:D26. |
| `Solar_Inputs` | A1:G28 | Monthly solar/load cross-check B11:G23; simplified monthly self-consumption. |

## Load, time and quality

| Data | Exact mapping | Interpretation |
| --- | --- | --- |
| Timestamp | `Hourly_Load!A2:A8761` | Excel serial dates, 1900 date system; 2019-01-01 00:00 through 2019-12-31 23:00. |
| Derived calendar | `Hourly_Load!B2:D8761` | Date, hour 0–23, month 1–12. |
| Building power | `Hourly_Load!E2:E8761` | kW; workbook treats values as hourly averages (`Start_Here!B51`, `Daily_Energy!A369`), so each row contributes power × 1 hour in kWh. Upstream measurement aggregation cannot be checked. |
| Building quality | `Hourly_Load!F2:F8761` | `all_orig` only if all seven floor-total flags are `orig2019`; otherwise `mixed` (formula F2). |
| Floor power | `Hourly_Load!G/I/K/M/O/Q/S`, rows 2:8761 | Floors 1–7, total kW. |
| Floor quality | `Hourly_Load!H/J/L/N/P/R/T`, rows 2:8761 | Corresponding floor-total source flags. |

No timezone is encoded. Bangkok local time (`Asia/Bangkok`) is a proposed interpretation from the site, not verified timestamp metadata. Preserve the original wall times and require explicit timezone metadata at import; do not use the developer machine's Cairo timezone. PV profile rows explicitly mean hour-start intervals 0–1 through 23–24 (`PV_From_SheetFinal!A2`); the upstream load interval-label convention is not independently documented.

Flags: `orig2019` = source-labelled original reading, `interp` = interpolation, `pattern` = typical-pattern fill, `from2018` = borrowed 2018 value (`Data_Quality!A22`). Exact fill procedures and original gaps cannot be reconstructed from this workbook.

| Floor | Original hours | Interpolation | Pattern | From 2018 | Reference |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 | 8,750 | 8 | 0 | 2 | `Data_Quality!B12:E12` |
| 2 | 8,263 | 13 | 482 | 2 | `Data_Quality!B13:E13` |
| 3 | 7,759 | 21 | 815 | 165 | `Data_Quality!B14:E14` |
| 4 | 6,227 | 20 | 2,511 | 2 | `Data_Quality!B15:E15` |
| 5 | 7,280 | 34 | 1,444 | 2 | `Data_Quality!B16:E16` |
| 6 | 6,686 | 21 | 382 | 1,671 | `Data_Quality!B17:E17` |
| 7 | 8,239 | 16 | 503 | 2 | `Data_Quality!B18:E18` |

Building: 4,005 all-original hours versus 4,755 mixed hours (54.2808% mixed; `Data_Quality!B6:C8`). Mixed hours contain 1,138.724199 MWh, or 52.1407% of total energy (`D7:E7`). **This is not the amount of filled energy.** Summing filled floor energy `I12:I18` gives 164.983223 MWh, or 7.55436% of building energy; the ~7.6% note in `T1_Summary!A24` uses this different denominator/aggregation.

AC is supported only by pasted monthly and annual summaries: 1,203.145706 MWh/year, 55.09045% of building energy (`Monthly_AC_Summary!B17:D17`); floor AC total reconciles (`AC_By_Floor!B11:B13`). Component quality summaries exist in `Data_Quality!A32:E136`, but no hourly AC/light/plug series is supplied. Appliance-level measurements, flexibility, and hourly AC control cannot be inferred. Elevators/exit signs are described as unmetered in `T1_Summary!A28`; its paper-derived percentage is not independently verified.

## PV and site assumptions

- Active source: `PV_From_SheetFinal!B13 = 1`; new-array profile switch `B12 = 1` (as supplied). `PVGIS_Monthly!B5 = 1` does **not** override that active source.
- Existing/new profiles: `PV_From_SheetFinal!B17:M40` / `B48:M71`, 24 intervals × 12 months, **Wh per kWp per hour**. `PV_Hourly!C2` / `E2` divide by 1,000 and repeat the month's typical day over all matching 2019 dates. For these one-hour intervals, that gives average kW/kWp. This is an estimate without daily weather variation, not measured or historical hourly PV.
- Existing capacity: 20 kWp (`T1_Inputs!B3`), estimated from imagery with stated ±25% uncertainty (`Strategy_Inputs!C5`). The underlying rooftop/satellite image is not supplied; the dashboard mockup does not verify capacity.
- New capacity: 74.25 kWp (`PV_From_SheetFinal!B10`), 135 × 0.55 kW modules (`B8:B9`); total 94.25 kWp (`Strategy_Inputs!B32`). The model **adds** the new array while retaining the existing 20 kWp. Replacement is an unconfirmed alternative (`Change_Log!B32`).
- Roof/module areas: 500 / 350 / 2.6 m² (`PV_From_SheetFinal!B5:B7`). Module count uses `ROUND(350/2.6,0)`, not floor division: 135 modules occupy 351 m², 1 m² above the stated usable module area. Roof layout, access, setbacks, structure and inverter capacity are not established. Reproduce rounding for baseline; flag physical feasibility separately.
- Specific yields: existing 1,395.435 and new 1,262.06 kWh/kWp/year (`PV_From_SheetFinal!N43`, `N74`); new-only production 93,707.955 kWh/year (`B80`), existing 27,908.7 (`B79`). Combined production is 121,616.655 kWh/year.
- Site text: Chamchuri 5, Bangkok, approximate 13.74 N / 100.53 E (`T1_Inputs!A12`). Earlier PVGIS run uses 13.738 / 100.529, ERA5, crystalline silicon, 1 kWp, 35° tilt, azimuth 0 meaning south, 14% system loss (`PVGIS_Monthly!B3`). Those settings belong to the fallback, not verified metadata for the active Sheet_final profiles. Dataset years, API version/date, active-array tilt/losses and AC/DC basis are absent.
- Active-profile orientation is unresolved: new azimuth 0 versus existing 180 is reported in `PV_From_SheetFinal!D12`, `Start_Here!B58`. The possible Global Solar Atlas convention and ~10% effect are workbook claims, not verified facts. Switch B12=2 substitutes the existing shape; it is not a physical orientation optimizer.
- `PVGIS_Monthly!M10:M21` has no measured PV entries. Its L column actually follows the active hourly model despite the PVGIS-based header; N uses L as denominator. Preserve source identity rather than calling these active values PVGIS measurements.

## Tariff, equipment and finance

Rates below are supplied/assumed workbook inputs, **not independently verified current tariffs**. The workbook applies them to 2019 load “as if billed today” (`T1_Inputs!A13`); an exact valuation date and Ft price period are missing.

| Assumption | Value | Cell(s) |
| --- | --- | --- |
| Demand charge | 132.93 THB/kW/month, highest on-peak hourly average | `T1_Inputs!B14` |
| On/off-peak energy | 4.20 / 2.65 THB/kWh | `T1_Inputs!B15:B16` |
| Service / Ft / VAT | 312.24 THB/month / 0.1623 THB/kWh / 7% | `T1_Inputs!B17:B19` |
| On-peak | Monday–Friday, 09:00 inclusive–22:00 exclusive | `T1_Inputs!B20:B21`; `Calc_Hourly!D2` |
| Export payment | 2.20 THB/kWh | `Strategy_Inputs!B22` |
| Transformer / PF | Assumed 1,250 kVA / 0.9 | `T1_Inputs!B8:B9`; `T1_Summary!A25` |
| Connected load / area | Placeholder 1,170 kW / 11,700 m² | `T1_Inputs!B10:B11`; `T1_Summary!A25` |
| Added PV capex / O&M | Assumed 26,000 THB/kWp / 260 THB/kWp/year | `Strategy_Inputs!B7:B8` |
| Battery energy / power | Candidate 200 kWh / 100 kW | `Strategy_Inputs!B10:B11` |
| Round-trip / one-way efficiency | Assumed 0.90 / sqrt(0.90) = 0.9486832981 | `Strategy_Inputs!B12`, `B29` |
| DoD / minimum / maximum energy | 90% / 20 / 200 kWh | `Strategy_Inputs!B13`, `B30:B31` |
| Battery capex / annual O&M | Assumed 14,000 THB/kWh / 1.5% of capex | `Strategy_Inputs!B14:B15` |
| Replacement | Year 12; 60% of original battery capex = 1,680,000 THB | `Strategy_Inputs!B16:B17`; `Scenario_Results!D23` |
| Discharge threshold | 0 kW, on-peak only | `Strategy_Inputs!B19` |
| Off-peak grid charging / target | Enabled (1) / full usable range (1), target 200 kWh | `Strategy_Inputs!B20:B21`, `B33` |
| Discount / escalation / degradation | Assumed 7% / 2% yearly / 0.5% yearly | `Strategy_Inputs!B24:B26` |
| Horizon | 20 years, labelled maximum 25 | `Strategy_Inputs!B27` |

Monthly bill formula (`Scen_Monthly!F5`, repeated for each scenario):

`(monthly_onpeak_max_kW * demand_rate + onpeak_kWh * onpeak_rate + offpeak_kWh * offpeak_rate + service + imported_kWh * Ft) * (1 + VAT) - exported_kWh * export_price`.

Export revenue is subtracted **after** VAT. Public holidays are treated as ordinary weekdays; no holiday list is present. Actual tariff category, connection/export permission and real bills are missing. Hourly maxima cannot reproduce 15-minute billing demand (`T1_Inputs!A23`); error magnitude is not established.

Battery dispatch is sequential, not optimized: off-peak grid charging takes priority, otherwise charge from PV surplus; discharge on-peak above the threshold, constrained by power and stored energy. See first-hour `Dispatch!N2:P2` / `U2:W2`, recurrence `N3:P3` / `U3:W3`, and grid/export `Q2:R2` / `X2:Y2`. Charge/discharge powers are on the AC bus; implicit time step is one hour. Battery export is not targeted; residual surplus is exported without an explicit connection limit or curtailment model.

**Terminal-energy limitation:** initial stored energy is 20 kWh (embedded in first-hour formulas), while both batteries finish at 200 kWh (`Dispatch!P8761`, `W8761`). There is no terminal energy credit/equalization. Reproduce this baseline, then evaluate fair terminal conditions separately. Full-cycle count is AC discharge divided by 180 kWh usable energy (`Scenario_Results!D11`), a workbook convention rather than cell-side throughput.

Finance: new-equipment capex only; year-one benefit = gross bill saving minus incremental O&M; payback = capex / year-one net benefit (`Scenario_Results!C17:C20`). For year y ≥ 1, cash flow = `saving * ((1+escalation)*(1-degradation))^(y-1) - O&M*(1+escalation)^(y-1) - replacement_if_year_y`. Capex is year 0; benefits are year-end; replacement occurs once in year 12. Degradation applies to the entire saving, including battery-only savings; annual dispatch is not rerun for degradation. No separate salvage/tax/financing model is encoded in these cash-flow formulas.

## Baseline outputs Python must reproduce

Primary authoritative comparison: `Scenario_Results`, not the externally linked secondary summary. S0 already includes existing PV. “Before any PV” is a separate reference, not S0.

Load checkpoints: `Factors!B4` = 2,183,946.150447156 kWh; `B5` = 249.308921284 kW average; `B6` = 843.851986245 kW peak; `B8` = 42.284423596 kW minimum; `B9` = 0.2954415293 load factor. Monthly energy references: `Monthly_Energy!D4:D15`; annual `D16`. No-PV bill: `Tariff_Cost!K18` = 10,047,287.013682082 THB. Existing-PV saving: `Solar_Savings!B14` = 130,223.547082696 THB/year.

Each table value maps to its scenario column plus the listed row in **`Scenario_Results`**. Values are rounded for readability; comparisons should use full cached precision.

| Metric (row) | S0 (B) | S1 added PV (C) | S2 added PV + battery (D) | S3 existing PV + battery (E) |
| --- | ---: | ---: | ---: | ---: |
| PV capacity, kWp (5) | 20 | 94.25 | 94.25 | 20 |
| Battery, kWh (6) | 0 | 0 | 200 | 200 |
| PV production, kWh/year (8) | 27,908.700000 | 121,616.655000 | 121,616.655000 | 27,908.700000 |
| Export, kWh/year (9) | 0 | 6.529478 | 6.529478 | 0 |
| Battery discharge, kWh/year (10) | 0 | 0 | 44,569.141342 | 44,569.141342 |
| Grid import, kWh/year (12) | 2,156,037.450447 | 2,062,336.024926 | 2,067,477.888401 | 2,161,179.313923 |
| Annual maximum on-peak demand, kW (13) | 834.191986 | 798.923236 | 798.923236 | 834.191986 |
| Annual bill, THB (14) | 9,917,063.466599 | 9,480,521.285668 | 9,409,067.949083 | 9,846,974.693097 |
| Gross saving vs S0, THB/year (15) | 0 | 436,542.180932 | 507,995.517516 | 70,088.773503 |
| New capex, THB (17) | 0 | 1,930,500 | 4,730,500 | 2,800,000 |
| Incremental O&M, THB/year (18) | 0 | 19,305 | 61,305 | 42,000 |
| Year-one net benefit, THB (19) | 0 | 417,237.180932 | 446,690.517516 | 28,088.773503 |
| Simple payback, years (20) | — | 4.626865 | 10.590106 | 99.683954 |
| NPV, THB (21) | 0 | 3,002,287.492356 | -214,765.648609 | -3,233,215.715801 |
| IRR (22) | — | 22.586493% | 6.403552% | n/a |

Incremental battery S2−S1: saving 71,453.336584626 THB/year (`F15`), net benefit 29,453.336584626 (`F19`), payback 95.065630 years (`F20`), NPV −3,217,053.140965159 THB (`F21`), IRR `n/a` (`F22`). The battery does not reduce the annual maximum in this baseline, but can reduce some monthly peaks; never derive annual demand charges from one annual maximum.

Further targets: all monthly scenario blocks `Scen_Monthly!B5:U16`; cash flows `Scenario_Results!B28:V31` for years 0–20; battery cycles `D11:E11` = 247.606340791; initial/final SOC as above. Zero-export-price sensitivity: `Export_Sensitivity!F9` payback 4.627024040 years and `H9` NPV 3,002,117.347781619 THB for S1. This sensitivity changes payment only, **not** dispatch or physical export permission (`A2`); it does not implement an export ban.

## Inconsistencies and remaining limits

1. Assignment/design images have been reviewed. On 2026-10-26 the user confirmed alternative tools are permitted and authorized the repository stack; this is user-confirmed authorization, not screenshot evidence. Three hardware scenario definitions remain unspecified. Missing upstream files still prevent independent measurement, fill-method, and original PV provenance validation.
2. `T1_Summary_After!C6`, `D6`, `B18`, etc. reference `[1]Source_Values` / `[1]Monthly`. The package links to `Chamchuri5_After_Expansion_Summary.xlsx` under Downloads; that file is not supplied. Cached values broadly agree with local results, but refresh portability is unsupported. Do not open external links or use this sheet as the calculation source.
3. `Scenario_Results!C21:F22` uses ranges ending at Z (year 24), although cash flows extend to AA (year 25) and B27 allows 25 years. Current 20-year outputs are unaffected; year-25 calculations would omit the final cash flow. `Export_Sensitivity!H9` includes AA, so the sheets would diverge at a 25-year horizon. Preserve/report the baseline and fix this explicitly in a later corrected mode.
4. `Solar_Savings!C23` uses fallback PVGIS yield 1,399.48, while `A28` says the middle column is Sheet_final yield (active yield is 1,395.435). The sensitivity caption is stale. `T1_Inputs!A7` also mixes old/new profile instructions.
5. `Solar_Inputs!D11:D22` uses monthly `MIN(load, PV)`; it is not a general hourly self-consumption calculation. It happens to agree for the existing 20 kWp case, which has zero hourly export. Use the hourly balance for expanded systems.
6. `T1_Summary_After!A37` compares the 42 kW minimum to a stated whole-plant peak “about” that size. Treat this as commentary, not a validated inverter/plant peak constraint.
7. Assumed module rounding, equipment retention, azimuth, tariff calendar, price period, battery terminal energy, equipment prices and lifetime all need explicit treatment. None blocks reproducing the supplied baseline; several block physical/economic recommendations.
8. `Sizing_Sweep` and `Change_Log!B32:B33` alternative cases are static snapshots, not rerunnable optimization evidence. `Scenario_Results!E22:F22` stores `n/a`; do not substitute a fabricated IRR. Paybacks exceeding the horizon are workbook ratios, not recovery within the analysis period.
9. No flexible-load operating constraints, device specifications, ESP32 protocol, hardware telemetry, FX snapshot, API credentials, or current API outputs are supplied. These belong to later milestones. Original THB values must remain authoritative.

Milestone 2 follow-up: the independent financial solver found unique negative
IRR roots for S3 and S2−S1 despite their cached `n/a` values. The baseline
guess-based outputs remain unresolved, with mathematical roots recorded as
separate diagnostics; `n/a` must not be interpreted as proof of no root. See
`baseline-issues.md` and `milestone-2-results.md` for implementation findings.

## Checks performed

All checks used read-only source access and temporary standard-library inspection code; no dependencies were installed.

| Check | Observed result |
| --- | --- |
| Assignment and dashboard images | Both opened at original resolution and visually inspected. Task requirements and illustrative UI panels recorded above; MATLAB stack conflict, unspecified hardware scenarios, tariff-shading and result-number mismatches identified. No working UI was built or tested. |
| Original source preservation | Workbook SHA-256 still matches the initial audit; image hashes recorded and unchanged after the documentation update. |
| XLSX ZIP integrity / cached Excel error cells | Archive passed CRC check; no cells of error type found. This does not validate all formulas. |
| Timestamp continuity/uniqueness | 8,760 consecutive hourly positions, no gaps or duplicates; Excel floating-point deviation < 8.2e-10 hours from the hourly grid. |
| Load presence | No blank values in `Hourly_Load!A2:T8761`. |
| Building versus seven floor totals | Maximum absolute residual 2.05e-12 kW. |
| Annual/monthly energy | Direct hourly total 2,183,946.150447155 kWh; all 12 monthly sums match cached `Monthly_Energy!D4:D15` at inspected precision. |
| Quality counts | Recounted building/floor labels match the quality table; derived filled-floor energy share is 7.55436%. |
| Active PV profile lookup | All 8,760 existing and new shape values match their month/hour table values divided by 1,000. |
| TOU classification | All 8,760 flags match Monday–Friday 09:00–21:59 logic. Holidays intentionally not included. |
| Four scenario hourly balances | Maximum residual 1.14e-13 kW using cached load/PV/charge/discharge/import/export. |
| Both battery trajectories | Cached charge/discharge ≤100 kW, energy within 20–200 kWh, no simultaneous charge/discharge; SOC recurrence residual zero at inspected precision. Initial energy 20; final 200 kWh. |
| All 48 scenario monthly bills | Recomputed from cached hourly grid data and supplied rates; maximum difference 5.83e-10 THB. |
| Four NPV outputs | Discounted cached year 0–20 cash flows; maximum difference 4.66e-10 THB. IRR was inspected, not independently solved. |

These are audit cross-checks, not a finished independent dispatch/finance implementation. Full formula recalculation, all input-switch alternatives, sizing sweeps, application compliance with the screenshots, and external-data validity remain untested.

## Smallest practical structure and next milestone

This was the proposed structure at milestone 1. Milestone 2 implements the
importer, calculation engine, reconciliation CLI and tests; endpoints and
frontend remain deferred. See `README.md` for the current files and commands.

```text
docs/                       # specification, methodology, source audit
data/raw/                   # original XLSX, immutable
data/processed/             # generated normalized data + provenance, later
reference/                  # supplied assignment and UI images, immutable
backend/
  app/
    workbook.py             # explicit sheet mappings, metadata, quality flags
    calculations.py         # load, PV, dispatch, tariff and finance functions
    main.py                 # thin FastAPI endpoints, added in milestone 3
  tests/                    # workbook reconciliation + physical invariants
  pyproject.toml
frontend/                   # React + TypeScript, added in milestone 3
.env.example                # required configuration, no secrets, when needed
README.md                   # reproducible commands and limitations
```

No database, separate Node backend, worker, or live API integration is needed for baseline reproduction. Keep these modules small; split only when the code warrants it.

**Next milestone: reproduce the baseline Excel model in Python.** Import the supplied workbook with explicit source/units/time metadata and retained flags; reproduce monthly/annual load, both active PV profiles, S0–S3 sequential dispatch, monthly tariff bills, cash flows and financial outputs. Compare with the exact checkpoint ranges above, with proposed absolute tolerances of 1e-6 kW, 1e-5 kWh and 0.01 THB; document payback/IRR solver tolerances separately. Test meaningful balance, monthly peak, efficiency, power/SOC, terminal-energy and no-simultaneous-operation behavior. Keep workbook compatibility separate from documented corrections; do not silently fix baseline assumptions. End with a runnable reconciliation command and documented discrepancies, before UI/API work.

Data flow: immutable workbook → mapped hourly load/flags + PV tables + scenario assumptions → Python energy/dispatch → monthly tariff → annual savings/cash flows → reconciliation report. FastAPI and the Overview UI attach to this validated path in milestone 3.

To inspect milestone 1, use this document's workbook sheet/cell references
without saving changes to the original. The milestone 2 reconciliation command
and results are now documented in `README.md` and `milestone-2-results.md`.
