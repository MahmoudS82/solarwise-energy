# Milestone 3 — baseline FastAPI and Overview

Completed 2026-10-26. Local repository implementation; no hosted deployment.
The original workbook and reference images are unchanged. The milestone-2
calculation engine, importer and reconciliation rules remain unchanged.

## Requirements recorded before implementation

`project-spec.md`, `calculation-methodology.md` and `pv-assets-proposal.md`
now specify separate existing-rooftop, added-rooftop and ground-plant assets,
per-asset design/source/costs, independent roof/land constraints, scenario
snapshots and both selectable ground-plant connection modes.

Behind-building-meter generation participates in that meter's self-consumption,
battery and surplus/export balance. Separate-export-meter generation earns its
own sales and cannot reduce building imports or demand charges. The future
**Connection mode** selector must invalidate/recompute results and preserve
scenario isolation. Meter sales, building bill, plant operating costs and
combined expenditure have separate ledgers; behind-meter export credit is
never deducted twice. Sale terms and eligibility require explicit assumptions,
not inherited workbook tariffs or implied approval. Export limits produce
reported curtailment. Inverter clipping is a separate, source-aware loss.

These ground-plant features are requirements only. They were not implemented
inside the protected baseline, nor exposed through pretend working controls.

## Implemented slice and data flow

`Hourly_Load`/PV input tables → unchanged independent Python calculation →
read-only FastAPI adapter → Vite `/api` proxy → React/TypeScript Overview.
The API does not read cached engine outputs or the reconciliation JSON.

- `backend/app/main.py`: calculates at startup; exposes `/api/health` and
  `/api/overview?scenario=S0&date=2019-04-29`. Only S0–S3/date are accepted.
  Source failure/changes return 503, invalid/unsupported options 422, dates
  outside the source period 404. No POST simulation or device routes exist.
- Overview: selected day/scenario/hour, hourly-average load/PV/import/battery,
  full-day energy totals, profile and source-derived TOU shading, interval flow,
  battery energy/SOC, full-month bill components, full-2019 scenario comparison,
  separate rooftop identities and expandable floor-quality flags/provenance.
- Daily energy, monthly billing and annual economics are explicitly labelled
  separately. All totals and financial aggregation remain in Python. SVG/CSS
  chart/layout arithmetic and number formatting are frontend presentation.
- Source timezone assumptions, PV estimates, filled data and retained baseline
  limitations are visible. No image-reference numbers are used as results.
- Loading, empty, failed-request/retry, source-changed/stale and offline/reconnect
  states are implemented. Retained prior results identify their actual date
  and scenario; missing dates clear old totals.
- Built-in scenario assumptions have independent hashes and read-only snapshots.
  This is not custom scenario storage/editing. Ground plant is not configured;
  plant revenue/costs are null/not applicable rather than invented numbers,
  and combined energy expenditure is explicitly the building bill only.

## Verification performed

| Check | Result |
| --- | --- |
| Full milestone-2 reconciliation | PASS: 175,913 comparisons, all 48 monthly scenario bills; no baseline output regressions |
| All Python tests | PASS: 21 tests (15 baseline, 6 API) |
| API accounting/period checks | All 4 scenarios × 12 full-month bills match the engine; annual bills unchanged |
| API boundaries | Invalid scenario/date/options rejected; empty dates, unavailable/changed source explicit; POST/device commands absent |
| Scenario/source isolation | Separate snapshot IDs; returned JSON edits do not mutate other scenarios; source hash and floor flags retained |
| Frontend build | PASS: TypeScript check and Vite production build |
| Browser checks | PASS: 10 recorded checks against actual FastAPI data, including S0/S2, hour selection and quality inspection |
| UI failure-state checks | Loading and empty use delayed/actual responses; source-change/error are explicit test mocks; browser offline/reconnect and real retry recovery passed |
| Desktop/mobile inspection | Screenshots visually inspected; 1512px desktop and 390px mobile; no horizontal page overflow at 390px |
| Production bundle | Browser suite passed against Vite preview on port 4173 as well as initial development checks on 5173 |
| Dependencies | `pip check` passed; existing Chrome used for Playwright, no browser download |
| Original sources | Workbook and both image SHA-256 hashes match `source-audit.md` |

Python baseline tolerances remain unchanged: 1e-6 kW/kWp/kW-per-kWp,
1e-5 kWh, 0.01 THB, 1e-8 fractions, 1e-7 years/IRR rates. Maximum observed
monthly scenario bill difference remains 5.82e-10 THB; annual monetary
difference remains at most 2.56e-8 THB.

Browser artifacts: `frontend/test-results/browser-checks.json`,
`overview-desktop.png`, `overview-mobile.png` (generated, ignored).
Numeric reconciliation: `data/processed/reconciliation.json` (generated).
Reproduction commands and optional configuration are in `README.md` and
`.env.example`. Local QA servers are stopped after verification.

## Remaining scope and next milestone

The Overview is the only implemented page. Planned sidebar entries are
noninteractive labels. This local slice has no authentication, hosted service,
custom saved scenarios, editable design/dispatch, ground-plant simulation,
PVGIS, FX or device control. Full-year results use supplied workbook finance
and tariff assumptions, including documented baseline limitations.

Recommended next milestone: implement the documented versioned scenario
snapshots and ground asset, then both connection modes and per-meter energy/
cost/curtailment tests before enabling their selector. Obtain or explicitly
label hypothetical ground design, production, export-limit, cost and sale-term
inputs. Neither topology nor any sale agreement is assumed approved.
