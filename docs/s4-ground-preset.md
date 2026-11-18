# S4 — Ground PV, 550 kWp

Implemented 2026-11-09. S4 is a source-controlled scenario template; its editable
instances have independent `custom-*` IDs, revision histories and results.
Protected S0–S3 and the original workbook/reference files are unchanged.

## Source findings and limitations

The checkout contains one original XLSX and two reference images. Neither image
contains the requested `PV power PLANT [KWh]` table; the original Sheet_final
spreadsheet is not included. No attached plant screenshot was accessible in
this request. The XLSX has no 550 kWp plant table or cached 767,489.25 kWh target.

There is, however, an old-system hourly input at
`PV_From_SheetFinal!B17:M40`, explicitly labelled Wh/kWp for each representative
month/day hour. `A2` states average-day intervals 0–1 through 23–24; `A15`
attributes the values to Sheet_final `Avg_Hourly_Load` rows 6–29.
Under the user's requested **reuse of the old system's profile basis**, each
plant interval is independently derived as:

```text
plant_interval_kWh = workbook_Wh_per_kWp * 550 / 1000
```

This produces exactly the user's annual target without fitting or changing
any values. `backend/app/presets/S4-monthly-day.csv` stores those absolute plant
energies once, with hour_start 0..23 and month columns 1..12. `S4.json` records
the derivation, original workbook SHA-256, table hash, monthly/annual targets,
verification limitations and design. The table is a **reconstruction**, not a
verified transcription of the unavailable plant table. No values are claimed
to be read from unseen or unreadable screenshot cells. Plant-image cellwise
comparison and independent plant-image monthly targets remain unresolved.

| Month | Source hourly column | Daily kWh × 2019 days = monthly kWh |
| --- | --- | ---: |
| January | B17:B40 | 71,183.75 |
| February | C17:C40 | 66,635.80 |
| March | D17:D40 | 74,150.45 |
| April | E17:E40 | 69,811.50 |
| May | F17:F40 | 63,102.05 |
| June | G17:G40 | 57,552.00 |
| July | H17:H40 | 55,242.00 |
| August | I17:I40 | 59,095.30 |
| September | J17:J40 | 56,628.00 |
| October | K17:K40 | 58,993.00 |
| November | L17:L40 | 63,690.00 |
| December | M17:M40 | 71,405.40 |
| **Year** | All 288 underlying hourly values | **767,489.25** |

These targets are input-profile energy, **before** configured inverter and
meter export limits. The Decimal table reconciliation is exact. Normalized
float profile reconciliation uses 1e-7 kWh absolute tolerance; screenshot
rounding tolerance cannot be assessed without the original plant table.

The requested 1,000 modules × 550 Wp, crystalline silicon, fixed 15° tilt,
13.738 N / 100.529 E and reported 14% losses are stored as user-supplied design
and provenance. `PV_From_SheetFinal!D12` reports old azimuth 180 but explicitly
questions the source convention; `PVGIS_Monthly!B3` describes a **different**
35° PVGIS run using 0=south. Neither establishes the missing plant's direction
or AC/clipping basis. Therefore ground azimuth starts null. Project convention
is clockwise from north, south=180; this is not a conversion of a confirmed
source direction. No automated PVGIS request is made.

## Creation and production contract

`GET /api/scenarios/templates` exposes S0–S3 plus stable template ID S4 on a
fresh empty SQLite installation. `POST /api/scenarios` accepts optional
`preset_id: "S4"` alongside explicit `base_scenario: S0|S1|S2|S3`. All parent
inputs, rooftop/battery enablement and custom economics defaults are inherited;
only the ground asset is added. The immutable scenario source reference stores
the preset definition, version and hashes. Nothing seeds or rewrites existing
saved scenarios, results, PVGIS/FX sources or EMS archives.

No production is attached while orientation and AC/loss/clipping applicability
remain unresolved. `POST /api/scenarios/production/presets/S4` requires:

- Matching coordinates, +07 offset and 15° tilt, with an explicit source azimuth.
- An explicit `power_stage`, plus reference inverter rating for already-clipped
  output. Unknown source inverter must not be invented.
- `confirm_source_applicability: true` and `losses_already_included: true`.

These represent a **user-confirmed assumption**, not independently verified
evidence. Metadata retains that status and the original uncertainties. If the
user cannot accept such an assumption, leave the copy incomplete pending the
original source. The UI leaves the basis selector unselected and confirmation
unchecked; importing a source alone does not save/recalculate scenario inputs.

Python repeats each month's 24 energies over every 2019 calendar day. For each
one-hour interval, divide kWh by one hour, then by 550 kWp. The generated CSV
uses the existing `timestamp,power_kw_per_kwp,quality_flag` contract, all 8,760
unique aligned starts from `2019-01-01T00:00:00+07:00` through
`2019-12-31T23:00:00+07:00`. Quality is
`repeated_monthly_day_old_system_reconstruction`. The existing CSV validator
checks alignment/coverage; raw CSV, normalized data, quality and provenance are
stored by the existing immutable production store. Identical confirmations
reuse the same content identity, including across restarts.

No extra 14% loss factor is applied. Existing before-limit AC-cap logic clips
once and reports the reduction; already-clipped input requires the same
reference inverter and does not clip twice (unrecoverable source clipping is
null). Design changes require matching production. S4 source capacity is bound
to 550 kWp and loss provenance to 14%; it cannot silently resize the absolute
table or change its reported loss basis.

## Connection, economics and missing inputs

Both original meter modes remain in the existing ground controls and metered
engine. Behind-meter production joins building PV/battery dispatch, followed
by the shared meter cap. Each asset receives a proportional share of that
interval's available-PV allocation, export and curtailment; sums balance and
credit is deducted once. Separate-meter output has its own inverter/export cap,
curtailment and sales; building imports and monthly demand charges are unchanged.
Two independent S4 copies retain the two modes and result identities.

The preset does not invent inverter rating, land/usable fraction, module
dimensions, row count/pitch, setbacks/access area, meter limits, sale price/tax,
capital or recurring costs, or connection approval. Original roof area is not
borrowed. Missing physical prerequisites block calculation; missing financial
prerequisites allow physics and retain null affected economics. The image's
2,367,628 THB is not used or interpreted as revenue/savings/price.

The selected parent identifies inherited equipment. As in all current custom
scenarios, stored lifecycle NPV/IRR/payback retain the engine's labelled S0
financial reference; selecting another Economics baseline changes only the
labelled operating comparison. Corrected mode remains the new-copy default,
with unchanged cyclic battery boundary and no terminal energy credit.

## Exact UI steps

Use README setup/run commands, restart Python to load these routes and rebuild
the frontend (`npm.cmd --prefix frontend run build` for single-server delivery).

1. Open **Scenarios & EMS**. Select **Scenario template → S4 · Ground PV —
   550 kWp**, choose **Copy baseline** and a unique name, then **Create custom
   scenario**.
2. Select **Connection mode**. Supply inverter rating, explicit independent
   land/layout inputs and the applicable shared/separate meter export cap.
   Review inherited rooftop/battery and economics assumptions.
3. Enter a confirmed or explicitly assumed orientation, using the project's
   north-based convention. Inspect the bundled reconstruction notices/months,
   select **Preset production AC/clipping basis**, explicitly confirm its
   applicability/loss inclusion, then **Attach bundled S4 production**.
4. Supply available sale/cost inputs and statuses; leave unknowns blank.
   **Save revision → Recalculate saved scenario**. Inspect input energy separately
   from clipping/export curtailment and delivered/sold energy.
5. Open **Economics** and choose the custom scenario. Create a second S4 copy
   with the same parent/design and the other mode for comparison. Editing one
   copy keeps other copies and protected baselines intact.

## Changed files and checks

- `backend/app/presets.py`, `presets/S4.json`, `presets/S4-monthly-day.csv`:
  source-controlled design/data, Decimal reconciliation, guarded CSV expansion.
  `.gitattributes` fixes preset text to LF for stable hashes on fresh Windows
  and Linux checkouts.
- `scenario_api.py`, `scenarios.py`: template discovery, optional preset creation,
  immutable production import and saved template identity; no database migration.
- `pv_assets.py`: S4-specific absolute-capacity/loss binding through the existing
  production boundary; ordinary baseline/provider sources are unaffected.
- `frontend/src/ScenarioView.tsx`, `GroundControls.tsx`, `styles.css`: template
  choice, parent selection, source notices/reconciliation, confirmation/attach,
  responsive table/select. Existing simulation/Economics flows are reused.
- `backend/tests/test_presets.py`, `frontend/tests/s4-preset.cjs`: source, copies,
  modes, conservation/limits, missing finance and actual browser flow.
- README, specification, methodology and production contract document the change.

Verified:

- Full Python suite: **111 tests PASS**, including five new focused S4 tests.
- All 288 source-cell derivations, exact monthly/annual Decimal totals, 8,760
  aligned unique timestamps/flags, interval energy, before/after clipping and
  capacity/design/loss binding: PASS. No second capacity/loss multiplier.
- Fresh catalog/empty DB, every parent choice, incomplete physical inputs,
  explicit basis confirmation, repeated import identity, saved revision/restart
  isolation and stale-result guards: PASS.
- Both meter modes, zero/shared export caps, proportional asset export totals,
  unchanged separate-meter building imports/demand, and missing money: PASS.
- Protected reconciliation: **175,913 comparisons PASS**, all 48 monthly bills;
  max monthly bill difference 5.82e-10 THB, annual monetary 2.55e-8 THB.
- TypeScript/Vite production build: PASS. No new dependencies.
- S4 browser flow on actual FastAPI/SQLite at port 8017: PASS, four groups;
  select/create -> source confirmation -> attach -> save -> calculate -> reopen
  independent copies -> Economics with explicit unavailable financial metrics.
  QA physical completions are hypothetical test inputs, not preset defaults.
- Desktop/mobile screenshots inspected; 390px layout has no page overflow.
  The first browser run found table/select overflow; scoped CSS fixed it and
  the final suite passed. No uncaught frontend runtime errors.
- Existing 4A and 4B browser suites: PASS (custom revisions/reopen, ordinary
  CSV/hypothetical sources, both modes, missing finances, costs and mobile).
- Python `pip check`, Git whitespace check and original workbook/reference
  hashes: PASS. No dependency install or database migration.

Artifacts are ignored under `frontend/test-results/` (`s4-preset-checks.json`,
`s4-desktop.png`, `s4-mobile.png`, `s4-source-desktop.png`, `s4-source-mobile.png`)
and `data/processed/`. QA uses a separate DB; its server was stopped after
verification. Ordinary saved scenarios are not edited. Original plant-image cell verification
and AC/orientation verification could not be performed without the source.
No new live provider request, hosted deployment, physical control or 3D work.
