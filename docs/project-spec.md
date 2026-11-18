# Chamchuri Energy Platform

## Purpose
Build an academic energy analysis and management platform for Chamchuri 5,
with separate existing rooftop, added rooftop and optional ground-mounted PV
assets, and optional battery storage. Ground-plant simulation is an isolated
custom mode; milestone-2 workbook baseline behavior must remain unchanged.

Task 2:
- Model building demand, PV production, grid exchange, and battery operation.
- Display power, energy, and costs.
- Compare energy management strategies before and after implementation.

Task 3:
- Connect an ESP32 building prototype.
- Display measured loads and support manual/automatic operation.

## Technology

User-confirmed authorization (2026-10-26): alternative tools are permitted for
the assignment; use Python/FastAPI and React/TypeScript below. This records the
user's confirmation, not a permission verified from the assignment screenshot.
- Frontend: React + TypeScript.
- Backend and calculation engine: Python + FastAPI.
- Do not use Streamlit.
- Select supporting libraries based on actual requirements.
- Keep the initial architecture simple.

## Sources
- Original Excel workbook in data/raw/.
- Assignment screenshot and UI reference in reference/.
- PVGIS for location-specific solar estimates.
- Currency API for THB, EGP, and USD conversion.
- ESP32 telemetry for Task 3, once hardware is specified.

Original files must remain unchanged.
Inspect the workbook before assuming its structure or calculations.

## Pages

### Overview
- Selected date range and scenario.
- Building demand, PV production, grid import/export.
- Battery state and operation when applicable.
- Energy and electricity cost summaries.
- Power profile and energy flow visualization.
- Keep the Overview compact: the source/quality/baseline detail panel was removed
  at the user's request. Source flags and assumptions remain in Python and saved
  records; Load Analysis retains its dedicated quality view.

### Load Analysis
- Daily, monthly, and annual demand/energy.
- Peak demand and load factor.
- Floor and air-conditioning analysis where supported by source data.
- Visible data-quality information.
- Milestone 7A: inclusive source-clock date ranges and multiple floor selection;
  energy, duration-weighted mean, coincident peak/time and load factor. Daily
  selected-floor profiles, monthly energy and full rectangular-step duration
  curve retain interval energy. Whole-building coincident peak and sum of
  individual floor maxima must be labelled separately, with selected-floor
  equivalents. Retain all original quality labels and explain count units.
- AC uses pasted whole-building monthly and floor annual source summaries only.
  No hourly AC, partial-month estimates or selected-floor monthly AC inference.

### Solar Explorer
- Maintain separate PV assets: existing rooftop, added rooftop, ground plant.
- Each asset owns its location/timezone, DC capacity, module count/rating,
  tilt, normalized orientation/convention, production source and metadata,
  inverter AC power, costs and enabled/disabled state. Unknowns remain null
  with a visible verification status, never inferred from another asset.
- Ground design includes land area, usable fraction, module dimensions,
  row spacing/pitch, setbacks, access, and the explicit layout/packing method.
  Rooftop area and ground land constraints are independent budgets.
- Select a location using coordinates or a map.
- Configure PV capacity, tilt, orientation, and system losses.
- Display annual, monthly, and hourly production.
- Compare two locations with identical system assumptions.
- Separate location comparison from orientation optimization.
- Preserve the original project location.
- Changing solar location must not automatically change building
  demand, tariff, or currency.
- Show source, dataset period, and assumptions.

### Scenarios and EMS
- Custom ground-plant scenarios have a clearly labelled **Connection mode**
  selector: **Behind the building meter** or **Separate export meter**.
  Both are simulation options, not evidence of approved connections/tariffs.
- Behind-meter production joins other PV on that meter, serves the building,
  then follows selected battery/surplus rules and the building export limit.
- Separate-meter production is sold independently at its own meter: it must
  not reduce building imports, monthly demand charges or the building bill.
- Save a versioned, complete assumptions snapshot per scenario, including
  asset enablement/design, connection mode, meter limits, prices and dispatch.
  Switching modes invalidates prior results and recalculates flows/economics;
  editing one scenario must not mutate another or the protected baseline.
- Simulation controls never issue physical device commands. Live Loads owns
  future acknowledged hardware commands in a separate flow.
- Existing PV.
- Expanded PV.
- PV with battery.
- Energy management applied to the same equipment.
- Separate equipment benefits from control benefits.
- Configure battery size, power, efficiency, and SOC limits.
- Compare basic dispatch against peak-targeted dispatch.
- Model flexible loads only with explicit operating constraints.
- Display dispatch schedules and before/after results.

### Economics
- Show building bill, building export credit, ground-plant sales revenue,
  plant operating costs and combined net energy expenditure as separate lines.
  In behind-meter mode any attributed plant share of building export credit
  is informational and must not be deducted a second time.
- Separate-meter sale prices have no default from the workbook's 2.20 THB/kWh.
  Require an explicit price/basis/currency/period and status (hypothetical,
  user-supplied, verified, or missing); connection eligibility is recorded
  separately. Missing economics remain unavailable, not silently zero.
- No virtual net metering, cross-meter credits or tariff approval is assumed.
- Account separately for inverter clipping and constrained-export curtailment;
  neither curtailed nor self-consumed energy earns an export sale twice.
- Electricity bill breakdown.
- Capital cost and operation/maintenance costs.
- Annual gross savings and net benefit.
- Simple payback, NPV, and IRR when meaningful.
- Cash-flow visualization.
- Display currency selection: THB, EGP, USD.
- Original Thai-project calculations remain in THB.
- Retain exchange-rate source/timestamp in backend snapshots/API and documentation;
  omit the verbose provider/date/rate/raw-provenance header at the user's request.
- Save the exchange rate used in exported results.

### Live Loads
- Clearly distinguish hardware, demo, and replay modes.
- ESP32 connection status and last reading time.
- Total power and accumulated energy.
- Voltage, current, and PF only when available from hardware.
- Individual load measurements only when individually measured.
- Load state and manual/automatic control.
- Show pending commands until device acknowledgment.
- Mark stale readings and disconnected devices.
- Event and command history.
- Final hardware details are not yet specified.

Milestone 8A implements only the explicitly labelled local synthetic demo
foundation (`/#live`). Real hardware, replay, relay commands/acknowledgements
and automatic control above remain future scope. Start/Stop control the demo
producer only; no auto-start/fallback on disconnect, navigation or backend restart.
Use the versioned contract in `live-device-contract.md`: boot/device/sequence,
source and per-reading quality, UTC measurement/server-receipt times, explicit
units and available channels. Optional V/I/P/PF/counter values are source-only;
no V×I power inference or fabricated individual loads. Reported relay state
is distinct from measured electrical operation.

Python receives/validates through the demo adapter, persists bounded records in
a separate demo SQLite database, handles retries/order/boots, integrates only
short valid timestamped segments and streams read-only SSE. Display unavailable
current power for stale/stopped/disconnected sources, retain last-known values
with age/quality, and show covered energy/gaps rather than invented continuous
session totals. Demo cannot enter historical load, scenarios, PVGIS, EMS or
economics. Hardware adapter/authentication/measurement/control decisions must
be recorded before 8B; no GPIO, polarity or sensor assumptions are supplied.

User direction: Live Loads is not needed for current use. Keep the implemented
8A demo available but inactive unless explicitly started; defer 8B hardware
integration and switching. Continue the software analysis work independently.

### Custom scenario deletion and PV sizing
- Settings & Data and its API catalogue have been removed at the user's request.
- Permit deliberate deletion of a selected custom scenario, its revisions and
  calculated scenario results. Never delete protected S0–S3, other scenarios,
  shared production/PVGIS/FX sources or independent EMS archives. Require the
  current revision to prevent deletion against changed inputs. Retained EMS
  snapshots become historical if their source scenario is deleted.
- Offer independent rooftop sizing by direct DC capacity (kWp) or explicit
  integer panel count × per-panel Wp. Added rooftop can retain the original
  area-based formula. Store the selection/assumptions with the scenario revision;
  Python derives capacity and edits make previous results stale.
- Existing rooftop panel count/rating are unknown until explicitly entered.
  Count-based added-roof design must fit its declared usable panel-surface
  budget. Do not silently fix the protected workbook's panel-rounding behavior.
- Ground PV supports direct capacity with matching physical count/rating or
  count-based derived capacity. Keep land, inverter AC capacity and meter export
  constraints independent. Capacity mode never rounds a physical count.
- kWp is installed DC size, not constant actual output or a hardware command.
  Existing production/loss/clipping contracts still apply; require matching
  PVGIS design after resizing, and never silently rescale clipped imports.

## Design
- Professional English interface.
- Dark navy sidebar, light background, white cards.
- Consistent colors for solar, grid, battery, and demand.
- Clear units, readable numbers, and useful chart tooltips.
- Responsive desktop-first layout.
- Include loading, error, empty, stale, and disconnected states.
- Use the reference image as visual direction, not as verified data.
- Keep Overview focused; place detailed analysis on dedicated pages.

## Implementation Order
1. Inspect sources and document findings.
2. Reproduce baseline Excel calculations in Python.
3. Build one connected vertical slice:
   real data -> backend -> Overview.
4. Add remaining analysis and economics views.
5. Add PVGIS production integration and Solar Explorer; currency conversion is separately deferred.
6. Add dedicated Economics and shared THB/EGP/USD display.
7. Complete dedicated Load Analysis, then fair battery EMS comparison.
8. Deliver 8A isolated demo Live Loads foundation, then specify actual hardware
   and implement the separately authorized 8B ESP32 adapter/control scope.
9. Manage custom scenario deletion and explicit PV sizing; the Settings & Data catalogue is removed.
10. Consider separately scoped EMS validation or ML only after the core platform is validated.

Milestone 4 delivered custom scenarios in two sequential steps: 4A SQLite-backed
create/edit/version/save/reopen/recalculate and a verified completion gate;
then 4B ground assets and both connection modes. Overview remains a protected
S0–S3 view. All custom editing, production import, simulation and meter results
are in Scenarios & EMS. See `docs/milestone-4-results.md` and
`docs/pv-assets-proposal.md` for the implemented model, bounds and verification.

Custom scenario revisions and result identities must survive backend restarts.
Use optimistic revision checks to prevent lost updates; never publish results
against changed inputs. Unknown financial inputs produce unavailable affected
economics while physical results remain valid. Ground production must be a
validated complete hourly source (PVGIS or file) or explicitly hypothetical development profile;
never silently use rooftop production. Existing rooftop profiles/unknown design
metadata remain source-labelled unless an explicit custom source is attached.

Milestone 5 delivers a Python-only PVGIS 5.3 ERA5 adapter, immutable raw/aligned
production cache, Solar Explorer map/coordinate selection and fixed-design
two-location comparison. It uses inspected hourly-average timestamp semantics,
explicit UTC boundary-year requests and energy-conserving interval overlap.
See `production-contract.md` for the exact source/time/loss contract and official
documentation. The protected original location, load, tariff and rooftop profiles
remain unchanged. A new-location/historical-load scenario is counterfactual,
not observed performance of a relocated building.

Custom schema 3 adds independent rooftop source links and an explicit
`economics_mode`. New copies default to corrected finance (all horizon years)
and a cyclic annual battery boundary with zero terminal-energy credit. Legacy
schema 1/2 snapshots retain workbook-compatible semantics until an explicit
revision changes mode. Results from older custom engine versions are retained
as stale, never silently reinterpreted. Protected S0–S3 are unaffected.

Solar Explorer drafts are analyses, not edits to an already saved scenario.
Saving/attaching production creates an explicit scenario revision. Source-bound
design edits in the scenario make results stale and require matching production;
local inverter limits recalculate without applying aggregate losses again.
Ground layout, enablement, costs, sale price and connection eligibility remain
explicit scenario assumptions. Neither connection mode implies approval.

Milestone 6 delivers a read-only Economics page for protected and current
calculated custom scenarios. Display the selected comparison baseline, saved
revision/snapshot, full source year, economics mode, battery boundary and source
status. Stale/uncalculated results cannot be presented as current. Preserve
stored lifecycle metrics and their native S0 reference; selecting another
comparison baseline changes the labelled operating-expenditure comparison,
not the stored NPV/IRR/payback reference. Flag different modes, battery boundary/
net annual energy changes, source, tariff, period, finance or reference bills.

Separate import-charge components, total export credit, building bill, attributed
plant sales, independent separate-meter sales, operating costs and combined
expenditure. Plant revenue already credited behind the meter is never deducted
again. Additional equipment O&M is separate from the plant-inclusive energy
ledger. Capex and lifecycle cash flows are separate from operating expenditure.
Unknown financial prerequisites remain null/status-labelled.

One shared display-only selector formats monetary results and chart axes in
THB, EGP or USD across Economics, Overview and scenario summaries. Input editors
and raw source provenance remain explicitly THB; authoritative calculations,
physical results, IRR, payback and saved snapshots do not change. Use one pinned
FX snapshot throughout a displayed comparison. Python fetches and persistently
caches Frankfurter v2 blended daily quotes, validates currency/date/units and
derives cross rates. Show provider, base, selected rate, as-of date precision,
retrieval timestamp and source identity in the backend snapshot/API. The compact
header omits the former verbose provenance blocks at the user's request. On failure use a clearly stale cache;
without usable data retain THB. This is current-rate presentation, not historical
accounting or a future FX forecast. No end-user export feature is introduced.

Milestone 7 is sequential: complete/verify Load Analysis (7A), then implement
battery control comparison (7B). The completion gate and observed results are
in `milestone-7-results.md`. Battery EMS has its own simulation view (`/#ems`)
and immutable comparison archive. It requires an explicitly corrected schema-3
custom snapshot; protected/legacy modes are never silently converted. Saved
scenario inputs may be replayed independently of their native calculation;
EMS results never replace that scenario's stored results.

Replay existing simple TOU versus a configurable on-peak import target with
explicit off-peak SOC charging/PV-only choices. Both use one frozen load/PV,
equipment/enablement, meter/export-cap, tariff/finance and source snapshot.
Settings are rules, not an optimizer. Current-row averages and prior energy
only drive dispatch; the evaluation and any same-year parameter choices are
labelled in-sample retrospective, not live control or out-of-sample performance.

Require one explicit shared initial energy and return to it in both runs within
1e-6 kWh. No independent strategy-specific SOC solve, final top-up or terminal
credit is allowed. Otherwise flag the comparison and withhold fair savings while
retaining diagnostic bills/profiles. Disabled battery is explicitly not applicable.
Negative savings remain negative. Show monthly on-peak import maxima/charges,
annual costs/imports, AC charge/discharge, losses and throughput, before/after
daily import/SOC, and target exceedances with power/energy limitations.

Persist complete input/settings/source references and full-year result identities
in the local database. Later scenario/source/engine changes mark an archive
historical rather than rewrite it. Separate-meter plant exports/revenue must
remain unchanged under building-only battery controls. Shared-meter caps and
existing plant/credit accounting remain in the existing metered engine. FX is
still display-only. No flexible-load shifting, ML or device command is added.

## S4 source-controlled ground preset

Expose `S4` / `Ground PV — 550 kWp` beside scenario creation templates; keep
S0–S3 protected. Creating S4 uses the existing custom flow and the explicitly
selected S0–S3 parent's rooftop/battery settings, adding only the ground asset.
Save preset version/hash/provenance with each independent copy. Include a
source-controlled, labelled monthly representative-day reconstruction from
the old-system workbook basis, with exact 2019 input-energy reconciliation.
The original plant attachment is absent: do not claim independently verified
plant-table cells. Orientation and AC/clipping basis require explicit user
confirmation/assumption, no silent direction or second loss/size factor.
Unknown physical/financial prerequisites remain missing. Both saved meter modes,
per-meter caps, incomplete money and Economics use existing flows. No 3D work.

## Static shareable demo

Build-time `VITE_DEMO_MODE=true` enables a read-only Vercel Hobby frontend with
Python-exported Overview and Economics. Local API-backed behavior remains the
default. Export independently reconciled S0–S3 and only explicitly selected,
publication-approved, current calculated S4 copies; distinguish both meter modes.
Do not publish a private database, raw workbook/upload, private name/evidence,
credentials or QA scenario. Keep monthly/daily/hourly data, quality, units and
source limitations; missing finance stays null. Precompute all comparison math
in Python, download only the selected scenario/month on initial Overview load,
and require one hash-verified export snapshot.

Disable backend-only views/controls, provider queries and Live Loads in the demo;
browser navigation must make no API, write, SSE or external provider calls.
Use THB without live FX. Vercel builds only frontend/dist from checked-in approved
JSON; hash routes need no catch-all rewrite. No external publishing is part of
the preparation task. Local FastAPI/SQLite editing/simulation remains available.

## Single-server deployment

- FastAPI can serve the built React index and `/assets`
  on the API origin. Provide a one-command local launch and a portable Docker
  build without changing the protected engine or local SQLite schema. Preserve
  API 404/405 errors; never publish workbook, database or environment files as
  static content. Durable hosted saves require persistent storage. Hosting
  account/card conditions are separate from application code; no automatic
  external deployment or authentication is introduced.

## Vercel Services deployment boundary (2026-11-18)

The repository-root `vercel.json` defines separately built `frontend` (Vite) and
`backend` (Python/FastAPI `app.main:app`) services on one domain. Ordered public
rewrites preserve `/api` paths and methods; all remaining traffic is frontend.
Browser APIs remain relative; there are no server-side inter-service calls and
therefore no bindings. This targets interactive calculations, separately from
the standalone precomputed Vercel demo. The backend bundle must contain the
hash-verified original workbook and versioned S4 inputs, never private databases.

Hosted durability is a remaining requirement: SQLite in `/tmp` is neither shared
nor persistent. Permit temporary per-instance operations only with explicit
`CHAMCHURI_STORAGE_MODE=ephemeral` and a visible warning. Otherwise return clear
unavailable responses for storage-dependent features. A remote persistence
adapter must cover scenarios, versions, results, production, solar raw/runs,
FX and EMS archives with their existing integrity and transaction guarantees.
Local persistence/default execution and S0–S3 must remain intact. Live Loads
producer/SSE is explicitly unavailable on Functions until a suitable shared
telemetry architecture is implemented. No real hardware fallback is allowed.

## Deferred

- Machine-learning forecasting.
- Detailed thermal building simulation.
- Future exchange-rate forecasting.
- Complex authentication and multi-tenant functionality.

## Completion
Each implemented feature must:
- Work end to end.
- Show real sources or clearly labeled demo data.
- Handle relevant failure states.
- Include appropriate validation.
- Have documented run instructions.
