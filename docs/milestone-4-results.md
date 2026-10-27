# Milestone 4 — sequential delivery

## 4A completion gate (before 4B implementation)

4A was implemented and verified first: SQLite scenarios, immutable input/source
revision snapshots, optimistic revision checks, persisted results linked to their
input revision/engine/source, create-from-S0–S3, edit/save/reopen/recalculate,
stale result guards, and a dedicated Scenarios & EMS editor. Built-ins remain
read-only and the baseline engine/importer/reconciliation were not changed.

Before starting 4B, four focused Python tests passed, including a new FastAPI
application reopening the same SQLite file, result persistence after restart,
scenario isolation, stale-result rejection, concurrent-edit conflicts, source
mismatch and protected built-in writes. TypeScript/Vite build passed. A real
Chrome browser test passed create/edit/save/stale/recalculate/reload/reopen;
the 4A screenshot was visually inspected (`frontend/test-results/scenarios-4a.png`).

No new dependencies were needed; SQLite is from Python's standard library.
Only after this gate was passed did ground-plant implementation begin.

## 4B delivered behavior

Completed 2026-10-26 as a separate `custom_metered_simulation` path. Protected
`workbook_baseline`, source importer, calculation functions and reconciliation
targets remain unchanged. The Overview's ground status/link now correctly says
it is not configured in protected baselines and directs users to custom scenarios.

- Separate existing-rooftop, added-rooftop and ground-plant identities;
  independently saved enablement. Roof profiles retain source/unknown metadata.
- Ground capacity/count consistency, site/fixed timezone/tilt/orientation,
  independent land/layout inputs, inverter limit and connection-mode selector.
- Shared building-meter export cap after battery dispatch; separate plant-meter
  export limit; per-asset curtailment and separate known/unknown inverter clipping.
- Full-year CSV imports with explicit-offset UTC alignment, nonnegative finite
  average kW/kWp, retained quality flags/raw content, immutable source hashes,
  design matching and no repeated losses/clipping. No rooftop fallback.
- Explicit hypothetical development generator; simulation/measurement declarations
  are source-labelled. No PVGIS data or measured ground results are fabricated.
- Monthly/annual import charges, building bill/export credit, plant gross sales/
  sales tax/net revenue, operating costs and combined expenditure. Known money
  inputs enable lifecycle metrics under the saved workbook finance assumptions;
  missing inputs keep physical results but null affected financial outputs.
- Version/source/engine-bound results persist in SQLite across restarts. Saved
  input changes, mode changes or new source IDs make previous results stale.
  Concurrent revision conflicts return 409 rather than overwrite another edit.
- Dedicated Scenarios & EMS editor with saved lists, production controls,
  physical and financial summaries, monthly/asset tables and inspectable assumptions.
  Unsaved drafts are clearly distinct from saved/calculated revisions.

Data flow: protected input import → independent custom snapshot + immutable
production reference → `metered.py` → per-meter/asset energy and money ledgers →
SQLite result tagged with revision/source/engine → React scenario workspace.
No physical command endpoint was added. No dependency was added in milestone 4.

## Verification performed

| Check | Observed result |
| --- | --- |
| Protected baseline reconciliation | PASS: 175,913 comparisons, all 48 monthly scenario bills; no numerical S0–S3 changes |
| Python suite | PASS: 35 tests (15 baseline, 6 baseline API, 5 custom persistence, 9 ground) |
| Save/restart/reopen/isolation | PASS: new application opens same SQLite database and persisted results; distinct scenarios/revisions remain isolated |
| Revision/source/schema boundaries | PASS: stale retrieval, conflicting saves/calculation revisions, changed workbook, legacy schema-1 calculation/explicit upgrade, protected built-ins |
| Separate export meter | PASS: every building import/charge/discharge/stored-energy/export interval and all monthly demand charges/bills match the plant-disabled case |
| Shared meter / no double credit | PASS: aggregate export never exceeds shared cap; direct use/charging/export/curtailment sum per asset; behind-meter revenue is not deducted a second time |
| Zero export / disabled plant | PASS: separate zero cap exports zero and curtails available output; shared zero cap exports zero; disabled incomplete ground asset reproduces the rooftop case |
| Battery and interval conservation | PASS: custom engine checks every interval, energy recurrence, power/energy bounds, no simultaneous operation and per-asset allocations |
| Missing money | PASS: physical plant exports available with missing price/costs; affected revenue/cost/combined/lifecycle outputs null, known separate-mode building bill retained |
| Production import integrity | PASS: all UTC instants/flags validated; gaps, duplicates, missing offsets, NaN and source/design/clipping mismatch rejected; stored source corruption detected |
| Geometry / assumptions | PASS: module-capacity mismatch, inadequate land/pitch, missing applicable cap and unsupported evidence claims rejected |
| Frontend build | PASS: TypeScript and Vite production build |
| Baseline browser regression | PASS: 10 recorded existing Overview checks against live Python data, including empty/stale/offline/error recovery |
| 4A browser regression | PASS: create/edit/save/stale/recalculate/page reload/reopen, no runtime errors |
| 4B browser workflow | PASS: hypothetical source; missing economics; explicit costs; both modes; zero shared cap; validated CSV upload with included clipping; save/recalculate/reopen |
| Browser visual/responsive inspection | Desktop ground controls/results and full workspace inspected; 390px mobile test has no horizontal page overflow |
| Dependency/compilation checks | `pip check` and Python `compileall` passed |
| Original source preservation | Workbook and both reference-image hashes still match `source-audit.md` |

Baseline comparison tolerances remain 1e-6 kW/kWp, 1e-5 kWh and 0.01 THB
(other tolerances unchanged). Maximum baseline monthly-bill difference remains
5.82e-10 THB. Custom power/energy/cap/asset-allocation validation tolerance is
1e-6; simultaneous charge/discharge threshold is 1e-9 kW. Ground capacity/count
consistency tolerance is 1e-6 kWp. Complete-year intervals are exactly one hour.

Browser QA uses a separate database under `data/processed/`; names and imported
constant-profile files explicitly identify test simulations. The constant
night-time test profile only exercises file handling and meter logic: its
energy/financial outputs are **not project results or physical yield estimates**.
No ground-plant production/financial recommendation is claimed from these tests.

## Files, operation and limitations

- `backend/app/scenarios.py`: local revision/result/production persistence;
  `scenario_api.py`: isolated custom endpoints; `pv_assets.py`: design/production
  validation; `metered.py`: custom bus allocation, caps, ledgers and finance.
- `frontend/src/ScenarioView.tsx` and `GroundControls.tsx`: dedicated editor,
  source import and results; Overview remains focused on protected baselines.
- Exact setup/server/build/test commands, CSV contract and database backup/
  configuration are in `README.md`; the example environment file includes
  `CHAMCHURI_SCENARIO_DB`. Default user state is `data/local/scenarios.sqlite3`.
- Generated QA images: `scenarios-4a.png`, `scenarios-ground-desktop.png`,
  `scenarios-ground-mobile.png`, `scenarios-ground-controls.png`,
  `scenarios-ground-results.png` under ignored `frontend/test-results/`.

Current limits: one ground plant and one complete source year; fixed-offset
hypothetical clock; normalized AC-equivalent CSV input, not arbitrary-resolution
data or DC/inverter-efficiency modeling. Layout is area-only rectangular-row
validation, not shading/terrain/structural feasibility. Ground batteries,
auxiliary loads, virtual net metering, commissioned-but-disabled plant cost
liabilities, variable sale tariffs, detailed plant replacement/salvage/financing,
authentication and physical devices are not modeled. Disabled ground plant is
explicitly assumed unbuilt with incremental costs excluded. Rooftop design
metadata unavailable in the workbook stays unknown, and roof production still
uses explicit workbook tables. No external sale/connection eligibility is approved.

Next milestone: implement a PVGIS adapter using the validated immutable
production contract, with dataset/design/period metadata and tests for clipping,
time alignment and source status. Baseline load/economics views can also reuse
the existing Python path; FX and physical ESP32 integration remain separately scoped.
