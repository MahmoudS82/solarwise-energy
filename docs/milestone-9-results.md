> Historical report: Settings & Data was subsequently removed at the user's request, including its API, source components and dedicated tests. It is no longer an available feature. See scenario-management-results.md for the replacement work.

# Milestone 9 — Settings & Data; Live Loads deferred

Completed locally on 2026-10-26. The user requested continuing software work
without using Live Loads now. Hardware/8B is therefore deferred; the existing
8A demo remains opt-in, isolated and inactive unless explicitly started. The
next unfinished specification view, Settings & Data, is implemented read-only.
No ML, new EMS rule, physical command, source replacement or global editor added.

## Implemented behavior

Open `/#settings` using the same Python/Vite servers. The page provides:

- Workbook filename, SHA-256, exact source range, period, interval duration,
  hourly-average power basis and explicit assumed Bangkok clock.
- Building-hour versus floor-hour quality counts, all seven floors and original
  flag definitions, filled floor-component energy versus mixed-hour energy.
- Protected tariff, rooftop, battery and finance inputs with original units,
  source-cell references and raw literals/formulas. Original input THB remains
  labelled even when result display currency changes elsewhere.
- Original approximate site, unverified orientation, independent protected
  rooftop profile identities and workbook-derived panel/capacity assumptions.
- Local scenario/revision/result/production/PVGIS/FX/EMS inventory and current
  versus stale/uncalculated custom scenario counts. Demo data is excluded.
- Configured PVGIS adapter/dataset/period and latest stored retrieval, FX cache
  identity/date/basis/rates with stale/missing/invalid status, environment key
  names and retained calculation limitations.

Provider connection status is **not checked**. Opening/refreshing this page
performs no PVGIS/FX fetch, simulation or telemetry activation and writes no
records. It does not change saved source/currency/scenario assumptions. It
exposes no arbitrary environment values, secrets or absolute machine paths.
Counts are local inventory, not a claim all archived content is valid/current.

The source guard is reused: missing/changed workbook means assumptions/quality
are unavailable, while independently readable storage remains inspectable. Old
inputs are not presented as current. Existing calculation APIs retain 503 on
source failure. A transport failure can retain a dated metadata snapshot with
an explicit failed/offline/stale notice and retry.

## Main files and data flow

`workbook.py` / unchanged protected model + existing SQLite metadata/cache →
`backend/app/settings.py` → read-only `GET /api/settings` →
`frontend/src/SettingsData.tsx`. `main.py` registers the router; `main.tsx` replaces
the planned navigation label with a working dedicated route. Styling follows
the existing navy/light/card system. No new dependencies or environment keys.

Input edits still belong to versioned custom scenarios. Protected originals,
their import/calculation/reconciliation rules and the existing PVGIS/FX/EMS
services are unchanged. Inspection uses FX integrity/expiry helpers, never its
fetching methods. Demo receiver/producer/storage are not used by the catalogue.

## Verification actually performed

| Check | Result |
| --- | --- |
| Full Python suite | PASS: 95 tests, including all 89 prior tests and 6 new catalogue tests |
| Source/assumption checks | PASS: SHA, 8,760 building hours, 61,320 floor-hours, preserved flags, exact tariff cell/units, panel count and profile identities |
| Read-only/domain isolation | PASS: repeated inspection leaves scenario database/workbook SHA unchanged; no provider fetch or demo activation; POST/PUT/DELETE rejected, query overrides rejected |
| Revision status | PASS: empty → uncalculated → calculated → edited/stale custom scenario, correct revision counts |
| Missing/changed source | PASS: old assumptions/quality suppressed, independent inventory retained; original Overview still returns 503 |
| FX/storage edge cases | PASS: explicitly synthetic fresh/stale/corrupt FX fixtures and unavailable storage, no refresh/zero substitution |
| Protected reconciliation | PASS: 175,913 comparisons, all 48 monthly scenario bills and physical checks; S0–S3 unchanged |
| Frontend build | PASS: TypeScript check and Vite production build |
| Settings browser | PASS: 5 recorded workflow groups against actual Python catalogue plus labelled UI fixtures; source cells/counts, no provider/demo requests, unchanged Overview, loading/error/retry, offline/reconnect, changed/empty/unavailable states |
| Existing Overview browser | PASS: all 10 recorded checks including S0/S2, original flags, failure/retry, offline/reconnect and mobile layout |
| Desktop/mobile | Screenshots inspected at 1512px desktop and 390px mobile; no horizontal page overflow at 390px |
| Environment/originals | `pip check` and Python compileall passed; workbook and both original reference SHA-256 hashes match the audit |

No live provider request was made for this milestone. Existing stored real
PVGIS/FX records were inspected as cache, not described as fresh network checks.
Source/FX/error UI fixtures and unit responses are explicitly test-labelled.
Baseline tolerances remain unchanged; maximum monthly bill difference remains
5.82e-10 THB, annual monetary difference 2.55e-8 THB.

Generated/ignored artifacts: `frontend/test-results/settings-checks.json`,
`settings-desktop.png`, `settings-desktop-viewport.png`, `settings-mobile.png`,
`settings-mobile-viewport.png`; existing `data/processed/reconciliation.json`.
QA used existing `solar-live-qa.sqlite3`; its demo store was separate and never
started by the catalogue/browser checks. Local QA servers are stopped afterward.
README contains exact setup, run and focused/full verification commands.

## Limits and next software work

This slice is inspection only: no global editing, hardware configuration,
delete/replace, backup/export or network health probe. Inventory is inspected at
request time and can change as users save elsewhere. Current-scenario status
uses the existing revision/engine/source identity; a count is not a full archive
integrity scan. Original source/tariff/design/finance/retrospective EMS limitations
remain explicit. Live Loads/8B remains deferred, with no invented hardware choices.

Next analysis work should separately define fixed-settings EMS sensitivity or
chronological held-out validation before performance-generalization/ML claims.
Only the supplied 2019 building year is available; no new measured year or
independent test site is invented. Any future ML milestone needs an explicit
forecast target, horizon and leakage-safe time split rather than automatic
addition to physical dispatch.
