# Calculation Methodology

## Status
Milestone 2 implements the supplied workbook's `workbook_baseline` mode in
`backend/app/`. Source mappings are in `backend/app/workbook.py` and
`docs/source-audit.md`; independent calculations are in `calculations.py`;
`reconcile.py` reads cached outputs only after the calculation has completed.
Setup and execution commands are in `README.md`. Proposed corrections are
kept separately in `docs/baseline-issues.md` and are not silently applied.

Milestone 3 exposes the same calculation result through `backend/app/main.py`
and a React/TypeScript Overview. API aggregation and currency/energy totals
remain in Python; the frontend formats and charts supplied values only. The
API selects a complete simulation day, reports its daily energy, the full
selected-month bill and the full 2019 economics as separately labelled periods.
It never allocates monthly demand charges into an invented daily bill.
Scenario S0–S3 snapshots are read-only, independently hashed representations
of the preserved baseline assumptions. Milestone 4 adds separate persistent
custom snapshots and metered simulation without changing these calculations.
Source-file changes make API results unavailable/stale until reload rather
than silently mixing a new source with old calculations. Plant simulation is
available only in custom scenarios; physical device commands remain absent.

On 2026-10-26 the user confirmed alternative tools are permitted and
authorized Python/FastAPI and React/TypeScript. This is user-confirmed
authorization, not a permission verified from the assignment screenshot.

## Delivery and calculation isolation

Deployment can serve the built React UI directly from FastAPI on one origin.
Only delivery changes: the workbook importer, dispatch, tariff, finance,
scenario snapshots, PVGIS production and FX contracts remain unchanged.
The static root exposes index/assets only, not source data or persistence files.
See `single-server-deployment.md` and README for execution/verification.

## Vercel Services runtime boundary

The full interactive Vercel Services target is independent of this static export
mode. It runs the same Python model from a hash-verified packaged workbook and
uses relative same-origin `/api` routing without stripping the prefix. Deployment
does not change load/PV/finance/battery assumptions or production quality flags.
See `vercel-services-results.md` for the runtime/storage contract and checks.

Vercel function scratch SQLite is explicitly **not durable or shared**. Its
scenario/result/source and cache identities retain the existing validation, but
cannot promise availability across instances/redeploys. Storage operations need
explicit ephemeral opt-in until a remote persistence adapter is implemented;
the UI must show the limitation. Baseline initialization is once per warm
instance and also works when an ASGI adapter omits lifespan. No source hash or
stale check is removed. Hosted custom hourly reads require an explicit day,
while complete annual results remain stored and billing periods unchanged.
Function-bound local demo producer/SSE is unavailable, never synthesized as a
replacement for telemetry. Local execution and data persistence are unchanged.

## Precomputed publication boundary

`python -m app.export_demo` runs the existing independent model, then compares
cached workbook targets only for validation (175,913 comparisons). Export fails
on reconciliation/source-preservation failure. The API and export share the
same `overview.project_overview` read-only projection; no dispatch/tariff/finance
rules change. Existing `economics.project` and `economics.comparison` produce
annual ledgers/statuses/cash flows and every selected comparison in Python.

Source-controlled public JSON is split into one scenario/month of hourly/day
data plus monthly/annual metadata, separate per-scenario Economics records and
small precomputed comparison/verification manifests. Original quality flags and
hourly-average kW/kWh/+07:00 assumptions remain. Browser code only selects,
assembles, integrity-checks and formats Python outputs; it never sums/rebills.

S4 requires explicit publication selection of a current saved result and is read
through a query-only SQLite adapter without migrations/writes. Mode/revision/
snapshot identities and missing financial values survive. Plant input profile,
inverter-available generation, actual exports and curtailment are separate;
separate-meter production never enters building charts/imports. Free-text private
evidence/upload names and raw data are omitted. No sample/test completion is
exported automatically. Current published data omits S4 because none is saved.

The demo publishes THB only and makes no live FX/PVGIS/device calls. Browser and
build-time SHA-256 checks prevent a mixed/corrupt precomputed snapshot from being
silently used. This is a dated precomputed demo, not a new measurement/forecast
or hosted simulation. Export/runtime details are in `vercel-demo-results.md`.

## Units and Time

- Power: kW.
- Energy: kWh.
- PV nameplate capacity: kWp.
- Battery capacity: kWh.
- Battery power: kW.
- Store timestamps with explicit timezone handling.
- Identify whether source power represents interval averages
  or instantaneous readings.
- Align load and solar intervals before combining them.
- Do not silently fill missing data.

## Energy
For interval-average power:
Energy_kWh = Power_kW * Interval_hours.

Aggregate energy by summation.
Do not sum power readings and label the result kW.
Daily/monthly average power must respect interval duration.

## PV
- Use the supplied workbook profiles for baseline reproduction.
- Use PVGIS for new location scenarios.
- Record API version, dataset, period, location, tilt,
  orientation, capacity, and loss assumptions.
- Normalize direction conventions at the provider boundary.
- Document whether returned production is DC or AC.
- Do not apply the same losses twice.
- Do not claim detailed rooftop shading from coordinates alone.
- Keep historical estimates distinct from live measurements
  and forecasts.

## Grid Balance
Without battery:
Net_grid_kW = Managed_load_kW - PV_kW.

Grid_import_kW = max(Net_grid_kW, 0).
Potential_export_kW = max(-Net_grid_kW, 0).

Apply export restrictions and curtailment explicitly.

With battery:
Net_grid_kW = Managed_load_kW + Charge_kW
              - Discharge_kW - PV_kW.

Charge/discharge power is defined on the AC bus.

## Battery
Stored_energy_next_kWh =
    Stored_energy_kWh
    + Charge_kW * Charge_efficiency * Interval_hours
    - Discharge_kW / Discharge_efficiency * Interval_hours.

Enforce:
- Minimum/maximum stored energy.
- Charge/discharge power limits.
- No simultaneous charging and discharging.
- Explicit initial SOC.
- Comparable terminal SOC or a documented terminal-energy value.
- Documented grid-charging/export permissions.

## Load Management
- Distinguish energy reduction from load shifting.
- Shifted tasks retain their required energy unless a justified
  efficiency model states otherwise.
- Specify allowed operating windows, deadlines, and power limits.
- Do not invent measured appliance-level consumption.
- Label hypothetical flexibility assumptions.

## Tariff
- Reproduce the workbook tariff as a baseline.
- Distinguish source assumptions from independently verified rates.
- Calculate energy charges by applicable period.
- Calculate demand charges using each month's applicable maximum.
- Document holiday/calendar treatment.
- State limitations if hourly data approximates shorter
  demand-metering intervals.

## Economics
- Record the valuation date and tariff price basis separately
  from the historical load year.
- Baseline calculations use THB.
- Savings = Baseline_bill - Scenario_bill.
- Net benefit includes relevant O&M and replacement costs.
- NPV uses an explicit discount rate and cash-flow timing.
- Payback and IRR must show "not applicable" when not meaningful.
- Preserve workbook simplifications during baseline reproduction,
  then document proposed improvements separately.
- Do not report optimization results as guaranteed savings.

## Currency
- Conversion changes presentation, not the underlying tariff.
- Use one timestamped rate snapshot consistently.
- A uniform currency conversion must not change IRR or payback.
- Current-rate display is not historical FX accounting
  or future FX forecasting.
- Preserve source currency and original amounts.
- On API failure, identify cached rates as stale.

## Live Data
- Accumulate energy from timestamped power measurements.
- Define gap handling; do not assume missing readings are zero.
- Track device IDs, measurement time, and received time.
- Distinguish commanded state from confirmed device state.
- Keep prototype measurements separate from full-building data.

Milestone 8A implements the **synthetic demo** contract documented in
`live-device-contract.md`, not real measurements or hardware switching. Source
packets use W/Wh and instantaneous sample times, unlike the historical kW/kWh
hourly-average building intervals. Available optional readings retain units and
quality; no active-power inference from V/I and no appliance disaggregation.

Only consecutive valid active-power samples at increasing UTC times separated
by at most 5 s contribute `(P0+P1)/2 × seconds/3600` Wh. Missing/invalid samples,
sequence loss, longer gaps and boot changes are never bridged. Report covered
time/energy, excluded between-sample time/gaps and latest age; leading/trailing
unobserved time is not implicitly integrated. Before a valid segment, energy
is unavailable. Source cumulative counter deltas, if supplied, remain a separate
ledger and are never added to integrated energy. Demo counter resets require
a new boot; no rollover or missing-energy estimate is invented.

Backend receipt times and monotonic sequence/time checks prevent duplicate
energy/freshness updates. Stale (>5 s), disconnected (>15 s) and stopped states
return current power null; last-known values remain labelled. SSE transport
reconnection does not start the producer. Separate count/age-bounded demo SQLite
records and session summaries survive restart, with generation explicitly stopped.
No live telemetry flows into authoritative historical analysis/economics.
The exact policies, hand-calculated example, retention and 8B decisions are in
the contract. No protected source, financial or dispatch rule changes in 8A.

## Validation
- Reconcile annual and monthly load energy against the workbook.
- Reproduce baseline scenario outputs within justified tolerances.
- Verify interval energy balance and battery limits.
- Verify monthly tariff calculations.
- Compare scenarios using consistent inputs.
- Report discrepancies and unresolved assumptions.

## Custom scenario deletion and explicit DC sizing

Settings & Data, its frontend/backend implementation and `/api/settings` were
removed at the user's request. Historical milestone-9 notes are an archive,
not a description of a currently available page. The original source/model,
Load Analysis quality views and scenario input editors remain unchanged.

`DELETE /api/scenarios/{id}` accepts JSON `expected_revision` (strict positive
integer). Only custom scenarios can be removed; S0–S3 return 403, missing IDs
404 and changed revisions 409. Delete scenario results, revision history and
identity in one SQLite transaction. Shared production, PVGIS/FX cache and other
scenarios are untouched. Independent EMS archives keep their own input/result
snapshots and become historical when the source disappears. Recheck existence
as well as revision before publishing a calculation, so a concurrent deletion
cannot recreate orphan results. Deletion itself does not need a healthy workbook.
The UI names the selected saved scenario and explicitly confirms irreversible
removal, including any unsaved editor draft; cancellation does not mutate data.

Optional schema-3 `rooftop_sizing` metadata has one independent choice for each
rooftop. Old snapshots without it retain their exact semantics; no automatic
migration or protected-engine change. Modes are `capacity`, `modules`, and
(added rooftop only) `workbook_default`. Module mode stores strict integer
`module_count` and positive `module_rating_wp`; Python Decimal derives:

```text
DC_capacity_kWp = module_count * module_rating_Wp / 1000
```

This is nameplate DC capacity, not a forecast/measurement or an instantaneous
output command. The formula follows the [NREL SAM system design documentation](https://sam.nrel.gov/images/web_page_files/sam-help-2025-4-16.pdf).
For example, 130 panels × 550 Wp = 71.5 kWp. Client values are explicitly form
previews; Python resolves and saves the actual capacity into existing physical
input fields. Existing/added capacities remain independent. Added module rating
also updates its corresponding saved `inputs.pv.module_kw`; existing array module
rating never overwrites the added array's module assumptions.

Draft module metadata can be incomplete; an enabled asset cannot recalculate
until complete. Added direct-capacity mode needs an explicit value; area mode
clears that override and uses the saved usable area/module area/module rating,
including original half-up rounding. New count-based added design must satisfy
`count * module_m2 <= usable_m2 <= roof_m2` within 1e-6 m². This is a panel-surface
budget only, not a roof layout/structure/shading approval. Existing roof occupied
area is unverified and is not invented. Direct-capacity mode does not claim
physical count or roof fit. The protected/default formula still yields 135 ×
2.6 = 351 m² against 350 m² usable; no automatic reduction to 134 panels occurs.

Ground `sizing_mode` defaults to `capacity` for old records. In `modules` mode,
Python derives kWp from count × per-module kW; incomplete design stays a draft.
Direct-capacity mode still requires matching count/rating at calculation because
land layout uses actual integer counts. Existing ground land/inverter/export
limits and both connection modes remain unchanged. Changing capacity does not
reprice explicit plant costs, infer approvals or modify the sale price.

Sizing edits create stale revisions through normal scenario saves. Workbook
profiles scale by the existing per-kWp contract; no new loss factors are applied.
PVGIS attachments must match the count-derived capacity; mismatched fetches
are rejected and existing sources are not rewritten. Deliberately attaching a
new capacity to an area-mode rooftop selects explicit capacity mode. After an
attached design is resized, require matching fetched production before calculating.
Clipped-file reference capacity/inverter checks remain in force. New equipment
costs retain their existing finance basis; resizing the existing asset does not
invent incremental capex for equipment whose original cost is excluded.

## Implemented workbook baseline contract

The following contract remains unchanged by the future multi-asset extension.
Milestone 3 may adapt its outputs for API/UI presentation, but must not alter
the milestone-2 calculations or cached comparison targets.

### Import and provenance

- Read only source sheets `Hourly_Load`, `T1_Inputs`, `Strategy_Inputs` and
  `PV_From_SheetFinal`, using formulas/literals without cached engine values.
- Preserve raw input values/formulas with sheet/cell/unit mappings, source
  path and SHA-256. Keep original local datetimes, building/floor kW and all
  seven floor source labels. Derive building `all_orig`/`mixed` exactly from
  those labels; never relabel a filled floor as original.
- Validate 8,760 contiguous 2019 hourly records, expected headers, numeric
  nonnegative power, floor/building consistency and known/nonmissing flags.
  Reject incompatible files instead of filling or changing sources.
- Attach a recorded fixed UTC offset (default +7 hours, Bangkok in 2019).
  Source wall times and the interval-start interpretation remain assumptions;
  no timezone is encoded in the workbook. No machine-local conversion occurs.
- Recalculate `ROUND(usable_area/module_area,0)` using positive half-up
  rounding, module count × module power, battery limits, sqrt(round-trip
  efficiency), PV totals and charge target from literal inputs. Resolve only
  audited links; reject unexpected formulas. A numeric `Strategy_Inputs!B6`
  is supported as an explicit added-capacity override.
- Only `PV_From_SheetFinal!B13=1` is supported; a disabled active source fails
  explicitly. Switch B12=2 uses the existing table for the new array, matching
  the workbook, without claiming orientation optimization.

### Load and PV

Every row represents one hour of average power. Multiply by the explicit
one-hour interval before summing kWh; do not call these instantaneous readings.
Monthly and annual outputs include energy, average/minimum/peak power, peak
timestamp, load factor and floor energy/peaks. Annual diversity, transformer
capacity/reserve/utilization and connected-load demand factors retain the
workbook's assumed equipment ratings. Quality summaries distinguish energy
in mixed hours from the sum of filled floor energy.

Existing and new tables are `PV_From_SheetFinal!B17:M40` and `B48:M71`.
For each source hour/month, divide Wh/kWp by 1,000 and the one-hour duration
to obtain average kW/kWp; multiply by each array's capacity. Repeat each
month's typical day for every matching date. No API, weather, DC/AC conversion
or additional losses are introduced. This is modeled production.

### Dispatch and tariff

S0 = existing PV; S1 = existing + added PV; S2 = S1 + battery; S3 = existing
PV + battery. No-PV reference bills are calculated separately. Every scenario
uses the same load series and calendar.

Battery initial energy is its derived minimum. In each interval, first charge
from the grid if off-peak grid charging is enabled, up to target, power and
energy limits. Otherwise charge from negative net load up to capacity. During
on-peak intervals discharge above the threshold, bounded by previous energy,
one-way efficiency and power. Derive end-of-interval energy, nonnegative grid
import and residual export. Preserve unmatched terminal energy and report it;
there is no final credit or equalization in this compatibility mode.

For each month, demand is the maximum *on-peak* import; energy charges use
the sum of each TOU period's imported energy. Add monthly service and Ft on
imports, apply VAT, then subtract export revenue. Demand charges are summed
over months, never inferred from one annual maximum. Calendar is weekdays
09:00 inclusive to 22:00 exclusive under supplied defaults, including holidays
as ordinary weekdays. Charge components remain available separately.

### Finance and explicit metric statuses

Gross savings are against S0. Existing PV savings against no PV are a separate
output. Only new equipment contributes capex and incremental O&M. Cash flows
include year-zero negative capex and years 1..25; years beyond the selected
horizon are zero. In year y:

```text
cashflow[y] = saving * ((1 + escalation) * (1 - degradation)) ** (y - 1)
              - O&M * (1 + escalation) ** (y - 1)
              - replacement_if_y_equals_battery_life
```

Replacement occurs once at the supplied battery life; S2−S1 cash flows are the
difference of the independently calculated scenario cash flows. Payback uses
year-one net benefit; zero capex is not applicable and nonpositive net benefit
is `never_nonpositive_year_one_benefit`. Ratios beyond the horizon are retained,
not described as modeled lifecycle recovery.

Baseline NPV and IRR intentionally value years **0..24** (B:Z), retaining the
workbook omission of year 25; the full cash-flow table still includes year 25.
NPV discounts year-end cash flows and keeps year-zero capex undiscounted.

The baseline IRR solver uses guarded Newton iterations from 5%, at most 20
steps; it is a compatibility approximation, not a general Excel emulator.
Independent NumPy polynomial roots in q=1/(1+r) provide a separate diagnostic
over real rates r > -1. Roots are refined and NPV residual checked. A unique
root, multiple roots, no sign change, no real admissible root and solver failure
are distinct statuses. Failed baseline solves remain null, not fabricated zero.
Multiple roots remain ambiguous rather than selecting an arbitrary IRR.
S3 and battery add-on have analytical negative roots even though the 5% solve
and workbook display are unresolved/`n/a`; see `baseline-issues.md`.

### Reconciliation and tests

Comparison-only cached targets: all 48 monthly scenario blocks, key annual
outputs, all four new-equipment cash-flow rows, monthly load, quality counts,
both active hourly PV profiles, all S0–S3 PV/import/export and battery
charge/discharge/energy trajectories, plus detailed no-PV/S0 bill components.

Absolute tolerances: 1e-6 kW/kWp/kW-per-kWp, 1e-5 kWh, 0.01 THB,
1e-8 dimensionless fractions, 1e-7 years and IRR rate, 1e-6 counts/cycles.
Physical power/energy residual and limit tolerance is 1e-6; simultaneous
charge/discharge checks use 1e-9 kW. IRR root acceptance requires currency NPV
residual ≤ max(1e-5 THB, maximum absolute cash flow × 1e-10); the baseline
guess solve uses ≤ max(1e-7 THB, scale × 1e-12).

Tests independently check monthly peak/VAT/export order, known battery
efficiency, surplus-only/threshold behavior, terminal energy, financial timing,
year-25 compatibility, multiple/negative/unresolved IRRs, unsupported/missing
inputs and changes to area/capacity, price, tariff, profile and charging rules.
A temporary workbook with poisoned engine/output caches produces unchanged
calculated results and failed comparisons, proving the computation does not
consume those caches. No original source is edited.

## S4 representative-day input

S4 is a preset for independent custom copies, not a protected engine path.
Its source-controlled absolute plant-kWh table is explicitly reconstructed
under the user's old-system-basis reuse assumption from workbook
`PV_From_SheetFinal!B17:M40` Wh/kWp × 550/1000. The original plant image/table
is unavailable; that distinction stays visible in source metadata and the UI.
Repeating each month's 24 values across its 2019 days yields 767,489.25 kWh
before any local limits. Monthly values reconcile to the underlying workbook;
matching the annual target alone does not verify the missing plant table.

`presets.production_input` converts each interval's absolute kWh to one-hour
average kW, then divides by 550 for the existing import contract. No repeated
capacity multiplication, loss factor or provider fetch is used at import.
Direction and AC/clipping applicability require explicit user assumptions;
these are saved in immutable production metadata without upgrading to verified
source status. Existing ground-power clipping and per-meter curtailment apply
only after the input profile. Fixed source capacity/design/loss checks prevent
silent source reinterpretation. See `s4-ground-preset.md` for source limitations,
monthly reconciliation, validation and exact UI steps.

## Custom multi-asset PV and meter accounting (milestone 4)

This section specifies the implemented custom simulation mode; it does not
modify `workbook_baseline`. See `pv-assets-proposal.md` for the concise model
and UI placement. Keep each asset's source, capacity, location, timezone,
orientation convention, costs and enablement separate. Align all production
intervals to the building timeline by actual UTC instants before energy flow
calculations; a remote site's local clock must not replace building tariff time.

### Generation, area and export constraints

For each enabled asset derive or validate DC capacity = module count × module
rating; report inconsistency rather than silently reconciling it. Land layout
must declare usable area, row pitch/spacing, setbacks/access and packing
assumptions. Module surface area is not automatically the land footprint.
Validate ground and rooftop areas independently. Disablement removes operating
generation and dispatch participation; whether sunk/committed costs remain is
an explicit scenario cost-basis choice.

Produce AC available power using an explicit inverter model and limit. If the
production source already includes inverter clipping, do not apply it twice;
if pre-clipped power is unavailable, clipping loss is unknown, not fabricated.
Keep inverter clipping and export-constrained curtailment separate. Export
limits are nonnegative AC kW at the named connection point, not annual kWh.
An unknown limit/price/eligibility requires an explicit assumption or missing
result; it is not implicitly unlimited, free, or approved.

### Behind the building meter

Combine only assets assigned to the building meter. Allocate available PV
to load first, then charging/surplus according to the selected dispatch rule;
enforce the shared building connection export limit after dispatch. Any unused
surplus is curtailed. Ground PV can reduce building imports and on-peak monthly
maxima only through this actual interval balance. Asset-level allocations must
sum to the shared flow (use a declared deterministic attribution, initially
proportional to interval available PV). Do not assume battery export is PV
sales: track PV/grid charging provenance or prohibit battery sales attribution.

For PV-only attribution on that bus:
`available_PV_kWh = PV_to_load + PV_to_battery + PV_export + PV_curtailment`.
Battery stored energy/losses are tracked by the existing battery balance;
PV put into storage cannot also be recorded as immediate self-consumption or
an export sale. Report delivered battery energy separately.

### Separate export meter

Do not add plant PV to the building bus or its battery. For each interval:

```text
plant_export_kW = min(available_plant_AC_kW, plant_meter_export_limit_kW)
plant_curtailed_kWh = (available_plant_AC_kW - plant_export_kW) * interval_hours
plant_sales_THB = plant_export_kWh * explicit_plant_sale_price_THB_per_kWh
```

These simple formulas assume no unmodeled plant auxiliary load/storage. If
auxiliary consumption is introduced it needs its own measured/assumed input
and balance; never hide it in curtailment. Building meter energy, demand
charges and bill must be identical with/without a separately metered plant
when all building equipment and control assumptions are held fixed. This is
a required regression test, now implemented. No cross-meter offset or virtual net
metering is applied.

### Economic ledgers and scenario isolation

Use the following separate period ledgers in the same explicitly stated
currency and period (display conversion uses a recorded FX snapshot):

```text
building_bill = building_import_charges_including_tax - building_export_credit
combined_net_energy_expenditure = building_bill
                                  + plant_operating_costs
                                  - separate_meter_plant_sales_revenue
```

In behind-meter mode the plant's surplus credit is already inside the building
bill. Show its attributed plant revenue if useful, but do not subtract it again
in the combined formula. Use separate subledgers for sales by meter; PV sold
at one meter cannot be sold at another or counted as self-consumed. Land lease,
O&M, connection/service costs and explicit sales tax treatment belong to plant
costs; capex, replacements, NPV and finance are a separate lifecycle view, not
silently added to the operating expenditure total. Missing enabled-plant
costs or sale price make the corresponding total unavailable until resolved;
an explicit zero is distinct from missing. The workbook building export tariff
does not automatically qualify or price a new ground plant in either mode.

Persist a scenario-specific assumptions snapshot/version/hash and its result
identity. Changing **Connection mode**, source, design, limit, costs or price
invalidates the previous result and recomputes both energy and financial
ledgers without altering other scenarios. Label mode choices and unverified
sale/connection terms as simulation assumptions. These are simulation
controls; they have no route to relay/device command APIs.

### Implemented production and area boundary

`pv_assets.py` validates complete ground designs for calculation. Inputs can
be saved incomplete as drafts, but enabled-plant calculations require capacity,
module count/rating, coordinates/fixed UTC offset, tilt, clockwise-from-north
azimuth, inverter, land/layout and the applicable meter export limit.
Capacity must equal count × rating within 1e-6 kWp; no ground panel rounding
is substituted. Rows = ceil(count/modules_per_row). Area validation uses:

```text
row_width = min(modules_per_row, module_count) * module_width_m
required_m2 = (rows * row_pitch_m + 2 * setback_m)
              * (row_width + 2 * setback_m) + access_area_m2
usable_m2 = land_area_m2 * usable_fraction
```

Last-row space is conservatively reserved; pitch includes projected module
length and spacing and must not be shorter than length × cos(tilt). This is an
area-only rectangular-layout assumption, not a terrain, boundary-shape,
shading, structural or eligibility assessment. Rooftop budgets are unchanged.

CSV columns are exactly `timestamp,power_kw_per_kwp,quality_flag`. Import all
8,760 actual UTC instants of the source year with explicit offsets, finite
nonnegative hourly-average AC-equivalent kW/kWp and nonempty flags. Align by
UTC, reject duplicates/gaps/out-of-period/unaligned rows, retain flags and raw
CSV content with SHA-256. Imports are immutable content-addressed records in
SQLite, checked for changed/corrupt content before use. Classification is
user-supplied simulation, hypothetical, or unverified user-declared measurement;
milestone 5 additionally supplies explicitly modeled historical PVGIS production
through the contract in `production-contract.md`.

Source metadata declares losses already included and whether inverter clipping
is included. For pre-limit AC-equivalent power, scale by nameplate then cap at
the configured inverter once; record the difference as inverter clipping. For
already-clipped imports require the same reference capacity/inverter and verify
the limit; do not clip again. Unknown source clipping loss remains null.
Production design coordinates/offset/tilt/azimuth must match the scenario.

The optional development generator uses only an explicit peak factor and a
06:00–18:00 local sine wave. It is visibly hypothetical, not weather/irradiance,
measurement or an orientation model. Its metadata matching constraint does not
make the curve a physical yield estimate. The milestone-5 PVGIS adapter supplies
this production contract without changing meter accounting.

### Implemented dispatch and ledgers

In explicit workbook-compatible custom mode, reuse the unchanged sequential
battery dispatch with aggregated *behind-meter*
available PV. Apply a shared building export cap after dispatch; excess is
curtailed. For each bus asset allocate direct PV-to-load, PV-to-charge, export
and curtailment in proportion to its available AC power that interval. Those
four allocations sum back to the asset's available energy. PV charging is not
also counted as immediate consumption/export; grid charging is not PV energy.
Discharge covers positive net building demand only, so battery energy is not
attributed or paid as PV export. A separate plant never enters that bus/battery.

The building import bill is first calculated without export credits. Rooftop
exports earn the explicitly selected workbook/custom building export rate;
ground exports use only their own explicit source-year price and sales-tax
fraction. Ground sales net of that tax are included in the building export
credit only in behind-meter mode. Separate-meter sales are deducted only in
combined expenditure. Fixed plant O&M, land lease and connection/service costs
are allocated to months by calendar hours/days in the complete source year.
Capex is excluded from operating expenditure and used only for lifecycle finance.

Missing enabled-plant price or sales tax makes plant revenue unavailable;
behind-meter building credit/bill is then also unavailable. Missing recurring
costs makes plant operating costs/combined expenditure unavailable. A separate
plant's missing revenue never hides or offsets the known building bill/imports/
demand. Explicit zeros are accepted. All financial prerequisites known plus
known capex allow NPV/payback/IRR using the saved workbook finance assumptions:
common escalation/degradation on savings, escalating O&M, one battery replacement
and, only in explicit workbook-compatible mode, the year-25 omission. Corrected
custom mode is specified below. No ground replacement/salvage/financing
model is invented. These assumptions are part of each saved snapshot/result.

Disabled ground plant means a hypothetical **unbuilt** asset: no generation or
incremental operating/capital costs. This cost treatment is explicit and does
not model a commissioned plant that remains liable for sunk/standing costs.
The legacy null building cap is retained for rooftop-only custom copies; an
enabled behind-meter plant must supply a finite nonnegative shared cap.

### Persistence and stale-result identity

`scenarios.py` uses standard-library SQLite. Every save appends an immutable
revision with complete input JSON and workbook references/SHA/offset. Production
references point to immutable normalized values, original CSV and flags.
Results are stored against scenario ID, revision, engine version and source
hash, with prior results retained. Different revision, engine or source means
stale; current-result retrieval returns 409 until recalculated. Saved inputs
remain inspectable independently of the prior result. Concurrent saves use
expected revisions; calculations verify the revision again before publication.
Custom calculations also recheck the original workbook hash before publication;
a changed/unavailable file rejects publication without replacing stored results.
Result retrieval rechecks scenario existence/revision and reads its result in a
consistent SQLite transaction, so concurrent deletion/edit cannot become a 500
or present an earlier revision as current.
Different load-source SHA requires an explicit new copy, not a silent rebase.

Schema 1 (4A) and schema 2 (4B) are retained and readable/calculable with their
effective workbook-compatible conventions. Milestone 5 creates schema 3 with
explicit `economics_mode` and independent rooftop `asset_sources` slots, plus
asset enablement, ground design and meter cap. Adding asset controls to a
legacy record creates a new revision; history is not rewritten. Downgrading a
newer record is rejected. Startup/schema initialization never resets data.
No state depends on browser local storage and no physical controls are exposed.

## PVGIS and corrected custom economics (milestone 5)

The exact production/import contract, official version/dataset decision, actual
ERA5 timestamp semantics, overlap conversion, boundary years, immutable cache,
quality flags and limitations are in [production-contract.md](production-contract.md).
`pvgis.py` owns production modeling/alignment; `solar_api.py` exposes Explorer
fetch/compare/inspect/save/attach. `metered.py` receives validated per-asset
profiles; all building/meter allocation, tariff and money totals remain Python.
UI charts only render returned energy/power; a different location does not change
the building clock, original demand or tariff.

Solar Explorer uses one shared design and target year for both locations. Only
coordinates and explicit site offset differ; no optimization occurs. Site offset
is provenance/display metadata, not a shift of solar physics or tariff time.
Weather-year exploration outside the building year is inspection only. Attaching
a compatible source saves its full design/reference in an isolated scenario
revision and makes prior calculated results stale. Editing a saved source-bound
design requires matching production; inverter cap is local and independently
recalculable. Existing protected rooftop profiles are never overwritten.

### Explicit economics modes

- `workbook_compatible`: original financial rules, year-25 omission from NPV/IRR,
  5% guess solver and minimum initial/unmatched terminal energy remain visible.
  This is the effective mode of legacy schema 1/2, not the new-copy default.
- `corrected` (new schema-3 copies): construct the same assumed annual cash flows,
  then value **every** selected year 0..H inclusive, H=1..25. Cash flow at y=0 is
  capex paid now; y=1..H are end-year flows. NPV discounts all of them. IRR uses
  the independent polynomial/NPV check on exactly those flows; zero, missing,
  ambiguous or unresolved metrics remain explicitly null/status-labelled.
  Simple payback remains capex / year-one net benefit, not discounted payback.

Corrected mode retains the user's saved escalation, degradation and cost/replacement
assumptions; it is not a new verified tariff or complete investment model. One
source-year operating result is repeated with those financial factors. Detailed
plant replacement/salvage, debt, tax law, price projections and rooftop physical
feasibility are not inferred. Unknown plant economics continue to allow physical
simulation while affected money metrics remain unavailable.

### Fair battery boundary

`custom_economics.periodic_dispatch` applies the same sequential charge/discharge
rules and limits to the same annual timeline, solving `F(E_initial)=E_initial`
within the feasible battery range. Try deterministic endpoints then a bounded
continuous-state bisection if necessary. Require final-initial residual ≤1e-6
kWh, and retain interval recurrence/limit/no-simultaneous-operation checks. This
represents repeated-year steady operation rather than commissioning a battery.
No free net annual battery energy, artificial last-hour charging, settlement or
terminal-energy credit is introduced; the credit is explicitly THB 0.

Dispatch strategies may have different cyclic state levels; each has **zero net
annual stored-energy change** under the same capacity/efficiency/boundary rule.
Compare control strategies only with identical equipment, source, tariff and
economics mode. The protected workbook baseline deliberately retains its original
unmatched energy and cannot be silently relabelled corrected. The financial
reference remains S0 recalculated with the saved inputs/tariff and original
reference roof profile, not a copied cached financial result.

Historical building-load/new-location PV combinations are explicitly
**counterfactual simulations**. They are not measurements or forecasts and do
not assert that the building, demand, tariff or connection rights relocate.

## Economics projections and currency display (milestone 6)

`economics.py` reads the independent protected model or the current saved custom
result; it does not alter the engines, revision inputs, production sources or
stored money. A stale/uncalculated custom selection returns identity/status
without current-value claims. Legacy schema-1 cash-flow tables omitted from
the old API summary are derived read-only from their saved metrics/finance rules;
the saved record and its compatibility mode remain unchanged.

Show full-year import energy/demand/service/Ft/VAT charges and export credits,
with monthly detail. Rooftop credit is part of total building export credit;
plant revenue behind the meter is also already in that credit. It is shown as
attribution, not a second cash inflow. Only separate-meter net plant sales are
subtracted outside the building bill. Plant sales tax is removed once when
forming that net revenue. Unknown plant money is unavailable, not zero.

```text
combined energy expenditure = building bill + plant operating costs
                              - independent separate-meter net sales
total operating expenditure = combined energy expenditure
                              + incremental rooftop/battery O&M
```

The second line includes equipment O&M excluded from the original energy-only
ledger. Plant O&M must not be added again. Disabled unbuilt plant costs follow
the saved exclusion rule; absent plant ledgers are labelled not applicable.
Capex is a separate year-zero investment, never an operating charge.

The page's selected baseline controls only the labelled annual operating-saving
comparison. Each card retains the saved NPV, IRR and simple-payback value/status
and explicitly states its native S0 financial reference. No new IRR/NPV is
invented when a different comparison is selected. Show the actual cash-flow
table and valuation-year inclusion: compatibility 0..24, corrected 0..H.

Block a fair-comparison/savings claim for different source/period, tariff,
finance, economics mode, battery boundary policy, unmatched annual battery
energy changes (>1e-6 kWh), different/unavailable native reference bills (>0.01
THB), or missing operating totals. Individual results remain inspectable.
Equipment differences are scenario comparisons, not a claim of new EMS benefits.
All previous tariff, fill, physical-fit and financial-model limitations remain.

### FX provider and provenance

Checked 2026-10-26: [Frankfurter v2 documentation](https://frankfurter.dev/)
and [official currency coverage](https://api.frankfurter.dev/v2/currencies)
support THB/EGP/USD. Use the public blended endpoint
`https://api.frankfurter.dev/v2/rates?base=USD&quotes=THB,EGP&expand=providers`.
The documented blended feed is free to use/cache, requires no key and is
rate-limited. Direct individual-provider endpoints are not used. The provider link
and contributing-provider metadata remain in docs/backend snapshots; the former
verbose header is removed by the presentation update below.

Validate exactly one positive finite THB and EGP quote against USD, with the
same blended as-of date; USD/USD is the exact identity 1. No mixed-date quotes,
missing-currency substitution or alternative provider fallback. The provider
supplies **dates**, not a precise intraday update timestamp. Preserve that
precision explicitly, record UTC retrieval separately, and retain contributor
observations (which can have older/different dates) and raw response bytes/hash.
Do not imply every underlying central-bank observation was updated that day.

Presentation update (2026-10-27): the user requested removing the verbose FX
source/rate/date paragraph, conversion-basis paragraph and expandable raw snapshot
from the shared header. Keep the selector, refresh/loading and concise stale/
unavailable states. Complete provenance remains in the immutable backend snapshot/
API and documentation. Original THB calculations, cross rates and one-snapshot
comparison semantics are unchanged. Official [provider documentation](https://frankfurter.dev/)
and [license/terms](https://frankfurter.dev/license/) were reviewed for the existing
blended feed; no provider or endpoint was changed.

`fx_snapshots` in the existing local SQLite database contains immutable,
content-addressed snapshots, raw responses, provider/endpoint/parameters, USD
base, full required rates, as-of date, retrieval time and contributing sources.
`fx_state` persists request scheduling/error backoff. Existing scenarios/results/
PVGIS tables are not migrated or rewritten. Back up the complete database.

Our cache policy: one successful refresh per 24 hours, serialized requests;
failed requests wait at least 20 minutes, longer if valid `Retry-After` asks.
Rates more than four calendar days old are not accepted as a fresh response;
old cached observations remain available only with an explicit stale label.
Timeouts, malformed/invalid responses, unavailable quotes and HTTP errors retain
a valid cache as stale; no usable cache means native THB with an explanation.
Pinned old snapshots are labelled stale on expiry, never quietly replaced.

### Conversion, rounding and invariance

Python Decimal derives cross rates from the **same snapshot**:
`rate(A→B) = quote_per_USD[B] / quote_per_USD[A]`.
`display_amount = original_THB_amount * rate(THB→display_currency)`.
Python's conversion helper tests full precision and optional decimal half-up
rounding to 0.01. Shared React context performs only that display-unit scaling
and final two-decimal number formatting; it never aggregates converted rows or
recalculates financial metrics. Monetary chart axes/tooltips/tables use the same
formatter and factor. Small displayed component sums can differ by a cent from
the independently rounded total; do not alter underlying ledgers to hide this.

Always convert from original THB; THB→EGP→THB selects the original again, not
an inverse conversion of rounded display numbers. No tariff, price assumption,
energy, dispatch, NPV calculation, IRR, payback or saved result changes. Input
editors and raw provenance remain clearly labelled in original THB. Currency
selection is presentation state shared across page navigation, not a scenario
input; a reload starts in native THB. A pinned snapshot is reused across both
comparison cards and currency switches until an explicit refresh/reload.

Future-year cash flows uniformly displayed at this rate are **not** an FX
forecast. This is also not historical 2019 currency accounting, a bank transaction
rate or an FX-risk model. No export UI is implemented; existing reconciliation
JSON remains canonical THB. A future converted export must embed the exact FX
snapshot/factor, original THB and display currency rather than re-fetch on reopen.

## Load Analysis (milestone 7A)

`load_analysis.py` filters the imported 2019 source using inclusive dates in its
fixed source clock and an explicit set of floors 1..7. No range clipping, flag
substitution or gap filling occurs. Energy = sum(selected coincident kW × 1 h);
mean = energy / included hours; peak/time = maximum simultaneous floor sum
(first timestamp on ties); load factor = energy/(hours × coincident peak), null
if peak is zero. All original floor flags and source row references are retained.

The whole-building maximum and the sum of seven independent floor maxima refer
to the same selected date range but different definitions. Individual peaks
may occur at different times. The selected-floor sum-of-maxima is likewise
separate from that selection's coincident peak. None is relabelled a 15-minute
utility billing peak. A synthetic opposing-floor fixture explicitly tests this.

Sort selected interval powers descending and retain each interval's one-hour
width. Load-duration energy is the rectangle sum `sum(kW × width_hours)`, checked
against chronological energy; do not use trapezoidal interpolation. Frontend
SVG step paths render every returned interval, not a sampled energy estimate.
Monthly totals respect partial months and selected floors.

Supplemental AC inputs are audited pasted literals, read with formulas visible:
`Monthly_AC_Summary!B5:C16` and `AC_By_Floor!B4:B10` (MWh → kWh ×1000).
Monthly pasted building totals reconcile to hourly source energy; floor annual
AC sums reconcile to monthly AC (1e-5 kWh). Do not read cached totals/formulas.
AC failure leaves the main load analysis available with an explicit unavailable
source. Whole-building monthly AC is shown only for complete selected months
with all floors; annual selected-floor AC only for the complete source year.
Annual source references are separately labelled full-year context. No hourly
AC series or partial-period/floor-month allocation is inferred.

Quality reports separate selected floor-hours (hours × floor count), selected
mixed hours, and whole-building all-original/mixed counts. Filled floor energy
sums only flagged components, not the whole energy of each mixed hour. `orig2019`,
`interp`, `pattern` and `from2018` keep their supplied meanings; upstream fill
methods/measurements are still not independently available.

## Fair battery EMS replay (milestone 7B)

7A was completed and verified before 7B implementation. `ems.py` freezes one
corrected schema-3 custom configuration and all source/production references.
Both runs reuse `metered.calculate_metered` through an internal dispatch seam;
its ordinary caller/default path is unchanged. Reconstruct/validate PV once per
run under the same immutable sources, capacity, losses/inverter stage and export
rules. Verify matching hashes for common inputs and **pre-dispatch available**
PV. Delivered PV/curtailment can differ as a consequence of storage operation.
Protected baselines and native custom periodic dispatch are not replaced.

### Two explicit rules, no future demand lookahead

1. **Existing simple TOU:** retain the saved discharge threshold, grid-charge
   flag/target and priority. Off-peak target charging owns that branch; otherwise
   negative current net load charges from PV surplus. Discharge on-peak above the
   saved threshold subject to saved power and previous usable stored energy.
2. **Peak-targeted:** discharge on-peak above `peak_target_kw`. Choose either
   `offpeak_grid_then_surplus` or `pv_surplus_only`. The first charges only toward
   an explicit fraction-of-nameplate SOC target in off-peak intervals; outside
   that branch PV surplus can charge up to capacity. At off-peak with grid mode,
   PV cannot fill above the SOC target merely because surplus exists. The PV-only
   rule can charge from surplus in any interval and never imports for charging.
   Grid charging cannot exceed the shared saved permission. Target SOC must not
   fall below the saved minimum when that target rule is used.

Threshold/charge choices are control settings, not changes to battery physical
capacity or tariffs. At each row use only that row's load/PV/on-peak state and
previous stored energy. Prefix-invariance tests check that appending later
actual demand cannot alter earlier actions. There is no target search, forecast,
ML or global optimization. Parameters/evaluation use the supplied historical
year and are conservatively labelled **in-sample retrospective**. Current
hourly averages are available after their interval in reality; this replay is
not asserted to be an instantaneous, deployment-ready causal controller.

### Explicit common boundary and honest feasibility

`initial_energy_kwh` is an explicit comparison input within saved energy bounds.
The UI suggests only the saved off-peak target, independent of future demand;
the user reviews the visible value before running. Both replays receive that
exact value. Require **each** final energy to return to it within 1e-6 kWh.
Do not independently solve fixed points, equalize SOC afterward, force a final
charge or value residual energy. Terminal credit is THB 0.

If either terminal condition fails, mark `unfair_boundary` and set fair savings
fields to null. Physical checks and diagnostic bills/flows remain inspectable.
Even identical nonzero net stored-energy changes fail this stricter cyclic
comparison. No battery means `not_applicable`, with no battery-control savings
claim. Source scenario/native results can use their previous independent cyclic
convention; the EMS archive explicitly identifies its own fixed start/end rule.
Original protected S2 starts at its minimum; an EMS TOU run starting at 200 kWh
therefore has a different bill, without changing that protected baseline.

### Physics, accounting and target diagnostics

At one-hour intervals, with one-way efficiency η = sqrt(saved round-trip η):

```text
E_next = E_previous + AC_charge * η - AC_discharge / η
loss_kWh = AC_charge * (1-η) + AC_discharge * (1/η-1)
AC_throughput_kWh = AC_charge + AC_discharge
cell_throughput_kWh = AC_charge * η + AC_discharge / η
sum(AC_charge - AC_discharge) = final_E - initial_E + sum(loss_kWh)
```

Each term includes the one-hour duration. Enforce interval AC balance, energy
recurrence and bounds, power limits, no simultaneous operation and existing
asset allocations/export limits (1e-6 tolerance, simultaneous threshold 1e-9).
Report PV/grid charging separately from the existing allocation, without counting
grid charging as PV consumption. No battery-export sale is introduced.

Monthly demand remains the actual maximum **on-peak imported hourly-average kW**
times the unchanged monthly demand rate; validate all 12 months. Energy/Ft/VAT/
service/export prices and plant ledgers use the existing metered calculation.
Only fair, known annual monetary totals can produce control savings; negative
values are retained. Missing plant terms remain unavailable. Fixed plant and
equipment costs/capex/finance are common; no dispatch-dependent aging or a new
lifecycle NPV/IRR claim is added. Separate-meter plant exports and revenue are
checked identical interval-by-interval/annually. Behind-meter credit and shared
curtailment retain the existing allocation without double credit.

For both controls assess the same on-peak target:
`excess_kW=max(actual_grid_import-target,0)` on-peak, zero off-peak. Report count,
maximum and sum(excess × duration). This is grid-supplied **above-target import**,
not unserved load. When excess exists, compare required discharge to battery
power and previous usable energy ×η; power/energy limitation counts can overlap.
An unreachable target does not invalidate physical simulation or force a saving.

### Archive and UI

`ems_comparisons` stores immutable full source/config/settings snapshots, explicit
revision, EMS engine version, input hash, full-year result hash and creation time.
A small metadata index avoids loading all annual arrays to list comparisons.
Creation rechecks scenario revision and workbook SHA before commit. Corruption
checks verify the archived content. Source/engine/revision changes mark the
comparison historical; reopening never mutates the scenario or another archive.

GET day filters return only that day's intervals while retaining the identities
of the full annual archive; the result hash covers stored full-year results,
not the smaller response projection. SOC points use the start-of-day state and
actual end-of-hour states, unlike interval-average power. All original hourly
quality flags remain in the archive/day diagnostics. Shared FX only formats
monetary display from original THB and does not trigger another replay.

This is simulation only. Hardware acknowledgements/commands, flexible loads,
forecasting/ML, exact 15-minute metering, verified tariff/connection approval,
temperature/SOC-dependent battery aging and control generalization beyond 2019
remain outside this milestone.
