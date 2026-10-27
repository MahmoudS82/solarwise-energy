# Milestone 7 — sequential Load Analysis and battery EMS comparison

## 7A completion gate — before 7B implementation

Completed first on 2026-10-26. `load_analysis.py` reads the existing authoritative
hourly source and adds a separate, read-only literal import for AC summaries.
`LoadAnalysis.tsx` exposes inclusive date ranges, multiple floor selection,
daily profiles, monthly energy, a rectangular-step duration curve, coincident
versus individual floor peaks, source quality and supported AC summaries.

Before any 7B implementation, six focused Python tests passed (full-year and
range/floor aggregation, duration energy, opposing synthetic peaks, quality
flags, AC units/coverage and API boundaries), TypeScript/Vite build passed,
175,913 baseline comparisons passed, and the actual-browser Load Analysis
workflow passed all four recorded checks. Desktop/mobile screenshots were
visually inspected; no horizontal page overflow at 390px. The changed-source
UI response was an explicitly labelled mock; successful data came from Python.

Whole-year energy remains 2,183,946.150447155 kWh. AC's pasted monthly literals
sum to 1,203,145.706412785 kWh; annual floor totals reconcile. Monthly AC is
available only for complete whole-building months. Floor AC is annual only;
partial periods and floor/month combinations remain unavailable. No hourly AC
curve is generated. Exact supplemental references: `Monthly_AC_Summary!B5:C16`
and `AC_By_Floor!B4:B10`; formula summaries are recalculated, never copied caches.

Generated gate artifacts: `frontend/test-results/load-checks.json`,
`load-desktop.png`, `load-mobile.png`, `load-mobile-viewport.png` and
`data/processed/reconciliation.json` (all ignored). Existing engines, input
snapshots and production/FX records have not been modified by this page.

## 7B delivered behavior

Implemented only after the 7A gate. `ems.py` compares saved simple TOU rules
with an explicit on-peak import target and charge rule using one corrected
schema-3 custom snapshot. Both use the same source load/PV availability, enabled
equipment/capacities, meters/export limits, tariffs and finance. No target search,
forecast, ML, flexible-load shifting or physical command was added.

Both receive the **same explicit initial stored energy** and must return to it
within 1e-6 kWh. No independent cyclic-state solve is used. Failed terminal
conditions remain visible with physical diagnostics/bills, but fair savings are
null; no final top-up or terminal-energy credit is invented. Battery-disabled
cases are not applicable. Current-row hourly averages and previous energy alone
drive dispatch; prefix invariance is tested. This is in-sample retrospective
replay, not an instantaneous/deployment-ready controller or out-of-sample claim.

The dedicated `/#ems` view shows shared inputs, saved rule settings, monthly
actual on-peak billing maxima/times/charges, annual building/import/combined
costs, grid imports, AC charging/discharging, PV/grid charging, losses and AC/
cell-side throughput. Daily before/after import and SOC profiles retain interval
versus boundary-state meanings. Target exceedances show count/max/above-target
energy and overlapping power/energy limitation counts. These are grid-served
exceedances, not unserved load. Shared FX formats result money only.

Comparisons have separate immutable config/source/settings snapshots, source
revision, EMS engine version, input hash and full annual result hash in
`ems_comparisons`. A metadata index keeps listing independent of large hourly
arrays. Reopen/restart retains identity and settings. Changed source/revision/
engine marks an archive historical; it does not replace source scenario results.
GET day filtering retains the full annual result identity. Original quality flags
remain in saved interval diagnostics. API requests never accept physical commands.

## Observed example — no forced improvement

Actual supplied-year replay using S2 equipment (20 + 74.25 kWp rooftop PV,
200-kWh/100-kW battery, round-trip efficiency 0.9), saved supplied tariff/finance,
no ground plant, common initial/final **200 kWh**. Candidate target 500 kW,
off-peak charge target 100% SOC. These are explicit example simulation settings,
not approved limits or fitted optimum. Both boundary/physics checks passed.

| Annual result | Simple TOU | Peak-targeted 500 kW |
| --- | --- | --- |
| Building bill (THB) | 9,408,497.000927 | 9,419,980.168498 |
| Grid import (kWh) | 2,067,288.151741 | 2,066,067.505461 |
| AC charging (kWh) | 49,521.268158 | 37,314.805358 |
| AC discharging (kWh) | 44,569.141342 | 33,583.324822 |
| Battery losses (kWh) | 4,952.126816 | 3,731.480536 |
| AC in+out throughput (kWh) | 94,090.409501 | 70,898.130180 |
| Cell in+out throughput (kWh) | 93,960.000000 | 70,799.865226 |
| On-peak hours above 500-kW target | 851 | 679 |
| Maximum target excess (kW) | 298.923236 | 298.923236 |

The candidate reduced exceedance hours/losses but **increased** the annual bill
by 11,483.167571 THB (saving **−11,483.167571 THB**). A deliberately high 10,000-kW
target produced saving **−72,024.284741 THB**, also retained. PV-only charging
from a common 200-kWh start failed the terminal condition and correctly withheld
a fair-savings claim. There is no automatic search for a more favorable result.

The protected workbook S2 still starts at its original minimum and retains its
original 9,409,067.949083-THB bill. The EMS TOU value above differs because its
explicit common start is 200 kWh; this is not a baseline regression or a saving
attributed to EMS against that protected value. Native custom periodic dispatch
and stored lifecycle NPV/IRR are not rewritten by these comparisons.

## Full milestone verification

| Check | Observed result |
| --- | --- |
| Sequential delivery | 7A source/API/UI/tests/reconciliation/browser/visual gate passed and documented before 7B implementation |
| Protected reconciliation | PASS: 175,913 comparisons; all 48 monthly bills; max monthly difference 5.82e-10 THB and max annual money difference 2.55e-8 THB |
| Python suite | PASS: 75 tests (57 existing + 6 Load Analysis + 12 EMS); `pip check` and `compileall` passed |
| Load analysis | Full-year/month/floor/date sums match source; duration rectangle energy matches chronological energy; independent/coincident peaks separated with an explicit synthetic opposing-floor test; counts/flags retained |
| AC | Pasted numeric source cells only, MWh→kWh, monthly building and annual floor reconciliation, source SHA guard; partial/floor-month/hourly AC unsupported rather than invented |
| Dispatch identity/causality | Simple rules match all protected dispatch intervals at the same minimum start; both strategies' first 48 hours match a truncated-prefix replay at the same explicit start |
| Fixed boundary/fairness | Common start preserved; valid return-to-start cases pass; minimum-start/partial-target/PV-only terminal mismatches flagged; no terminal credit or per-strategy initial solve |
| Interval physics | Energy balance, recurrence, efficiency, SOC/power limits, allocations, loss identity and no simultaneous charge/discharge pass; disabled battery and tiny 2-kWh/unreachable-target cases tested |
| Tariff and cost | All 12 monthly on-peak peaks/charges and import energy/Ft/VAT/service independently checked; poor settings retain negative savings; no new lifecycle/control benefit claim |
| Meter/financial boundaries | Separate plant exports/revenue unchanged; shared zero cap holds; behind-meter credit not counted twice; missing plant terms retain known separate-mode building costs and unavailable affected totals |
| Persistence/identity | Independent store/application restarts reopen settings/results; different settings isolated; source edits mark historical; optimistic revision conflicts and corruption checks pass; source scenario unchanged |
| Frontend build | PASS: TypeScript and Vite production build |
| New browser flows | Load Analysis: 4 recorded workflow checks. Battery EMS: 7 recorded checks including real simulation, common boundaries, profiles, negative saving, flagged terminal condition, archive reopen/stale and failure/offline recovery |
| Existing browser integrations | Overview's 10 checks, custom scenario 4A/4B flows, Economics/real cached FX and Solar/real cached PVGIS flows all passed |
| Desktop/mobile inspection | Both pages visually inspected at 1512px desktop and 390px mobile; no horizontal page overflow. Controls, source quality/AC, before/after profiles and flagged results inspected |
| Original source preservation | Workbook and both reference-image SHA-256 values still match `source-audit.md` |

Baseline tolerances remain unchanged: 1e-6 kW/kWp, 1e-5 kWh, 0.01 THB and the
previous fraction/financial tolerances. New load sums/duration use 1e-7 kWh in
focused tests; AC reconciliation 1e-5 kWh. EMS interval power/energy/allocation
and terminal tolerance is 1e-6, simultaneous threshold 1e-9 kW. Monthly import
charge arithmetic is checked to six decimal places in focused tests.

Successful browser data are actual local Python computations. Mock responses
are labelled and restricted to explicit UI failures; Economics also retains
its labelled synthetic rounding fixture. The EMS meter unit tests use explicitly
hypothetical ground profiles to isolate topology, not claimed measured/PVGIS
plant output. Existing Solar/FX browser regressions use actual previously fetched
responses. No new external data source was introduced for this milestone.

New generated artifacts (ignored): `frontend/test-results/load-checks.json`,
`ems-checks.json` (including observed example totals/settings), `load-*.png`,
`ems-desktop.png`, `ems-controls.png`, `ems-profiles.png`, `ems-mobile.png`,
`ems-mobile-viewport.png`, `ems-flagged.png`, plus existing regression artifacts.
QA uses an isolated local database; verification used backend 8015 and preview
4173. QA-owned servers are stopped after checks. Exact commands are in README.

## Main files and remaining limitations

`load_analysis.py`: source ranges/floors, statistics, duration and AC literal
boundary → `LoadAnalysis.tsx`: dedicated source/quality plots. Separately,
saved scenario + immutable production references → `ems.rule_dispatch` via the
internal `metered.py` seam → unchanged meter/tariff/allocation calculation →
EMS physics/fairness/throughput diagnostics → immutable comparison archive →
`EMSComparison.tsx`. `Currency.tsx` continues display-only conversion.

One supplied year of hourly-average, partly filled data; supplied unverified
tariffs/costs/permissions and the documented holiday/15-minute demand limitations
remain. AC has no hourly series. Rules and parameters are evaluated on the same
year, with no held-out validation or optimality claim. Some charge/target/common
start choices cannot satisfy the terminal condition; the application flags this
instead of settling energy or fitting separate starts. Above-target imports may
remain even with fair energy boundaries. No new aging/standby loss/temperature,
flexible-load, forecast, ML or hardware model is introduced. Annual cost results
do not replace native scenario lifecycle finance or include dispatch-dependent
wear costs. Ground sale/connection assumptions retain their original status.

Next milestone: held-out validation of fixed control settings and documented
target/charge-rule sensitivities, supported by verified tariff/15-minute data
where obtainable. Hardware remains separately scoped.
