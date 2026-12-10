# Feature removal, UI refresh and one-link deployment — 2026-12-09

## Scope (user request)

1. Remove **Live Loads** and **Battery EMS** comparison.
2. Improve the frontend.
3. Make frontend + backend deployable behind a single link.

## Removed

- Backend: `app/live.py`, `app/ems.py` and their routers; the demo-telemetry
  database and lifespan producer handling in `app/main.py`; Live/EMS entries
  in `app/runtime.py`.
- Frontend: `LiveLoads.tsx`, `EMSComparison.tsx`, their routes, navigation
  links and CSS. "Scenarios & EMS" is now "Scenarios".
- Tests/docs: `test_live.py`, `test_ems.py`, `ems.cjs`, `live-loads.cjs`,
  `docs/live-device-contract.md`; remaining tests updated.
- Unchanged: battery storage/dispatch inside S2/S3 and custom scenarios, the
  metered engine, the workbook, protected results and demo export data.
  `/api/ems*` and `/api/live*` now return 404.

## Frontend refresh

- Readable type scale (most 9–10 px text raised to 11–13 px), hover/focus states.
- Overview power chart: kW axis title and adaptive ticks, grid import drawn
  dashed on top so it stays visible when equal to load, battery charge/discharge
  line for battery scenarios, a tooltip card for the selected hour, and
  pointer/arrow-key hour selection.
- Phones (≤600 px): bottom navigation bar and full-width content instead of
  a narrow left rail; filter controls no longer overflow.
- Page titles per view and an inline favicon (removes a console 404).

## Deployment

- `render.yaml`: one Docker web service, health check `/api/health`,
  `CHAMCHURI_DISK=ephemeral`.
- `app/runtime.py`: `CHAMCHURI_DISK=ephemeral` → `hosting: container`,
  non-durable storage label; the UI shows a visible notice. All routes stay enabled.
- `Dockerfile`: container `HEALTHCHECK`; comments updated.

## Checks performed

| Check | Result |
| --- | --- |
| Full Python suite (`unittest discover`, before adding runtime tests) | PASS, 96 tests |
| `test_runtime`, `test_web`, `test_vercel` after runtime change | PASS, 12 tests |
| TypeScript + production build, demo build | PASS |
| `tests/overview.cjs` against FastAPI-served build | PASS, 10 checks |
| `tests/ui-review.cjs` | PASS |
| `tests/economics.cjs` | Stopped at a step needing a pre-cached live PVGIS source (`tools.solar_live_check`); earlier steps, including renamed Scenarios links, passed |
| Container file layout run from a scratch copy with `PORT=10000` | health/index/overview/scenarios 200; `/api/ems/options`, `/api/live/demo/state` 404; SQLite created in `data/local` |
| Hosted notice with `CHAMCHURI_DISK=ephemeral` | Visible in browser |
| Desktop 1440 px / mobile 390 px screenshots | Inspected; no horizontal overflow, no console errors |
| Server memory after browsing all pages | ≈110 MB |

## Not verified

- Docker is not installed on this workstation: the image build itself and a real
  Render deployment were **not** run.
- Other browser suites (solar, scenarios, S4, demo, Vercel services) were not rerun.

## Follow-up — simpler Economics and Load Analysis, no-card hosting

User request: less text on Economics, no tables on Load Analysis (keep the
charts with short explanations), and a host that does not require a card.

### Economics (`frontend/src/EconomicsView.tsx`)

- Two selectors (**Scenario**, **Compare with**) with readable S0–S3 names.
- Six KPI tiles for the selected scenario: annual bill, first-year saving vs S0,
  investment, payback, NPV, IRR. Null metrics show their real Python status
  (missing inputs / not applicable / not reached / not defined), never zero.
- One comparison verdict line; incompatible comparisons still show Python's reasons.
- Charts: bill components (paired bars), cash flow over the analysis horizon
  (yearly bars + undiscounted running total, break-even = first year after
  which the running total stays ≥ 0), monthly bill (paired bars).
- Removed from view: 17-row ledgers, battery-boundary/production/source texts,
  monthly table, JSON details. All data remains in the API unchanged.
- Chart colours validated with the dataviz palette validator (baseline
  `#6b7fd0` / scenario `#00897a`; money in `#00897a` / out `#c8702f`): all checks pass.

### Load Analysis (`frontend/src/LoadAnalysis.tsx`)

- Kept: filters, four KPI cards, daily profile (peak marked), load-duration
  curve (average line), monthly energy bars; each with one plain-language sentence.
- Removed: every table, the coincident-vs-individual peaks section, the quality
  flag table/definitions and the AC section. A one-line data-quality summary
  (share of original floor-hours, share of filled energy) remains.
- Phones: charts scroll horizontally at a readable minimum width.

### Hosting

Vercel Hobby (no card) with the existing root `vercel.json` Services config is
now Option A in README; Docker/Render is Option B.

### Checks performed

| Check | Result |
| --- | --- |
| TypeScript + production build, Vercel build | PASS |
| `tests/economics.cjs` (full, incl. FX, plant with missing money, rounding fixture) against a QA DB with cached PVGIS (`tools.solar_live_check` reused a 2026-10-26 cache; no new provider request) | PASS |
| `tests/load-analysis.cjs` | PASS |
| `tests/vercel-services.cjs` via `tools.preview_services` with `VERCEL=1`, `CHAMCHURI_STORAGE_MODE=ephemeral` | PASS |
| Desktop 1440 px / mobile 390 px screenshots of both pages | Inspected; no overflow or console errors |

Not verified: a real Vercel deployment (needs the user's account).

## Follow-up — SolarWise name, colourful theme, light/dark mode

- **Name:** the app is now **SolarWise** ("Solar & energy economics") in the
  sidebar, browser title, footer, meta description and FastAPI title. Chamchuri 5,
  Bangkok remains visible as the data location only. Repository name unchanged.
- **Theme tokens:** `frontend/scripts/tokenize-theme.py` converted all 177
  hard-coded CSS colours into `--c-<hex>` variables with a derived dark value
  (OKLCH: light surfaces → navy-tinted dark surfaces, text → light text, accents
  keep hue and lift slightly). SVG `fill`/`stroke` attributes in charts are
  themed by attribute selectors, so chart code is unchanged. The always-dark
  sidebar and chart tooltip keep literal colours. Re-run the script after adding
  new hex colours to `styles.css`.
- **Colour layer** (end of `styles.css`): solid colours only — the logo icon and
  the "Wise" wordmark are the only gradients. Role variables (`--ink`, `--ink-2`,
  `--ink-3`, `--accent`, `--border`) give headings, body text, borders and
  buttons one clear colour each; cards have a visible solid border and a solid
  3px coloured top edge. Separate light and dark values.
- **Light/dark:** `src/Theme.tsx` toggle in the top bar; choice stored in
  `localStorage` (`solarwise-theme`); first visit follows the system setting.
  An inline script in `index.html` applies the theme before first paint.

Checks performed: TypeScript, normal and demo builds; `overview.cjs`,
`ui-review.cjs` (its removed quality-table assertion replaced by the one-line
quality summary), `economics.cjs`, `load-analysis.cjs`: PASS. Backend
`test_web`, `test_vercel`, `test_runtime`, `test_api`: PASS (18 tests).
Screenshots of Overview, Economics, Load analysis, Scenarios and Solar explorer
inspected in light and dark at 1440 px, Overview dark at 390 px; theme toggle
survives reload; no console errors or horizontal overflow.
