# Vercel Services preparation — 2026-11-18

This change prepares one Vercel project for the full API-backed React/Vite and
FastAPI application. No hosted deployment, Git push, account changes, paid
resources, external database, or real provider request was performed. Services
is currently Beta. Preparation is not a claim that durable full-app hosting is
complete: the persistence and telemetry blockers below remain.

## Configuration and public routing

The exact deployment configuration is the repository-root `vercel.json`.
Project settings: repository root (`.` / blank), Framework Preset **Services**,
Node **22.x**. Python **3.12** is pinned in `backend/.python-version`; dependencies
remain the existing pinned `backend/requirements.txt` (no new runtime package).
Remove old project-wide static-demo build/install/output overrides. The nested
`frontend/vercel.json` is the standalone precomputed demo configuration, not the
root configuration for this target.

| Service | Root | Framework / entrypoint | Build / output |
| --- | --- | --- | --- |
| `frontend` | `frontend` | `vite` | `npm ci --no-fund --no-audit`, `npm run build:vercel`, `dist` |
| `backend` | `backend` | `fastapi`, `app.main:app` | Automatic requirements install; `python tools/prepare_vercel.py` |

Ordered routes: `/api` -> backend; `/api/(.*)` -> backend; `/(.*)` -> frontend.
No destination `path`, prefix removal, root_path, CORS shim or localhost rewrite
is added. Python retains `/api/...`. Query strings, HTTP methods and bodies pass
through. API 404/405 remain API errors. The existing UI uses hash navigation, so
refresh at `/#economics` requests the frontend root.

There are **no service bindings**. React runs in browsers and fetches public
relative `/api/...`; Vite is a static build, not an SSR caller. Python has no
server-side call to the frontend. PVGIS/Frankfurter are external provider calls,
not services in this deployment. Backend documentation remains available under
the local app's existing routes, but `/docs` is not exposed through the public
backend routing; no extra public prefix is silently introduced.

## Sources, startup and writable files

`tools/prepare_vercel.py` copies only the approved workbook from `data/raw/` into
ignored `backend/source-data/` at build time. It validates workbook and S4 table
hashes against the source-controlled S4 manifest, then writes a small inventory.
The service build must retain access to the repository's `data/raw/`. Missing or
changed files fail this build step; no source is substituted. Function includes
explicitly retain `source-data/**` and `app/presets/**` (S4 JSON and CSV).
`runtime.py` chooses the packaged workbook by module-relative absolute path on
Vercel, independently of process working directory. Local source resolution is
unchanged. The workbook and presets are not frontend assets or public routes.

`.vercelignore` excludes local environments, private databases, secrets,
generated results, browser artifacts and reference images from uploads.
Backend function exclusions omit tests/tools/SQLite/secrets from its runtime
bundle. No private database is copied to the function. Original workbook/image
hashes remain unchanged.

The baseline is independently calculated once per warm instance. A guarded
lazy initialization also supports an adapter which calls ASGI without lifespan;
concurrent first requests synchronize on the initialization lock. Source hash
checks and stale-result validation remain active. On Vercel Python does not
mount or depend on the compiled frontend; local single-server delivery remains.

## Persistence audit and explicit temporary mode

All current state is local SQLite, not a remote database:

| Domain | Existing tables / state | Vercel consequence |
| --- | --- | --- |
| Scenario persistence | `scenarios`, `revisions`, `results` | Copies, revisions, calculations and reopen/delete are not shared/durable. |
| Imported production | `productions`, raw CSV, quality flags | Attached source IDs may be missing on another instance. |
| PVGIS | `solar_raw`, `solar_runs`, immutable responses/metadata | Cache/source IDs and in-flight lock are per-instance; repeated calls across instances are possible. |
| FX | `fx_snapshots`, `fx_state`, provider backoff | Snapshot/cache/backoff are per-instance; pinned IDs may be unavailable elsewhere. |
| EMS | `ems_comparisons` | Saved comparison inputs/results are not shared/durable. |
| Live Loads | Separate demo SQLite, asyncio producer/task/lock, SSE | Local-only; disabled on Vercel rather than presented as coordinated telemetry. |

`CHAMCHURI_STORAGE_MODE=ephemeral` explicitly enables temporary interactive
testing. The scratch database is `<temporary-directory>/chamchuri-energy/`
`scenarios.sqlite3` (`/tmp/...` on Vercel); local DB environment paths are not
used to imply a mount. The UI warns on every view that data can disappear or be
missing on another instance. `/api/runtime` reports this, and API responses have
`Cache-Control: no-store`, `X-Chamchuri-Storage` and `X-Chamchuri-Instance`.

Without the opt-in, scenario/solar/FX/EMS routes and mutations give a clear
503 `persistent_storage_required`; baseline Overview, Load Analysis and protected
Economics remain available. Infrastructure can initialize a scratch schema, but
no user storage operation is advertised as available. An unsupported storage
mode fails explicitly. A `DATABASE_URL` by itself is not implemented support.

This change does **not** migrate local records, add a hosted DB, or upload SQLite
to blob storage after requests. Reliable interactive operation requires an
external shared persistence adapter, covering the complete table inventory,
atomic revision/result checks, immutable production integrity, provider cache
coordination and environment isolation. Different-instance tests deliberately
prove that temporary records do not become durable. Do not deploy this as a
reliable saved-scenario service until that blocker is resolved.

Live Loads state/start/stop/events return explicit 503 `live_runtime_unsupported`
without initializing a demo database/task. The UI checks the state endpoint
before creating EventSource, displays the reason and keeps Start disabled.
SSE is not categorically unsupported by Vercel: this project's continuous
per-process producer and session ownership are the incompatibility. A shared
telemetry producer/store and reconnection policy need a separate implementation.
Normal local demo lifecycle/SSE remains available and tested.

## Environment and operational limits

- `VITE_DEMO_MODE=false`: full frontend; `build:vercel` enforces this even if an
  old project variable is `true`.
- `CHAMCHURI_STORAGE_MODE=ephemeral`: required only to enable temporary
  interactive testing; omit to keep storage-dependent operations unavailable.
- `VERCEL=1`: supplied by Vercel. Do not set in ordinary local execution.
- Leave `CHAMCHURI_WORKBOOK` unset; remove older host-specific path overrides.
  No source secret or manual workbook upload is required.
- Leave `CHAMCHURI_SCENARIO_DB`, `CHAMCHURI_DEMO_DB`, `CHAMCHURI_FRONTEND_DIST`,
  `API_PROXY_TARGET` and `BACKEND_URL` unset for Services. They are not a remote
  storage implementation or runtime binding. Optional public map tile settings
  retain their attribution requirements.
- No new API key is needed for the existing public PVGIS/FX providers. Their
  timeouts, rate limits, coverage and cache integrity rules still apply.

The backend function requests a 300-second maximum duration. This is a ceiling,
not a guaranteed job completion time. Cold initialization, PVGIS and EMS need
real platform timing/usage verification. Large JSON uploads remain subject to
Vercel's request limit; no direct-upload integration was added. Custom scenario
hourly reads require `?date=YYYY-MM-DD` on Vercel (422 `profile_date_required`
otherwise). This bounds returned hours without dropping any stored intervals;
monthly/annual summaries remain complete. Local API full-year reads remain.
The scratch filesystem is bounded and can fill; it is not a retention solution.

The app has no user authentication/tenant separation. Deployment Protection or
appropriate application authentication is needed for an intended wider audience
because the public API can edit/delete shared scenarios. Services availability,
account eligibility and usage billing cannot be guaranteed by repository code.

## Verification performed

- Existing full Python suite plus new hosting tests: **122 tests passed** in
  237.884 s. After the final date-bounded response/default-path assertions, the
  six hosting tests were rerun successfully.
- Full independent baseline reconciliation: **175,913 comparisons passed**,
  including all 48 monthly bills and physical checks. Maximum monthly monetary
  difference 5.82e-10 THB; annual 2.55e-8 THB. Protected workbook/image hashes
  still match the original audit.
- Staged workbook/S4 table: verified SHA-256; missing/corrupt source fixture
  fails; actual packaged source loads without an environment override and with
  another working directory. No private SQLite is staged.
- Backend tests cover routing ownership/no prefix stripping, real query/method
  handling, API 404/405, source-file non-exposure, ephemeral opt-in, intentional
  cross-instance loss, creation/edit/save/stale/recalculation/isolation/Economics,
  date-bounded hourly responses and no-lifespan initialization exactly once.
- Downloaded current official schema: service/function field names and duration
  checked. This was a field check, **not a complete JSON Schema validator** or a
  Vercel CLI build. Official Services/routing/entrypoint documentation inspected.
- `npm run build:vercel`: TypeScript + Vite production build passed, deliberately
  with inherited `VITE_DEMO_MODE=true` to prove the full-mode override. Ordinary
  `npm run build` also passed. Existing static-demo Vite build passed separately
  under ignored `data/processed/vercel-services-static-demo/`.
- The existing five-group `frontend/tests/demo.cjs` suite passed against that
  separate static-demo preview, including zero `/api`, write or SSE calls.
- `frontend/tests/overview.cjs`: **10 checks passed** through the local Services
  routing harness, then again against ordinary local FastAPI.
- `frontend/tests/scenarios-4a.cjs`: actual create/edit/save/recalculate/reopen
  browser flow passed through the Services harness with isolated scratch data.
- `frontend/tests/vercel-services.cjs`: full navigation, S2/date/hour, Economics,
  refresh, explicit storage banner, unavailable Live Loads/no SSE/start, same-origin
  relative API calls and no browser errors passed. Desktop 1512px/mobile 390px
  screenshots visually inspected; no horizontal page overflow.
- Existing local `frontend/tests/live-loads.cjs` passed: manual synthetic start,
  real SSE/energy updates, offline/reconnect/stop, source isolation and labelled
  failure-state fixtures. This was local synthetic telemetry, not hardware.
- `pip check` and `git diff --check` passed. No runtime dependency was added.

Browser artifacts are generated/ignored in `frontend/test-results/`, including
`vercel-services-checks.json`, `vercel-services-desktop.png` and
`vercel-services-mobile.png`. The numeric report is ignored under
`data/processed/vercel-services-reconciliation.json`.

The harness `backend/tools/preview_services.py` executes the root route table
locally with an unchanged ASGI request scope. It is **not** Vercel's router,
builder, CDN or production runtime. No hosted API, actual function bundle,
Vercel CLI build, remote cache/storage, external provider live request or hosted
limits were verified. The final platform build/logs remain a deployment check.

## Reproduction and handoff

Run setup/verification commands in README. For local Services-routing QA only:

```powershell
# Repository root; source staging and frontend build must already have passed.
New-Item -ItemType Directory -Force data/processed/vercel-services-scratch | Out-Null
$env:VERCEL = '1'
$env:CHAMCHURI_STORAGE_MODE = 'ephemeral'
$env:TMP = (Resolve-Path data/processed/vercel-services-scratch).Path
.\.venv\Scripts\python.exe -m uvicorn tools.preview_services:application --app-dir backend --host 127.0.0.1 --port 8019
```

Use a second terminal for browser checks:

```powershell
Set-Location frontend
$env:OVERVIEW_URL = 'http://127.0.0.1:8019'
node tests/overview.cjs
node tests/scenarios-4a.cjs
node tests/vercel-services.cjs
```

Stop the QA terminal afterwards; its environment overrides are process-local.
For normal local use, open a fresh terminal and run `run.ps1`. Do not reuse
`VERCEL=1` locally. QA never points at the user's ordinary SQLite database.

Files: root config/ignore, backend Python pin/build staging/runtime capabilities,
API integration/date response guard, frontend forced full build/storage notice/
Live Loads error handling, focused backend/browser tests and this documentation.
No energy or finance engine, original source or database schema was changed.

Before deployment confirm service names **frontend/backend**, public **/api and
/api/** to backend with **all remaining paths** to frontend, and **no bindings**.
Next required implementation: choose and implement external shared persistence,
then verify a real preview deployment and saved-data continuity across instances.

Official references checked 2026-11-18:

- [Services and project settings](https://vercel.com/docs/services)
- [Service configuration](https://vercel.com/docs/services/config-reference)
- [Ordered routing and original request paths](https://vercel.com/docs/services/routing)
- [FastAPI entrypoints, lifecycle and function deployment](https://vercel.com/docs/frameworks/backend/fastapi)
- [Python dependencies and file bundling](https://vercel.com/docs/functions/runtimes/python)
- [Function limits](https://vercel.com/docs/functions/limitations)
- [SQLite persistence limitations](https://vercel.com/kb/guide/is-sqlite-supported-in-vercel)
