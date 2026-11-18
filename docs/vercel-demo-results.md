# Vercel Hobby demo preparation — 2026-11-09

Prepared and tested locally; no Vercel account/project, deployment, Git commit
or push was created. Three.js/3D, hosted simulations and hardware remain outside
this task. Existing S4 and single-server work in the checkout was preserved.

## Delivery and data boundary

The publication build is a Vite static site with Overview and Economics only.
`VITE_DEMO_MODE=true` is embedded at build time; `npm run build:demo` sets it
for its build subprocess. The local default remains API-backed. Currency is
THB only in the demo; FX conversion and rate refresh controls are absent.
The banner says **Demo — precomputed results** on every page.

`app.export_demo` imports original workbook inputs, calls `run_model`, then
uses `reconcile.make_report` against comparison-only cached targets. A failed
baseline/physical/source preservation check prevents export. The API and exporter
share the extracted, unchanged `overview.project_overview` projection. Python
`economics.project` supplies ledgers, cash flows, NPV, IRR/payback statuses and
comparison bases; `economics.comparison` precomputes every exported selection
pair. No energy, tariff or financial algorithms were moved into TypeScript.

The checked-in publication data lives under `frontend/demo-data/demo/`:

- `manifest.json`: version, UTC export time, units, period, source/engine and
  scenario/revision identities, file SHA-256 allowlist, omitted S4 explanation.
- `overview/S0..S3/2019-MM.json`: 48 chunks; each contains one scenario/month's
  full-month bill/common annual metadata and per-day 24-hour records/totals.
  Quality flags and source assumptions are preserved, including filled floors.
- `economics/S0..S3.json`: four independent annual projection records with full
  monthly ledgers, cash flows and nullable financial metrics/statuses.
- `comparisons.json`: small Python-produced pairwise compatibility/difference
  records; the browser only selects the pair.
- `verification.json`: validation count/tolerances/physical checks and selected
  hour/month/annual figures, without raw workbook targets or filesystem paths.

There are **55 approved JSON files**, approximately **14.7 MB** uncompressed
for all four years-of-results. Initial Overview loads the manifest and only
**S0 / April** (~293 kB uncompressed, ~19 kB gzipped for the month). Other
scenario/month chunks load on selection. Selecting an hour needs no request.
Economics loads only its selected records plus comparison metadata.

The build emits only the manifest allowlist; `publicDir` is disabled. No XLSX,
SQLite, source upload, private name/evidence text or credential is copied into
`dist`. A deliberately added unapproved JSON/SQLite fixture was excluded by the
build-assets test. Build-time hashes reject tampering/missing files/unsafe paths;
browser hashes detect changed/mixed snapshots rather than silently combining
different exports. JSON has LF attributes for consistent fresh Windows/Linux
checkouts. Unknown/corrupt/missing data has explicit error/retry states.

Backend-only sidebar links/controls are hidden. Direct hash navigation to
`#scenarios`, `#solar`, `#load`, `#ems`, `#live` shows an unavailable/local-app
message without mounting those views. No API, write, SSE or provider request is
made. The demo's request-like identifiers in the transport are lookups, not
HTTP requests to `/api`. The only public HTTP data requests are `/demo/*.json`.

## S4 selection and limitation

Read-only inspection found **no saved scenarios in the ordinary local database**,
so there is no real configured/calculated S4 to publish. Current public JSON is
S0–S3 only. S4 is visibly omitted, with missing prerequisites disclosed:

- Save an S4 copy and choose the parent baseline and connection mode.
- Explicitly confirm/assume direction and loss-adjusted AC/clipping applicability
  and attach matching production. The original plant table remains unavailable;
  the existing source is the labelled old-system reconstruction.
- Supply inverter rating, independent land/layout and the applicable export cap.
- Calculate the saved revision successfully before export.

Missing sale price/tax, capex/O&M/lease/connection costs do **not** prevent export
of a valid calculated physical result; affected economics remain null. Those
are optional-to-export prerequisites for complete financial results, not zeros.

The export command accepts explicit publication-approved `--s4 custom-ID`
selections with `--database`. It reads through `ReadOnlyStore` (`mode=ro`,
`query_only`), performs no migrations/writes, checks current source/engine/revision
and physical/year coverage, and publishes at most one copy per meter mode.
Names are public aliases **S4-behind / S4-separate**; private upload names and
evidence notes are omitted, while source hash/design/quality/limitations remain.
Snapshot checks reject a revision change between Overview/Economics reads.

Published S4 Overview distinguishes source input, inverter-available output,
actual plant exports and export curtailment. Separate-meter plant production is
excluded from the building chart/import balance. Behind-meter export attribution
and no-double-credit accounting remain in the metered engine. Finance mode,
horizon, battery boundary and missing metrics remain explicit. No test or QA
scenario is auto-selected or promoted into the checked-in public data.

## Verification performed

| Check | Result |
| --- | --- |
| Full Python regression suite | PASS, 116 tests in 244.744 s |
| Focused export tests | PASS, all five, including final publication metadata |
| Protected reconciliation inside export | PASS, 175,913 comparisons; all 48 monthly bills |
| All exported baseline hours/months/annual values | Exact equality to independent Python results, 8,760 intervals/scenario and preserved floor flags |
| Fixed export metadata reproduction | PASS, all generated bytes/hashes identical on two independent exports |
| Selected S4 test exports | PASS in temporary test DB: both meter modes, aligned hours, fixed source input, cap limits, null money and stale rejection |
| Private DB/notes | PASS: selected fixture DB SHA unchanged; private names/evidence absent from output |
| TypeScript/Vite normal build | PASS; no demo JSON emitted |
| TypeScript/Vite demo build | PASS; checked static allowlist emitted |
| Build asset tests | PASS: full export, unapproved files excluded, tamper/path/manifest failures |
| Demo browser | PASS, five groups; actual exported files with separately labelled failure mocks |
| S4 demo browser fixture | PASS, isolated hypothetical completions: both modes, source versus exports, null finances, Economics/mobile and no API calls; not published |
| Local API-backed browser | PASS: existing Overview suite (10 checks), custom 4A save/recalculate/reopen suite, Economics THB bills/comparison/currency selector/mobile |
| Clean frontend installation/build | PASS: `npm ci` then `npm run build:demo`, isolated copy without workbook/backend/SQLite |
| Desktop/mobile | Screenshots visually inspected; 1512px / 390px, no horizontal page overflow |
| Dependencies and source integrity | `pip check` PASS, original workbook and both reference hashes unchanged |

The initial clean-install attempt had an incomplete offline npm cache; restricted
network/file permissions prevented that attempt. Retrying in an inherited-ACL
isolated folder with network access installed the same locked dependencies
successfully (26 packages), and its frontend-only build passed. No dependency
upgrade or global package installation was used to solve it.

Selected actual S2 export check (2019-04-29 14:00–15:00, +07:00):

| Output | Export = Python |
| --- | ---: |
| Building load | 843.851986244856 kW hourly average |
| Building PV | 44.928749999999994 kW hourly average |
| Grid import | 798.923236244856 kW hourly average |
| April full-month building bill | 832,313.5925559618 THB |
| Full-2019 building bill | 9,409,067.949082999 THB |
| Full-2019 grid import | 2,067,477.8884010394 kWh |

The API/JSON projection preserves exact model floats. Baseline-to-workbook
tolerances remain unchanged: 1e-6 kW, 1e-5 kWh, 0.01 THB, 1e-8 fractions,
1e-7 years/IRR. Maximum monthly bill difference is 5.82e-10 THB; annual monetary
2.55e-8 THB. Undefined S3 IRR remains explicitly unresolved, never fabricated.

Browser evidence is ignored under `frontend/test-results/`:
`vercel-demo-checks.json`, `vercel-demo-desktop.png`, `vercel-demo-mobile.png`.
Economics desktop/mobile screenshots and the separate
`vercel-demo-s4-checks.json` / `vercel-demo-s4-mobile.png` document those views.
The recorded requests demonstrate same-origin static GETs only: no `/api`, other
localhost service, write, SSE or PVGIS/FX request. Mocked 404/corrupt JSON tests
exercise retry/integrity states; other figures use the actual exported data.
API-backed regression browser artifacts remain their existing separate files.

Optional S4 UI verification used `backend/tools/export_demo_fixture.py --output
data/processed/vercel-clean-build/demo-data/demo` from the repository root, then
rebuilt/previewed that isolated frontend copy on 4181 and ran
`node tests/demo-s4.cjs` from the ordinary frontend. The tool refuses the actual
publication directory. All completed layout/inverter/export-limit inputs in
that fixture are hypothetical QA assumptions; the real publication manifest
still contains only S0–S3. No approved real S4 result is implied by this test.

## Commands and deployment settings

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m app.export_demo
..\.venv\Scripts\python.exe -m unittest discover -s tests
..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_demo_export.py
```

From `frontend/`:

```powershell
npm.cmd run build:demo
$env:VITE_DEMO_MODE = 'true'
npm.cmd run preview -- --port 4180
```

In another terminal in `frontend/`:

```powershell
$env:DEMO_URL = 'http://127.0.0.1:4180'
node tests/demo.cjs
node tests/demo-assets.cjs
```

The normal local build was separately written to
`data/processed/local-frontend`, served by FastAPI on 8018 with separate QA
scenario/demo databases. No user server or ordinary saved scenario was changed.
Owned QA servers on 8018/4180/4181 were stopped after verification.

Vercel **Root Directory frontend**, **Vite**, **Node 22.x**, install
`npm ci --no-fund --no-audit`, build **npm run build:demo**, output **dist**,
**VITE_DEMO_MODE=true** for Production/Preview. `frontend/vercel.json` supplies
install/build/output and revalidation headers. Hash navigation requires no SPA
rewrite or backend proxy. GitHub import steps are in README. The source-controlled
JSON must be committed with the code; Vercel never needs local Python/SQLite.

Official references checked 2026-11-09:
[Vite](https://vercel.com/docs/frameworks/frontend/vite),
[root/build/output settings](https://vercel.com/docs/builds/configure-a-build),
[Hobby non-commercial personal-use terms](https://vercel.com/docs/plans/hobby).

## Files changed

- `backend/app/overview.py`, `main.py`: one shared projection for API/export.
- `backend/app/export_demo.py`, `backend/tests/test_demo_export.py`: verified
  scoped export, read-only selection, safe provenance and regressions.
- `frontend/demo-data/demo/`: approved S0–S3 JSON and validation manifest.
- `frontend/src/dataSource.ts`, `main.tsx`, `EconomicsView.tsx`, `Currency.tsx`,
  `types.ts`, `styles.css`: static lookup/integrity, read-only UX and shared views.
- `frontend/scripts/`, `vite.config.ts`, `package.json`, `package-lock.json`,
  `vercel.json`: validated static output, reproducible build and Node version.
- `frontend/tests/demo*.cjs`, `backend/tools/export_demo_fixture.py`: browser,
  build-isolation and explicit QA-only S4 completion checks. Fixture export is
  restricted to ignored `data/processed/`, never the publication directory.
- `.gitattributes`, `.gitignore`, `.env.example`, README, specification and
  methodology: data bytes, ignored secrets/artifacts, flags and exact instructions.

## Remaining limitations

No actual Vercel deployment, public URL, account eligibility, CDN/production
headers or hosted performance was exercised. The project is prepared for import;
it has not been published. S4 is absent from the approved release until a real
saved copy is completed/calculated and explicitly selected. Its original source
orientation/AC evidence remains unresolved. This dated demo cannot edit, save,
recalculate, query locations or show live device/FX data. Local app use remains
the route for those workflows; future exports are deliberate reviewed updates.
