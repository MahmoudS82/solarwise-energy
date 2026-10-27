# Milestone 5 — PVGIS production and Solar Explorer

Completed 2026-10-26 locally; no hosted deployment. Protected S0–S3 calculations,
original workbook and reference images are unchanged. FX, ESP32 and physical
device commands remain outside this milestone.

## Delivered

- Python-only, fixed-origin PVGIS 5.3 `seriescalc` adapter with explicit ERA5,
  fixed crystalline-silicon design, capacity/site/mounting/tilt/azimuth/losses,
  terrain horizon and requested historical years. Current official documentation
  and the actual successful response were inspected before choosing this route;
  v6 exists but is not silently substituted. References and exact production
  semantics are in [production-contract.md](production-contract.md).
- Immutable SQLite raw-response cache and aligned solar analyses; original bytes,
  request/URL, retrieval UTC time, source/design metadata, response/content hashes
  and interval flags persist across restarts. Successful identical requests are
  cached; timeout/coverage/rate-limit/network/invalid-response failures are explicit.
- Explicit UTC boundary-year coverage and overlap integration of ERA5 HH:30
  centred one-hour averages into building-clock interval-start averages. W→kW
  normalization, complete coverage validation, outside-window counts and energy
  residual are recorded. No silent shifting/filling/remapped years.
- Solar Explorer map and coordinate inputs, one shared design, provider period,
  annual energy/yield, monthly chart/values, inspectable daily profile and full
  provenance. A/B uses identical design and instants; it is not optimization.
  Original building/site/profile/tariff remain protected. Counterfactual
  historical-load/new-location labeling is visible.
- Save production, then explicitly attach to an independent custom rooftop or
  ground asset. This creates a saved revision and stale prior results. Scenario
  source-dependent design edits require matching production; local inverter caps
  recalculate independently. Ground geometry/enablement/prices are never guessed.
- New schema-3 copies explicitly use corrected economics: every year 0..H, H≤25,
  analytical unique-root IRR statuses and cyclic annual battery initial/final
  energy with **THB 0** terminal credit. Workbook compatibility remains selectable;
  legacy schema-1/2 revisions retain their effective compatibility mode. Old custom
  engine results are stale/retained, never silently rewritten. S0–S3 stay original.

## Actual real-provider check

The live Python adapter fetched two successful official-provider responses on
2026-10-26 at 14:08:47 and 14:08:50 UTC (an earlier 1-kWp probe independently
inspected provider timestamps/units). The design was the same at both locations:
100 kWp, 15° tilt, 180° clockwise-from-north azimuth (provider aspect 0), 14%
aggregate loss assumption, free-standing, 100-kW local cap, historical 2019.
These are example **simulation assumptions**, not verified project equipment.

| Item | Bangkok A | Cairo B |
| --- | --- | --- |
| Coordinates | 13.74, 100.53 | 30.04, 31.24 |
| Modeled/available annual energy | 147,278.723 kWh | 177,359.758 kWh |
| Available specific yield | 1,472.78723 kWh/kWp | 1,773.59758 kWh/kWp |
| Additional hourly-cap clipping | 0 kWh | 0 kWh |
| Selected-window energy residual | 0 kWh | 0 kWh |
| Raw / contributing / outside-window rows | 17,520 / 8,760 / 8,760 | 17,520 / 8,760 / 8,760 |
| Raw response SHA-256 | `9f0ba8e59217cabc96aca764330bb924e3b363105c18f43f9e01251195f899d4` | `2851bfd862040d914f5d29b7f51f26ce44ecb7a9a5a40b40e230f4b7826ae2b2` |

Both requests cover UTC 2018–2019 so every hour of the **same UTC+7 building-clock
2019** is available. Cairo's site-offset label does not shift weather physics or
building tariffs. These values do not describe measured output of a relocated
building, an optimized design or an approved investment/connection.

The raw responses/analyses are in ignored `data/local/solar-live-qa.sqlite3`;
`data/processed/solar-live-check.json` records the live run. Repeating the optional
command can report cache hits rather than new network calls. Browser tests used
these actual cached responses; they are not mocked PVGIS successes. Browser
egress was enabled for the final OpenStreetMap visual check; the restricted-egress
run also exercised explicit tile failure while coordinate selection still worked.

## Verification performed

| Check | Observed result |
| --- | --- |
| Protected workbook reconciliation | PASS: 175,913 comparisons, all 48 monthly bills; max bill difference 5.82e-10 THB; max annual monetary difference 2.55e-8 THB |
| Python suite | PASS: 47 tests (35 existing baseline/API/persistence/meter tests + 12 Solar/finance tests) |
| Deterministic provider tests | Explicitly synthetic sawtooth fixture; W normalization, N/E/S/W conversion, centred timestamps, fractional overlaps, year/leap-year/boundary coverage; gaps/duplicates/instantaneous/dataset/unit/NaN/echo errors rejected |
| Cache and failure tests | Restart reuses response; design changes separate identities; local cap reuses provider response; corruption rejected; timeout/network/400/404/429/529/503/invalid JSON mapped without production fallback; Retry-After retained |
| Source attachment | Save/attach/revision/recalculate; scenario isolation, unchanged source/tariff, built-ins forbidden, stale retrieval 409, mismatched design 422 |
| Both PVGIS ground modes | Interval checks pass; separate-meter building imports/demand unchanged; zero export curtails output; behind-meter reduces building import and shared cap holds; unknown money stays unavailable |
| Finance and battery | All selected years tested at H=1,10,25; year-25 discounted contribution verified; undefined payback explicit; cyclic recurrence/limits/no simultaneous operation verified with grid charging on/off; explicit compatibility reproduces original S2 bill/NPV |
| Persistence regression | Save/reopen with a new backend application and independent database connection preserves revisions/results; no browser-only storage |
| Frontend production build | PASS: TypeScript and Vite build |
| Solar browser workflow | PASS: map → coordinates → real cached fetch → annual/monthly/daily inspection → save → attach → actual Python recalculation → reload/reopen; equal-design A/B and unchanged protected S0 |
| Browser states | Empty initial state, delayed real response/loading, draft-design stale guard, offline/reconnect, explicitly mocked rate limit and real-cache retry recovery |
| Existing browser regressions | Overview 10 checks, 4A workflow and 4B workflow passed; 4B's old numeric bill fixture explicitly selects workbook compatibility |
| Visual/responsive inspection | Actual OSM map, controls, comparison/daily charts and desktop/mobile screenshots inspected; 390px page has no horizontal overflow; scenario economics selector overflow fixed |
| Dependencies and syntax | `pip check`, `compileall`, production build passed; npm install audit reports zero vulnerabilities after compatible Vite/Playwright dev-tool fixes |
| Original sources | Workbook and both image SHA-256 hashes still match `source-audit.md` |

Baseline tolerances are unchanged: 1e-6 kW/kWp, 1e-5 kWh, 0.01 THB (other
baseline tolerances unchanged). Custom interval power/energy/cap/allocation and
cyclic-energy tolerance: 1e-6. ERA5 complete-interval coverage tolerance: 1e-6
seconds; echoed design numeric tolerance: 1e-6. No missing interval allowance.

Artifacts (generated/ignored): `frontend/test-results/solar-checks.json`,
`solar-controls.png`, `solar-comparison.png`, `solar-desktop.png`,
`solar-mobile.png`, `solar-mobile-viewport.png`; existing browser regression artifacts and
`data/processed/reconciliation.json`. Tests use isolated QA databases. QA-owned
servers are stopped after verification; a pre-existing service on port 8000 was
left alone, so this run used backend 8015 and preview 4173.

## Main files and data flow

`pvgis.py`: provider request/cache/validation/alignment/analysis →
`solar_api.py`: fetch/compare/inspect/save/attach → immutable production ID in
`scenarios.py` schema-3 revision → per-asset validation in `pv_assets.py` →
`metered.py`: building/plant dispatch, caps and ledgers →
`custom_economics.py`: explicit battery/finance basis → revision-bound SQLite
result → `SolarExplorer.tsx` / `ScenarioView.tsx` / `GroundControls.tsx`.
The protected workbook/import/calculation/reconciliation path remains separate.
Setup, ordinary run and opt-in real-network/browser commands are in `README.md`.

## Limits and next milestone

ERA5 only; no automatic SARAH/v6 fallback, forecasts, measured PV or multi-year
weather optimization. Only exact 2019 production attaches to this workbook;
other weather years are inspection only. Fixed UTC offset, no timezone/DST
lookup; comparisons intentionally use one building-clock year. PVGIS terrain
horizon is not detailed nearby-object/row shading. Layout is area validation;
rooftop feasibility and source panel-rounding issue remain unverified.

The configured inverter is an additional **hourly-average cap**; true subhourly
clipping/efficiency cannot be reconstructed, provider implicit losses cannot be
disaggregated, and aggregate loss assumptions must exclude that extra cap loss.
Sale prices/connection eligibility/costs are user assumptions, not approvals.
Missing financial inputs remain missing. Corrected finance still uses the saved
workbook escalation/degradation and one-replacement simplifications; it is not
complete investment/tax/debt modeling. Cyclic battery operation represents a
repeated operating year, not commissioning. Legacy compatibility remains unequal
in terminal energy and must not be mixed into a fair control comparison.

Next: dedicated load/economics analysis and EMS comparison on identical equipment,
production, tariff and cyclic boundary assumptions, with source-quality and
financial sensitivities. FX and ESP32 remain separately scoped milestones.
