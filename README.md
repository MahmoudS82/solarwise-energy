# Chamchuri Energy — baseline, PV scenarios and economics

Milestones 2–3 provide the protected workbook baseline, read-only Overview and independently reproduced S0–S3 calculations. Milestone 4 adds persistent custom scenarios and ground PV. Milestone 5 adds PVGIS and Solar Explorer; milestone 6 adds Economics and shared FX display. Milestone 7 sequentially adds Load Analysis and fair battery EMS replay. Milestone 8A adds isolated, explicitly synthetic Live Loads. Its use and hardware follow-up are now deferred; the former Settings & Data page has been removed at user request. Custom scenarios now support deletion and explicit panel/capacity sizing. Original sources, scenario results, PVGIS/FX records and protected outputs are retained. No flexible-load shifting, ML or physical device commands are implemented.

On 2026-10-26 the user confirmed that alternative tools are permitted and authorized Python/FastAPI and React/TypeScript. This is **user-confirmed authorization**, not a finding verified from the assignment screenshot.

## Setup (Windows PowerShell)

Requires Python 3.12 or later and Node.js 22 (verified: 22.18.0). From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Set-Location frontend
npm.cmd ci --no-fund --no-audit
Set-Location ..
```

No activation, secrets or Excel installation is required. Python dependencies are pinned in `backend/requirements.txt`: openpyxl/NumPy for calculations, FastAPI/Uvicorn for local HTTP, Pydantic 2 for validation, httpx for PVGIS and API tests. No new Python dependency was needed for milestone 5. Frontend versions are pinned with `frontend/package-lock.json`; Leaflet 1.9.4 and its types provide the map. Existing development tools were updated to Vite 6.4.5 and Playwright 1.55.1 to resolve the concrete npm advisories encountered during installation (no browser download). Vite serves/builds React/TypeScript and proxies requests to Python; there is no separate Node calculation backend.

## Vercel Services — full interactive frontend + FastAPI

The repository-root [`vercel.json`](vercel.json) now targets **the complete
API-backed application**, independently of the older static demo below. Use
the repository root (leave Vercel Root Directory empty / `.`), set the project
Framework Preset to **Services**, and use Node.js **22.x**. Services is currently
Beta. Do not select `frontend` as the project root for this deployment.

The `frontend` service builds Vite with `npm run build:vercel`, which forces
`VITE_DEMO_MODE=false` even if an old demo override exists. The `backend` service
uses Python **3.12**, `backend/requirements.txt`, and **`app.main:app`** relative
to its `backend` root. Vercel installs those existing pinned requirements; no
Uvicorn start command, Docker runtime or second Node backend is needed.

Ordered top-level rewrites route `/api` and `/api/*` to backend, preserving the
original path, method, query string and body. All remaining paths go to frontend;
the UI uses `/#overview`, `/#scenarios`, etc. API errors do not fall back to HTML.
All browser API requests use relative `/api/...` URLs. There are **no runtime
service bindings**: the frontend is static browser code, and Python does not
call it. PVGIS/Frankfurter remain external provider HTTP calls from Python.

**Durable interactive hosting is still blocked by storage.** Existing SQLite
cannot provide shared durable scenario/results/production/PVGIS/FX/EMS storage
on Vercel Functions. This change does not migrate any database or implement an
external database adapter. Merely supplying `DATABASE_URL` does not enable one.

| Environment | Vercel Services value / action |
| --- | --- |
| `VITE_DEMO_MODE` | `false` (also enforced by `build:vercel`) |
| `CHAMCHURI_STORAGE_MODE` | Set `ephemeral` **only for temporary interactive testing**, acknowledging data loss and per-instance isolation. Omit to block storage-dependent features explicitly. |
| `VERCEL` | Injected by Vercel as `1`; do not set it for ordinary local use. |
| `CHAMCHURI_WORKBOOK` | Leave unset. Backend defaults to its staged, hashed workbook. Remove any old Render/local path override. |
| `CHAMCHURI_SCENARIO_DB`, `CHAMCHURI_DEMO_DB` | Leave unset on Vercel. These local paths cannot create durable storage; hosted scratch SQLite always uses the runtime temporary directory. |
| `API_PROXY_TARGET`, `BACKEND_URL` | Not required. No production localhost proxy or browser service binding. |
| `CHAMCHURI_FRONTEND_DIST` | Not required. The backend does not serve frontend files on Vercel. |

Without the storage opt-in, baseline Overview/Load Analysis/protected Economics
remain available; scenario/solar/EMS/FX routes return an explicit 503. With
`ephemeral`, editing/importing/calculating/saving works **only on the current
warm instance**. Another request can reach a different instance with no such
record; restarts/redeploys can erase everything. A visible warning is always
shown. This is not a substitute for the required external persistence layer.
Use separate external databases per deployment environment when that adapter
is added; never upload a private SQLite database or credentials to GitHub.

Build and verify from PowerShell at the repository root:

```powershell
.\.venv\Scripts\python.exe backend/tools/prepare_vercel.py
Set-Location frontend
npm.cmd ci --no-fund --no-audit
npm.cmd run build:vercel
Set-Location ../backend
..\.venv\Scripts\python.exe -m unittest discover -s tests
..\.venv\Scripts\python.exe -m app.reconcile --output ../data/processed/reconciliation.json
Set-Location ..
```

The backend build command stages the original workbook in ignored
`backend/source-data/`, verifies its original SHA-256 and S4 table hash, and
includes those files plus `app/presets/` in the function. The source files are
never modified or served publicly. Keep `data/raw/` and `backend/app/presets/`
in the checkout; keep outside-root source access available to service builds.
`.vercelignore` excludes private databases, secrets, local environments and QA
artifacts. Never publish the whole backend directory as static files.

In Vercel: import the GitHub repository as one project, choose **Services**,
repository root, Node 22, and set the variables above for Preview/Production.
Remove previous project-wide demo Build/Install/Output overrides; service-specific
commands are in the root config. The existing `frontend/vercel.json` belongs to
the standalone static demo and is not the project configuration for Services.
Confirm both services are recognized in the build logs. Do not deploy a full
interactive site as if durable saves were ready: choose external persistence
first, or knowingly limit the deployment to temporary testing.

Live Loads producer/start/stop/SSE return a clear **503** on Vercel; no local
background task or pretend telemetry fallback is created. Local Live Loads is
unchanged. A future shared telemetry service/producer needs separate work.
Custom hourly API reads require `?date=YYYY-MM-DD` on Vercel; stored full-year
results and monthly/annual summaries remain intact. Very large uploads still
need an external-upload/chunking design; function request/time/storage limits
apply. Protect public access: the app still has no user authentication.

See [Vercel Services preparation and verification](docs/vercel-services-results.md)
for blockers, exact routing checks and the distinction between local QA and a
real Vercel deployment. Nothing has been pushed or deployed automatically.

## Vercel Hobby — read-only precomputed demo (separate deployment)

The shareable demo includes **Overview** and **Economics** with precomputed
2019 S0–S3 results, scenario/date/hour selection and financial comparison guards.
It is explicitly labelled **Demo — precomputed results**. It uses **THB only**;
there is no live or historical FX conversion. Editing, saving, recalculation,
PVGIS/location queries, Load Analysis, EMS replay and Live Loads remain in the
local API-backed application. No backend, database or credentials are deployed.

### Export and preview

After the Python/frontend Setup above, from the repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.export_demo
Set-Location ../frontend
npm.cmd ci --no-fund --no-audit
npm.cmd run build:demo
$env:VITE_DEMO_MODE = 'true'
npm.cmd run preview
```

Open **http://127.0.0.1:4173/**. No running Python service is needed by the demo.
The exporter independently calculates and reconciles S0–S3 before writing
`frontend/demo-data/demo/`. Commit that directory, including its manifest and
all referenced JSON files, with the code. **Do not ignore these approved JSON
files.** Vercel builds them from Git; it does not regenerate them or read XLSX/
SQLite. Regenerate and review the JSON locally before publishing changed results.
`--exported-at 2026-11-09T12:00:00+00:00` optionally fixes metadata for byte-for-byte
reproduction; otherwise the exporter records the actual UTC export time.

Monthly chunks contain authoritative hourly values/flags and per-day totals.
Opening Overview loads only the chosen scenario/month; Economics loads the
chosen annual records and Python-precomputed pairwise comparisons. React does
lookups/formatting, not energy, billing or finance calculations. The build checks
every export hash and publishes **only** the manifest's JSON allowlist. Browser
hash checks reject mixed/corrupt export data; missing files show errors/retry.
The original workbook, raw uploads, private notes and SQLite files are absent
from the build output. Source assumptions, units and quality flags remain public
with the approved derived results. No production FX snapshot is exported.

### S4 publication selection

The current release exports S0–S3 only: the ordinary local scenario database
contains no saved/calculated S4 copies. The demo explicitly reports S4 as not
included. Required physical prerequisites are a saved S4, explicit source
direction/AC/clipping/loss applicability, attached production, inverter capacity,
land/layout and the appropriate meter export limit. The original plant table
verification remains unresolved as documented below. No QA example is promoted
to a public scenario automatically.

After configuring/calculating S4 in the local app, inspect the saved list:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/scenarios | Format-Table id,name,revision,stale
```

Then, from `backend/`, explicitly select only copies approved for publication:

```powershell
..\.venv\Scripts\python.exe -m app.export_demo --database ../data/local/scenarios.sqlite3 --s4 custom-REPLACE_WITH_APPROVED_ID
```

Repeat `--s4 custom-OTHER_APPROVED_ID` in that command to include both connection
modes. Each must have a current, source-matching, successful full-year result;
stale/incomplete copies fail export. They publish as **S4-behind** and
**S4-separate**, with separate mode labels, revision/snapshot identities and
meter accounting. The database is opened read-only; no calculations or revisions
are written by the exporter. Private names/evidence notes/raw uploads are not
exported. Missing money alone does not prevent a valid physical result from
being exported: affected revenue, bill, cash-flow and financial metrics stay null.
Input plant production is shown separately from exports after limits.

### Exact Vercel settings and GitHub import

Official documentation checked 2026-11-09:
[Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite),
[build settings](https://vercel.com/docs/builds/configure-a-build),
[Hobby plan](https://vercel.com/docs/plans/hobby). Hobby is for personal,
non-commercial use; this static academic demo does not require paid compute.
Provider account eligibility and actual hosted operation have not been tested.

1. Commit/push the code, lockfile and **approved `frontend/demo-data/`** to your
   personal GitHub repository. Keep `.env`, `data/local/`, dependencies and build
   output ignored. Existing original sources can stay in the private repository;
   they are not part of the published frontend.
2. In Vercel choose **Add New → Project → Import Git Repository**, connect
   GitHub and select the repository. Select your personal Hobby account.
3. Set the following. The checked-in **frontend/vercel.json** already supplies
   the build/install/output settings:

| Setting | Value |
| --- | --- |
| Root Directory | `frontend` |
| Framework Preset | `Vite` |
| Node.js Version | `22.x` (also pinned in package engines) |
| Install Command | `npm ci --no-fund --no-audit` |
| Build Command | `npm run build:demo` |
| Output Directory | `dist` |
| Environment variable | `VITE_DEMO_MODE=true` for Production and Preview |
| Include files outside Root Directory | Off; all build inputs are inside frontend |
| Backend/API URL, secrets, database | None |

4. Deploy, open the resulting **Production** URL, and test Overview/Economics
   before sharing. If Vercel protection requires login, review your project's
   Deployment Protection settings for the intended audience.

Navigation uses **hash routes** (`/#overview`, `/#economics`), so no SPA rewrite
is required. Do not add `/api` proxies or catch-all rewrites to the Vercel demo.
Only `dist` is published; no Python functions, Docker service or SQLite are
involved. Preparation/tests do not create a Vercel project or publish externally.

### Return to local editing

Stop preview, clear a shell-level demo override if set, and rebuild normally:

```powershell
Remove-Item Env:VITE_DEMO_MODE -ErrorAction SilentlyContinue
Set-Location ..
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1
```

The normal default is API-backed. `run.ps1` rebuilds that mode and starts Python;
do not use `-SkipBuild` to switch from an existing demo bundle. Local SQLite,
PVGIS/FX and editing flows remain unchanged. Full details, commands and observed
verification: [Vercel demo preparation](docs/vercel-demo-results.md).

## Run everything from one server (local editing)

After Setup, from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1
```

This builds React and starts Python on **http://127.0.0.1:8000/**. UI, API and
API documentation use one origin; Node is needed only to build, not to run the
finished application. Stop with Ctrl+C. Reuse an existing build with
`-SkipBuild`, or choose another free port with `-Port 8010`. An already running
server on the selected port must be stopped first. The execution-policy flag
applies only to this process; it does not change machine policy.

Equivalent manual commands (PowerShell, repository root):

```powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

FastAPI serves only the built index and `/assets/`, never the repository,
workbook, databases or `.env`. Navigation uses `/#overview`, `/#solar`, etc.;
unknown API/assets stay 404, not HTML fallback. An unbuilt index returns an
explicit `frontend_not_built` 503 while API-only development still works.
Build **before** starting Python, or restart it after the first build.
Optional `CHAMCHURI_FRONTEND_DIST` changes the build directory; backend
configuration must be exported into the process, not merely written in `.env`.

For a temporary share without an account/card, install cloudflared once:

```powershell
winget install --id Cloudflare.cloudflared --exact
```

While the single server is running, in another terminal:

```powershell
cloudflared tunnel --url http://127.0.0.1:8000
```

If the executable is not on PATH, the verified installation on this workstation
can be invoked with:

```powershell
& "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://127.0.0.1:8000
```

Share the printed HTTPS URL. The computer, internet connection and both
processes must remain running; stopping the tunnel invalidates its URL.
[Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
are temporary development previews, not permanent hosting, and do not support
SSE (Live Loads streaming). The tunnel itself was not started as part of the
single-server verification. The app has no authentication: recipients can edit
and delete shared custom scenarios. Share with trusted recipients only.

### Portable Docker deployment

The root `Dockerfile` builds React with Node 22, then runs only Python 3.12 as
a non-root user. No separate frontend service, API proxy or CORS setup is needed.
For a Docker-capable host, point its build at the root Dockerfile. It must allow
outbound HTTPS for PVGIS/FX. The default port is 8000; a host-provided `PORT`
is honored. Health path: `/api/health`. Run **one** process/replica; local SQLite
and the demo lifecycle are not designed for independent replicas.

With Docker installed, from the root:

```powershell
docker build -t chamchuri-energy .
docker volume create chamchuri-data
docker run --rm --name chamchuri-energy -p 127.0.0.1:8000:8000 --mount source=chamchuri-data,target=/app/data/local chamchuri-energy
```

The named volume starts empty; it does not automatically copy local saved
scenarios or caches. Reuse the same volume to preserve new scenarios, PVGIS/FX
sources, EMS archives and the separate demo DB across container replacement.
A newly created volume is initialized from the image's writable local directory.
On a hosted service, configure an equivalent durable volume at `/app/data/local`.
Without persistent storage, SQLite changes are lost when the instance is replaced.
Do not commit existing databases or secrets to GitHub or the image. The workbook
is included as an unchanged input; it is not publicly served.

This packaging does not bypass a hosting provider's card requirement or guarantee
free permanent hosting. Docker build/runtime commands are provided for hosts
with Docker; see [deployment verification](docs/single-server-deployment.md) for
what was actually tested on this workstation.

## Development with frontend hot reload

In PowerShell terminal 1, from the repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In PowerShell terminal 2, from the repository root:

```powershell
Set-Location frontend
npm.cmd run dev
```

Open **http://127.0.0.1:5173/**. Backend health is
**http://127.0.0.1:8000/api/health** and API documentation is
**http://127.0.0.1:8000/docs**. Stop each terminal with Ctrl+C.
First startup calculates the immutable baseline once in memory. Restart the
backend to reload a changed source; requests reject changed/missing source
files with a visible stale/unavailable state rather than reusing hidden stale
calculations. The built-in Overview is read-only; custom-scenario routes persist
inputs, imported production and calculated results in local SQLite.

Optional configuration is documented in `.env.example`. Defaults work without
an `.env` file. To change the workbook use a process environment variable before
starting Python (relative paths resolve from the repository root):

```powershell
$env:CHAMCHURI_WORKBOOK = 'data/raw/Chamchuri5_Solar_Strategy_v5_final.xlsx'
```

To change Vite's Python proxy, copy `.env.example` to `.env` at the repository
root, edit `API_PROXY_TARGET`, and restart Vite. Python does not automatically
load `.env`; it reads the process environment. No CORS wildcard is needed with
the local same-origin proxy. There are no external API credentials yet.

`GET /api/overview?scenario=S2&date=2019-04-29` returns selected-day hourly
averages, original floor flags, separate rooftop identities, read-only scenario
assumptions/hash, daily energy, the **full selected month** bill and **full 2019**
economics. A single day does not create a daily demand-charge bill. Inputs are
limited to S0–S3 and ISO date; outside-period dates return 404, invalid/unsupported
options 422, unavailable/changed source 503. This endpoint never enables plant
or device commands. Custom simulations use the isolated routes below.
All authoritative energy/financial calculations remain in Python.

UI/reliability review (2026-10-27): the requested Overview source/quality detail
panel and verbose FX rate/date/raw-provenance blocks are removed. Currency
selection and concise loading/stale/failure states remain; source flags and FX
provenance stay in Python/API/storage, with quality inspection in Load Analysis.
Concurrent result deletion/edit and source changes during custom calculation now
have explicit guards. See [review-2026-10-27.md](docs/review-2026-10-27.md).

Focused reproduction from the repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_scenario_management.py -v
Set-Location ../frontend
npm.cmd run build
$env:OVERVIEW_URL = 'http://127.0.0.1:5173'
node tests/ui-review.cjs
node tests/overview.cjs
node tests/economics.cjs
```

The browser commands require the running servers above and installed Chrome;
use port 4173 for production preview. Restart an already-running backend to load
the Python fixes, then refresh the frontend. No dependency/configuration change.

## S4 — Ground PV preset, 550 kWp

S4 is a source-controlled template in **Scenarios & EMS**, not a fifth protected
workbook scenario. No upload, network call, database seed or migration is needed
to discover it on a clean installation. New copies use the existing custom
revision, simulation and Economics flows. Protected S0–S3 are unchanged.

**Source limitation:** the requested `PV power PLANT [KWh]` attachment/original
spreadsheet is not present in this checkout or request. The bundled 24×12 plant
kWh table is explicitly reconstructed from the workbook's old-system
`PV_From_SheetFinal!B17:M40` under the requested reuse assumption. This exactly
reproduces the user-supplied **767,489.25 kWh** annual target. Monthly totals are
verified against those underlying workbook values, not independently against
the missing plant screenshot. No unseen cells or image finance were transcribed.

After starting the application above:

1. Open **Scenarios & EMS** (`/#scenarios`). Set **Scenario template** to
   **S4 · Ground PV — 550 kWp**, choose **Copy baseline** S0/S1/S2/S3 and a new
   name, then **Create custom scenario**. Its rooftop/battery settings come from
   that parent. Custom copies use the existing corrected economics default;
   the selected parent is not silently added to protected Overview calculations.
2. In the ground controls, choose **Connection mode**. Enter inverter capacity,
   independent land/layout dimensions and the applicable export cap (shared
   building cap for behind-meter, separate plant cap for separate-meter).
3. The original azimuth convention is ambiguous. Enter a source direction you
   explicitly confirm or assume in **Plant orientation (degrees clockwise from
   north)**; south is 180 in this application's convention. No direction is
   preselected. Coordinates, 15° tilt and 1,000 × 550 Wp are already recorded.
4. In **Ground production source**, inspect the reconstruction notice and
   monthly input totals. Select **Preset production AC/clipping basis** and tick
   **Confirm S4 production applicability** only if you explicitly accept the
   entered direction, loss inclusion and clipping basis as verified evidence
   or a labelled simulation assumption. Click **Attach bundled S4 production**.
   This creates an immutable 8,760-hour source without a CSV upload. For already
   clipped output, the entered inverter must be the source's reference rating.
   Do not guess it when evidence/assumption is unavailable; leave the copy
   incomplete. Source-reported 14% losses are never applied a second time.
5. Supply sale price, sales tax fraction, capex, O&M, land lease and connection
   costs where known, with their status/evidence. Blank remains missing. Physical
   simulation can run without money inputs after its physical/source prerequisites
   are supplied; affected bills/revenue/NPV/IRR/payback remain unavailable.
6. **Save revision → Recalculate saved scenario**. Inspect the saved results and
   select the custom copy in **Economics**. The financial reference stays the
   engine's labelled S0 reference; choosing an operating comparison baseline
   does not redefine stored lifecycle metrics.
7. Create a second S4 copy with the same parent/design and the other connection
   mode to retain both results separately. Changing one copy does not edit another.

Unknowns are deliberately not defaulted: orientation, AC/clipping applicability,
inverter, land/layout, meter caps, sale terms, costs and connection eligibility.
The image's 2,367,628 THB is not used. Source-bound design edits make calculations
stale or require matching production; the absolute 550 kWp table cannot be
silently resized. The original plant table is still needed for cellwise verification.

Implementation and reconciliation details: [S4 preset](docs/s4-ground-preset.md).
Focused tests, from the repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_presets.py -v
Set-Location ../frontend
npm.cmd run build
$env:OVERVIEW_URL = 'http://127.0.0.1:8000'
node tests/s4-preset.cjs
```

The browser script requires the running single server and installed Chrome. It
creates explicitly named QA copies with hypothetical completed physical inputs;
use a separate `CHAMCHURI_SCENARIO_DB` for browser testing.

## Live Loads — synthetic demo only (milestone 8A)

Current direction: Live Loads use and hardware integration are deferred. The
existing demo remains available, stopped unless explicitly started, and is not
required for any analysis page. Continue in the scenario and analysis views.

Use the same servers above; open **http://127.0.0.1:5173/#live**. Click
**Start demo** deliberately, inspect streamed aggregate power/session coverage,
then **Stop demo**. These buttons control a local synthetic producer, never a
relay. It repeats 100/200/300/200 W at nominal one-second cadence; V/I/PF/counter
and individual load measurements are not supplied. Values are not building
measurements, modeled PV, forecasts or hardware telemetry. Navigating/reloading
does not start it; it keeps running until explicit stop or backend shutdown.
Restarting the backend retains readings/energy but **does not resume** generation.

Default demo storage is **data/local/demo-telemetry.sqlite3**, isolated from
scenarios/PVGIS/FX and all historical calculations. Optional process environment,
before the backend run command (relative to repository root):

```powershell
$env:CHAMCHURI_DEMO_DB = 'data/local/demo-telemetry.sqlite3'
```

Run the documented single Uvicorn process; do not add `--workers`. No new
dependencies or migration of saved scenarios/sources is needed. The SSE route
uses the existing same-origin Vite HTTP proxy; no external service or key.

API routes are `GET /api/live/demo/state`, `GET /api/live/demo/events` (SSE),
and `POST /api/live/demo/start` / `POST /api/live/demo/stop`. Python's validated
`DemoStore.receive` is the adapter boundary; no ESP32/hardware ingestion or
switching endpoint is exposed. Server receipt time is authoritative. Integration
uses trapezoids between consecutive valid instantaneous samples ≤5 s apart;
gaps are excluded, never filled. Energy is labelled **covered session energy**,
with coverage and gaps; no unobserved leading/trailing energy is assumed.
Stale >5 s, disconnected >15 s or stopped means current power unavailable,
not zero. The chart preserves gaps and last-known readings retain timestamps.

Retention: at most 3,600 raw packets, 24 hours of packet age and 32 count-bounded
session summaries; chart shows at most 120 points from the latest session.
Summaries retain accumulated coverage after packet pruning. Old sessions are
not a permanent archive. Pruning occurs on reads/writes/startup. Contract,
measurement semantics and required hardware decisions for 8B:
[live-device-contract.md](docs/live-device-contract.md).

Focused checks from the repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_live.py -v
Set-Location ../frontend
npm.cmd run build
$env:OVERVIEW_URL = 'http://127.0.0.1:5173'
node tests/live-loads.cjs
```

Browser checks need the running servers and installed Chrome. Their requests
start/stop an explicitly synthetic source; stale/missing/relay/error fixtures
are labelled test fixtures. Generated artifacts are ignored in `test-results/`.
Use port 4173 instead when testing `npm.cmd run preview`. Full Python/regression
commands remain below. Recorded results: [milestone-8a-results.md](docs/milestone-8a-results.md).

## Delete custom scenarios and size PV

Open **http://127.0.0.1:5173/#scenarios** using the same servers. Settings & Data
has been removed, including its navigation, implementation and `/api/settings`.
Its historical milestone report is marked withdrawn.

Select a custom scenario and choose **Delete custom scenario**. The confirmation
names the saved scenario/revision and explains that all its revisions/results
and unsaved draft are removed. **Cancel deletion** changes nothing. Protected
S0–S3 cannot be deleted. Shared production/PVGIS/FX records and independent EMS
comparison archives are kept; an archive whose source was deleted is historical.
The API is `DELETE /api/scenarios/{id}` with JSON `expected_revision`; stale
revision is 409, protected is 403, missing is 404. This feature does not delete
any saved scenario automatically during installation/startup.

In **Rooftop production & PV sizing**, choose a sizing mode separately per asset:

- **Installed capacity (kWp)** for a capacity estimate without inventing a count.
- **Panel count × panel rating (Wp)** for an explicit module design. Python
  derives and saves kWp; e.g. 130 × 550 Wp = 71.5 kWp. Existing rooftop count/
  rating remain unknown until entered. This does not claim surveyed roof fit.
- Added rooftop only: **Area-based formula**, retaining saved roof/module inputs
  and the workbook rounding rule. This does not restore overwritten custom
  inputs to protected defaults.

For added panel mode, surface area must fit the explicit usable roof budget.
The protected default remains 135 panels/74.25 kWp despite its documented
351-versus-350 m² rounding limitation. New explicit panel designs never silently
round counts down; reduce the count or explicitly change a justified budget.
Roof/land area constraints remain independent.

**Ground PV sizing mode** can derive kWp from its panel count and per-panel kW
(0.55 kW = 550 Wp). Direct ground capacity still needs a matching count/rating
for land layout. Inverter AC capacity/export limits are separate controls.
Changing size leaves explicit plant costs/sale terms unchanged; review them.

These controls size a simulation; they do not set constant panel output or issue
hardware commands. Production still follows source hourly profiles and limits.
Save a revision, then recalculate. Attached PVGIS must match a changed design;
fetch/attach matching production instead of silently rescaling an old source.
No dependency or database migration is needed; existing saved inputs are retained.

Focused verification from the repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_scenario_management.py -v
Set-Location ../frontend
npm.cmd run build
$env:OVERVIEW_URL = 'http://127.0.0.1:5173'
node tests/scenario-management.cjs
```

Browser checks use newly created QA scenarios and delete only those fixtures.
Use port 4173 for production preview. Recorded behavior/tests/limitations are in
[scenario-management-results.md](docs/scenario-management-results.md).

## Load Analysis (milestone 7A)

Open **http://127.0.0.1:5173/#load** with the same local servers. Select inclusive
dates, floors and profile day. Energy/mean/peak/time/load factor, monthly energy
and duration-curve energy are calculated in Python. Whole-building coincident
peak and the sum of independent floor peaks are deliberately separate. Original
floor flags, selected floor-hour counts and filled energy remain visible.

AC is available only from `Monthly_AC_Summary!B5:C16` (whole-building complete
months) and `AC_By_Floor!B4:B10` (full-year floors). No hourly/partial-period AC
profile is inferred. Outside-source/invalid filters and unavailable AC are explicit.
Backend route: `GET /api/load-analysis?start=2019-02-10&end=2019-02-12&floors=1,3&day=2019-02-11`.

From `backend/`: `..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_load_analysis.py`.
With local preview running, from `frontend/`: `node tests/load-analysis.cjs`.
The sequential 7A gate is recorded in `docs/milestone-7-results.md`.

## Battery EMS comparison (milestone 7B)

Open **http://127.0.0.1:5173/#ems** using the same local backend/frontend setup.
No new dependency or provider request is needed. This view runs and saves two
**in-sample retrospective rule replays**, independent of hardware controls.

1. In Scenarios & EMS, create/save a corrected custom source with the desired
   enabled equipment, PV source, meter topology/caps, tariff and finance. Native
   scenario calculation is optional: EMS freezes the saved inputs and calculates
   its own results. Legacy/protected modes require an explicit corrected copy;
   no source is silently changed. A ground plant must have complete design/source
   inputs before it can participate.
2. In Battery EMS, choose that source. Review **Common initial battery energy**:
   the visible suggestion comes from its saved off-peak charge target, not future
   demand. Both controls must start with this exact value and end at it (1e-6 kWh).
3. Before = saved simple TOU threshold/charging rules. After = explicit **On-peak
   import target**, with either off-peak target-SOC charging or PV-surplus-only.
   The 500-kW preset is an illustrative user-editable control input, not a fitted
   or approved optimum. Grid charging cannot exceed the saved shared permission.
   In grid mode the off-peak branch charges only toward that SOC target; outside
   it, surplus PV may charge up to capacity. PV-only permits no grid charging.
4. Click **Run & save comparison**. Inputs and full annual result identities are
   persisted separately from the source scenario. No independent initial-SOC
   solve, forced final top-up or terminal credit is added. Failed terminal
   conditions are flagged with fair savings unavailable; diagnostic bills remain.
5. Inspect monthly billing peaks/charges, annual costs, grid imports, AC charging/
   discharging, losses and both AC/cell-side throughput. Choose a day for before/
   after import and boundary-SOC profiles. Exceedances refer to the on-peak target;
   the grid still serves that load. Power/energy limitation counts may overlap.
6. Reopen saved comparisons after restart/reload. Draft edits do not rewrite a
   result. Source revision/engine/source changes mark older comparisons historical;
   use **Reopen current source inputs** before running a new comparison.

All load/PV availability, capacities/enabled assets, connection/export limits,
tariff and financial assumptions are identical between each pair. The shared FX
selector formats both result columns from original THB without rerunning control.
Separate-meter plant exports/revenue remain unchanged; shared-meter accounting
continues through the existing metered engine. Missing money stays unavailable.

Do not expect every target to save money. In the documented S2-equipment example
with a 200-kWh common start/end, the 500-kW rule reduced exceedance hours but
**increased** the annual bill by 11,483.17 THB. A 10,000-kW target increased it by
72,024.28 THB; negative savings remain visible. The TOU replay's common start can
differ from the protected workbook minimum start, so its bill is not relabelled
as the protected S2 result. Full assumptions and observed values are in
[milestone-7-results.md](docs/milestone-7-results.md).

Read-only inspection and explicit simulation routes:

| Route | Purpose |
| --- | --- |
| `GET /api/ems/options` | Custom source identities and saved comparison index |
| `GET /api/ems/source/{id}` | Saved revision, equipment bounds and visible initial-energy suggestion |
| `POST /api/ems` | Run both rules with `{name, scenario_id, expected_revision, settings}` and save immutable comparison |
| `GET /api/ems/{id}?day=2019-02-11` | Reopen archive and inspect a day; full annual hashes remain unchanged |

Example `settings` (all settings explicit; corrected custom source required):

```json
{
  "initial_energy_kwh": 200,
  "terminal_condition": "return_to_common_initial",
  "peak_target_kw": 500,
  "charge_rule": "offpeak_grid_then_surplus",
  "grid_charge_target_soc": 1,
  "parameter_basis": "in_sample_retrospective"
}
```

From `backend/`, run the focused tests or full suite:

```powershell
..\.venv\Scripts\python.exe -m unittest discover -s tests -p test_ems.py
..\.venv\Scripts\python.exe -m unittest discover -s tests
..\.venv\Scripts\python.exe -m app.reconcile --output ../data/processed/reconciliation.json
```

With the backend running, from `frontend/` build and start preview:

```powershell
npm.cmd run build
npm.cmd run preview
```

In another terminal from `frontend/`:

```powershell
$env:OVERVIEW_URL = 'http://127.0.0.1:4173'
node tests/load-analysis.cjs
node tests/ems.cjs
```

Use a QA database as described below: the EMS browser test creates named test
scenarios/comparisons. Browser binaries are not downloaded; installed Chrome is
used. Regression commands for Overview/scenarios/Solar/Economics remain below.
Archive storage is in `ems_comparisons` in `CHAMCHURI_SCENARIO_DB`; back up the
whole database with the backend stopped. No source scenario/result is replaced.

## Economics and shared currency display

Open **http://127.0.0.1:5173/#economics** after starting the same backend and
frontend commands above. No new dependency installation or API key is needed.
Use **Comparison baseline** and **Selected scenario** for S0–S3 or saved customs.
Customs need current calculated results; stale/uncalculated selections link back
to Scenarios & EMS. The page shows revision/snapshot, full year, source status,
economics mode and battery initial/final boundary.

Building energy/demand/service/Ft/VAT charges, total export credit, attributed
plant sales, independent separate-meter revenue and operating costs are separate.
Behind-meter plant revenue is already in building credit and never subtracted
again. Combined energy expenditure includes plant costs; total operating
expenditure additionally includes incremental rooftop/battery O&M. Capex is a
separate investment. Missing money remains unavailable. View monthly ledgers,
cash-flow chart/table, NPV/IRR/payback with their explicit statuses.

The selected baseline changes the **annual operating comparison**, not saved
lifecycle metrics. Every card labels its native S0 finance reference. Different
modes, battery boundary/net energy changes, tariffs, source periods, finance or
native reference bills block a fair savings claim; individual results stay
inspectable. A protected S0/S2 comparison therefore flags the retained unmatched
battery energy. For a fair corrected comparison, create and calculate custom
S0/S2 copies in the same corrected mode.

The shared top **Display currency** selector applies to result amounts and
chart axes across Economics, Overview and scenario summaries. Inputs and raw
provenance remain explicitly THB. Display starts in THB and survives navigation
within the session; reload returns to THB. EGP/USD selection needs Python HTTPS
access to **`api.frankfurter.dev`** on a cache miss. The provider decision and
official coverage/usage references are in the
[methodology](docs/calculation-methodology.md#fx-provider-and-provenance).

One immutable FX snapshot is pinned across displayed comparisons and currency
switches. The compact header keeps the selector, refresh/loading and concise
stale/failure notices. The requested provider/rate/date paragraphs and raw FX
provenance disclosure have been removed from the UI. Full provider/base/rates/
date/retrieval/identity remain in the backend snapshot/API and documentation.
**Refresh rates** respects the persistent 24-hour successful-cache policy;
it does not force repeated provider requests. Failure uses cached data marked
stale; without a usable snapshot values stay THB with an explanation. Failed
requests back off at least 20 minutes and respect longer valid Retry-After.

Rates are daily blended estimates; underlying provider observation dates can
differ. Date-only provider precision is retained rather than inventing an
intraday update time. This is current-rate display, **not** historical accounting,
a future FX forecast or a transaction quote. The formatter scales original THB
and rounds final values to two decimals; rounded rows can differ from the rounded
total by a cent. It never changes tariffs, energy, IRR, payback or saved inputs/
results. No end-user export feature is introduced.

Read-only routes:

| Route | Purpose |
| --- | --- |
| `GET /api/economics/options` | Protected/custom identities and stale flags |
| `GET /api/economics?scenario=S1&baseline=S0` | Canonical THB ledgers/finance, metadata and compatibility |
| `GET /api/fx/display?currency=EGP` | Project display factor and persistent snapshot/status |
| `GET /api/fx/display?currency=USD&snapshot_id=fx-...` | Reuse the exact comparison snapshot |

### Optional real FX check and browser reproduction

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m tools.fx_live_check
```

On a cache miss this makes a **real** provider request. It defaults to the isolated
`data/local/solar-live-qa.sqlite3` database, prints the actual status/provenance,
and saves `data/processed/fx-live-check.json`. Later runs can reuse the cache;
they must not be described as a new network request. Python fixtures are
explicitly synthetic and never selectable as an application fallback.

For the Economics browser suite, populate the same QA database with both optional
real checks, then start Python from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m tools.solar_live_check
..\.venv\Scripts\python.exe -m tools.fx_live_check
$env:CHAMCHURI_SCENARIO_DB = 'data/local/solar-live-qa.sqlite3'
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal from `frontend/`, run `npm.cmd run build` then
`npm.cmd run preview`. In a third terminal from `frontend/`:

```powershell
$env:OVERVIEW_URL = 'http://127.0.0.1:4173'
node tests/economics.cjs
```

The suite checks the actual cached FX snapshot/cross rate and previously verified
PVGIS sources. It does not hardcode a future FX rate; the recorded 2026-10-26
network example is documented separately. It creates named QA scenarios; missing-cost design inputs are explicit
test assumptions. Failure/stale/no-cache and half-cent rounding UI cases use
labelled fixtures. Use the
normal deterministic Python tests for network-independent verification. For a
different backend port set Vite's `API_PROXY_TARGET` as documented below. Open a
new terminal or restore `CHAMCHURI_SCENARIO_DB` to return to your normal database.

## Custom scenarios and ground plants

Open **http://127.0.0.1:5173/#scenarios** after starting both servers. No new
dependencies are needed for milestone 4. Existing installations only need the
normal frontend rebuild/restart and backend restart to load the new code.

1. Choose S0–S3 as a template, name it, and click **Create custom scenario**.
   Built-ins cannot be saved over. Each copy has its own input/source snapshot.
2. Edit rooftop/battery participation, capacity, dispatch, tariff and finance.
   **Save revision**, then **Recalculate saved scenario**. Unsaved edits and
   saved revisions invalidate current results; previous results remain labelled
   historical/stale. Save before calculating. Reopen restores saved inputs.
3. For a ground plant, fill the physical design or explicitly load the
   **hypothetical design example**. That example supplies no prices/costs.
   Choose **Connection mode** and enter the export limit for that meter.
   Enter an explicit zero to prohibit export. Roof and land budgets are separate.
4. Import your own full-year hourly CSV or deliberately generate hypothetical
   production, or attach a PVGIS source through Solar Explorer. Ground PV never
   silently inherits rooftop profiles. Select the
   source, save and recalculate. Coordinates, offset, tilt/orientation must match
   the imported/generated profile metadata; design changes require a matching
   source. Capacity scales pre-clipping normalized profiles, not already-clipped
   imports with a different inverter/capacity.
5. Enter explicit sale price, sales-tax fraction, capex and recurring costs.
   Blank means missing, not zero. Physical results remain available without
   economics. Separate-meter missing prices do not hide the known building
   bill; affected plant/combined/lifecycle outputs are unavailable. Behind-meter
   missing sale terms also leave the affected building export credit/bill
   unavailable. Evidence references are user supplied, not legal approval.

Results show annual building bill/import/demand, plant sales/costs and combined
expenditure, per-asset energy allocation and curtailment, monthly ledgers,
physical checks, saved assumptions and source references. Capex is a lifecycle
cost, not added to operating energy expenditure. NPV/payback/IRR are available
only with known financial inputs. New scenarios explicitly default to corrected
mode: every selected horizon year is valued and annual battery initial/final
energy is equal, with zero terminal credit. The **Economics mode** selector also
offers explicit workbook compatibility, retaining its year-25 omission and
IRR/battery limitations. Compare dispatch strategies under the same mode.

Default database: **`data/local/scenarios.sqlite3`**, ignored by Git. It persists
across backend restarts and contains revisions, results, production metadata,
original imported CSV text and quality flags. Back it up with Python's SQLite
backup API or stop the backend before copying the file. Do not delete it to
restart the application. To select a different database before launch:

```powershell
$env:CHAMCHURI_SCENARIO_DB = 'data/local/scenarios.sqlite3'
```

Relative paths resolve from the project root. Runtime state is refused inside
`data/raw/` or `reference/`. Schema-1 scenarios remain readable/calculable;
schema-2 scenarios also remain readable. New controls save schema 3 with
explicit economics mode and source references. Legacy records retain effective
workbook compatibility unless deliberately changed. Engine-version changes mark old
calculations stale without deleting them. A different workbook SHA requires a
new custom copy; sources are not silently rebased. This is a single-user local
application with optimistic revision conflicts (HTTP 409), not an authenticated
multi-user deployment. No browser data is used as authoritative persistence.

### Hourly production CSV contract

The header must be exactly:

```csv
timestamp,power_kw_per_kwp,quality_flag
```

Supply exactly 8,760 unique one-hour interval-start instants aligned to the
2019 building source (2019-01-01 00:00+07:00 through 2019-12-31 23:00+07:00,
or equivalent UTC instants). Order can vary; values/flags are aligned by UTC.
Timestamps require explicit offsets. Values must be finite nonnegative
hourly-average **AC-equivalent kW/kWp**, with nonempty original quality flags.
Gaps, duplicates, outside-period rows and missing flags are rejected, not filled.
Maximum uploaded CSV text is 2,000,000 characters. Files are uploaded as JSON
text without changing the original file; no multipart dependency is needed.

Declare whether clipping is **not yet included** (apply the configured
inverter limit once) or **already included** (require the same reference
capacity/inverter; do not clip again). Losses are declared already included;
no extra system-loss factor is applied. If source clipping loss cannot be
recovered it stays unknown. Import classification can be simulation,
hypothetical, or user-declared measurement **not independently verified**.
No imported file is labelled PVGIS by this application.

The hypothetical generator is explicitly a 06:00–18:00 local sine curve with
an entered peak factor. It is not an irradiance, weather, shading or orientation
optimization model. The stored fixed-offset design metadata is a compatibility
constraint, not evidence of physical production. The production boundary is
also used by the PVGIS adapter, whose stricter provider design/time contract is
documented in [production-contract.md](docs/production-contract.md).

## Solar Explorer and PVGIS

Open **http://127.0.0.1:5173/#solar** with both local servers running.
Python needs outbound HTTPS to `re.jrc.ec.europa.eu`; public PVGIS requires no
API key. Browser map tiles use `tile.openstreetmap.org` with visible attribution.
An unavailable map shows a message; coordinate inputs still work. The optional
public `VITE_MAP_TILE_URL` is a build-time setting; rebuild after changing it
and retain appropriate attribution. No PVGIS request is sent from the browser.

1. Create a custom scenario in **Scenarios & EMS** first.
2. In **Solar Explorer**, select which location the map edits (A or B), then
   click the map or enter coordinates and an explicit fixed site UTC offset.
   The original approximate project coordinates remain visible and protected.
3. Enter one shared capacity/tilt/direction/loss/mounting/inverter/year design.
   **Fetch selected location** or **Compare A and B**. Comparison uses identical
   fixed design, dataset and building-clock period; it does not optimize designs.
4. Inspect annual energy/yield, monthly values, a daily hourly-average profile,
   original provider design and full timestamp/energy/provenance limitations.
   These are **modeled historical estimates**, not measurements or forecasts.
5. Select the inspected location and **Save production source**. Only the exact
   building year (2019) may attach; other complete weather years are inspection
   only. No silently remapped years or filled intervals.
6. Select a saved custom scenario and rooftop/ground asset, then **Attach to
   saved scenario**. This saves a new revision and makes results stale. Rooftop
   capacity follows the attached design. Ground enablement, module count/layout,
   meter limits, costs and sale terms require explicit review in the editor.
7. Open **Scenarios & EMS**, reopen that scenario and **Recalculate saved
   scenario**. Saved design edits invalidate results; source-dependent changes
   require matching fetched production. Draft Explorer changes do not mutate
   an existing saved scenario until explicit attachment.

The adapter pins PVGIS 5.3 `seriescalc`, ERA5 2005–2023, fixed crystalline-silicon
design and terrain horizon. It converts documented UTC HH:30 hourly averages
by interval-overlap integration, requesting extra UTC boundary years. Site
offset does not change the building clock. First/last weather years may lack
required boundary coverage and return an explicit error. Aggregate losses are
already included; a configured local inverter cap is applied once afterward.
The provider does not explicitly model that inverter; subhourly clipping is
unavailable. Keep additional cap clipping out of the aggregate loss assumption.
See [production contract](docs/production-contract.md) and
[methodology](docs/calculation-methodology.md) for exact rules/official sources.

Successful raw HTTP responses, hashes, retrieval times, normalized analyses and
quality flags persist in the same SQLite database. Identical requests reuse
immutable cached responses across backend restarts; failures never substitute
synthetic data. Timeout, coverage, rate-limit and service errors are explicit
and can be retried. A/B comparison never changes the historical building load,
tariff or protected profiles. New-location combinations are **counterfactual**.

### Real network verification and Solar browser test

Deterministic tests inject explicitly synthetic provider fixtures; they need no
network. The optional command below makes real official-provider requests on a
cache miss (and prints `cache_hit` on later runs). Run from repository root:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m tools.solar_live_check
```

It populates **`data/local/solar-live-qa.sqlite3`**, leaves your normal database
alone, and writes `data/processed/solar-live-check.json`. To inspect/test those
actual cached responses, stop your QA backend, then from `backend/`:

```powershell
$env:CHAMCHURI_SCENARIO_DB = 'data/local/solar-live-qa.sqlite3'
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal from `frontend/`, build and run preview:

```powershell
npm.cmd run build
npm.cmd run preview
```

In a third terminal from `frontend/`:

```powershell
$env:OVERVIEW_URL = 'http://127.0.0.1:4173'
node tests/solar.cjs
node tests/overview.cjs
node tests/scenarios-4a.cjs
node tests/scenarios-4b.cjs
```

Solar browser tests use the previously fetched **real** Bangkok/Cairo responses;
they assert cache hits. Loading delays and the rate-limit failure are labelled
test intercepts. Map tiles need browser internet access; deterministic backend
tests instead inject fixtures. Tests create explicitly named QA scenarios in
the selected database and write ignored screenshots/JSON to `frontend/test-results/`.
If port 8000 is occupied, use e.g. 8015 and set
`$env:API_PROXY_TARGET = 'http://127.0.0.1:8015'` before starting Vite.

### Custom API

| Route | Purpose |
| --- | --- |
| `GET /api/scenarios` | List saved custom scenario statuses |
| `POST /api/scenarios` | Create `{name, base_scenario}` |
| `GET /api/scenarios/{id}` | Reopen config, revision/source, history and last-result summary |
| `PUT /api/scenarios/{id}` | Save `{name, expected_revision, config}` as a new immutable revision |
| `POST /api/scenarios/{id}/calculate` | Calculate `{expected_revision}` and persist revision-bound results |
| `GET /api/scenarios/{id}/results?date=2019-04-29` | Current results, optionally filter hourly rows; stale/missing returns 409 |
| `GET /api/scenarios/production/sources` | Immutable production references for the active load-source revision |
| `POST /api/scenarios/production/import` | Validate and store normalized CSV and metadata |
| `POST /api/scenarios/production/hypothetical` | Explicitly generate labelled development production |

OpenAPI schemas are at `/docs`. Built-in IDs are refused with 403 in custom
write routes. Calculations never publish a result for a revision changed while
computing. Old calculations retain their own revision/source/engine identity.

## Reconcile and test

From the repository root after setup:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.reconcile --output ../data/processed/reconciliation.json
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe -m pip check
```

The default workbook path is resolved relative to the project, independently of the shell's working directory. All Python module commands above run from `backend/`. To name the source and its timezone assumption explicitly:

```powershell
..\.venv\Scripts\python.exe -m app.reconcile --workbook ../data/raw/Chamchuri5_Solar_Strategy_v5_final.xlsx --mode workbook_baseline --source-utc-offset-hours 7 --output ../data/processed/reconciliation.json
```

The CLI prints annual results and maximum differences per comparison group. Exit codes: **0** = all comparison/physical/hash checks pass; **1** = comparison, physical or preservation failure; **2** = invalid/unsupported input or execution error. `--output` is optional; without it the command only prints results. JSON output is refused inside `data/raw/` or `reference/`. Generated reports under `data/processed/` are ignored by Git and can be regenerated with the same command.

The reconciliation JSON artifact records imported assumptions and original input cell/formula references, source SHA-256, timezone/power basis, quality summaries, calculated monthly bills and annual metrics, cash flows, financial statuses/diagnostics, tolerances, per-group maximum differences, failures and physical checks. It does not contain live readings or external API results. Numeric JSON results are unrounded; display rounding occurs in the CLI and Overview only.

Frontend build and browser checks, from `frontend/`:

```powershell
npm.cmd run build
npm.cmd run test:browser
node tests/scenarios-4a.cjs
node tests/scenarios-4b.cjs
```

Browser checks require both local servers running and installed Google Chrome
(the verified environment already had Chrome; no browser was downloaded).
For an installed Microsoft Edge use `$env:BROWSER_CHANNEL = 'msedge'` first.
They use real Python data for baseline assertions; only failure/stale responses
are deliberately mocked. The suite inspects loading, S0/S2 selection, hourly
inspection, API quality preservation, empty/error/retry/stale/offline states and mobile
overflow. Screenshots and test results go to ignored `frontend/test-results/`.
The 4A/4B browser scripts create clearly named QA scenarios in the running
backend database. To keep those out of your own database, start Python with
`$env:CHAMCHURI_SCENARIO_DB = 'data/processed/browser-qa.sqlite3'`. For production
preview browser tests set `$env:OVERVIEW_URL = 'http://127.0.0.1:4173'` first.
To check the production bundle locally, run `npm.cmd run preview` after build
and open http://127.0.0.1:4173/ while Python is running.

## Files and data flow

```text
data/raw/Chamchuri5_Solar_Strategy_v5_final.xlsx  # immutable original
reference/                                     # immutable assignment/design images
backend/app/workbook.py                        # input mappings, validation and metadata
backend/app/calculations.py                    # independent energy, tariff and finance
backend/app/reconcile.py                       # comparison targets, report and CLI
backend/app/main.py                            # read-only FastAPI presentation adapter
backend/app/scenarios.py                       # SQLite snapshots/results/production persistence
backend/app/scenario_api.py                    # isolated custom-scenario routes
backend/app/pv_assets.py                       # strict design and production-import boundary
backend/app/pv_sizing.py                       # explicit custom panel/DC sizing and roof checks
backend/app/metered.py                         # custom asset dispatch, meter limits and ledgers
backend/app/pvgis.py                           # provider cache, UTC alignment, analyses and production
backend/app/solar_api.py                       # fetch/compare/inspect/save/attach endpoints
backend/app/custom_economics.py                # cyclic battery boundary and full-horizon finance
backend/app/economics.py                       # read-only result projections, ledgers and comparison guards
backend/app/fx.py                              # persistent FX snapshots, cross rates and failure policy
backend/app/load_analysis.py                   # source ranges/floors, duration energy, quality and AC literals
backend/app/ems.py                             # fixed-boundary rule replay and immutable comparison archive
backend/app/live.py                            # isolated demo contract, receiver, SQLite, energy and SSE
backend/tests/test_baseline.py                 # physical/financial/integration tests
backend/tests/test_api.py                      # transport, scenario and accounting tests
backend/tests/test_scenarios.py                # persistence/restart/revisions/isolation
backend/tests/test_scenario_management.py      # deletion isolation/races and panel sizing/source binding
backend/tests/test_ground.py                   # meter physics, imports, money and constraints
backend/tests/test_solar.py                    # synthetic provider contract, cache, failures, attachment/finance
backend/tests/test_economics_fx.py              # synthetic FX contracts, projection/accounting/invariance tests
backend/tests/test_load_analysis.py             # 7A aggregation, filters, duration, AC and quality gate
backend/tests/test_ems.py                       # 7B physics, fairness, limits, meters and persistence
backend/tests/test_live.py                      # demo ordering, gaps, integration, restart and domain isolation
backend/requirements.txt                       # installable pinned direct dependencies
backend/pyproject.toml                         # project/dependency metadata
docs/source-audit.md                           # exact workbook references and source limits
docs/calculation-methodology.md                # implemented baseline rules
docs/baseline-issues.md                        # limitations and proposed corrections
docs/milestone-2-results.md                    # recorded verification results
docs/pv-assets-proposal.md                     # assets/meters model and UI placement
docs/milestone-3-results.md                    # API/UI verification and remaining scope
docs/milestone-4-results.md                    # sequential 4A/4B completion and verification
frontend/src/                                  # typed React Overview and CSS/SVG presentation
frontend/tests/overview.cjs                    # browser checks against local API
frontend/src/LiveLoads.tsx                      # synthetic telemetry view and deliberate demo lifecycle
frontend/src/RooftopControls.tsx                # independent rooftop capacity/panel sizing forms
frontend/tests/scenario-management.cjs          # panel/recalculate/delete flows with own QA scenarios
frontend/tests/live-loads.cjs                   # actual demo/SSE flow and labelled failure/quality fixtures
docs/live-device-contract.md                   # versioned telemetry and required 8B hardware decisions
docs/milestone-8a-results.md                    # implemented behavior, verification and remaining limits
frontend/src/ScenarioView.tsx                  # saved scenario editor and custom results
frontend/src/GroundControls.tsx                # design, sources, connection and price controls
frontend/src/SolarExplorer.tsx                 # map, shared design comparison, provenance and source attachment
frontend/src/EconomicsView.tsx                 # dedicated ledgers, investment, statuses and cash flows
frontend/src/Currency.tsx                      # shared snapshot/selector and display-only money formatter
frontend/src/LoadAnalysis.tsx                  # dedicated load analysis and supported AC summaries
frontend/src/EMSComparison.tsx                 # source/settings, archived rule comparisons and diagnostics
```

Flow: immutable workbook literals and audited links → retained hourly load/quality flags + PV tables + input dataclasses → independent Python profiles/dispatch → monthly energy and demand charges → annual bill savings/cash flows/financial metrics → comparison-only reader of cached targets → JSON reconciliation report.

Overview data flow branches from those same independently calculated results:
Python result → read-only FastAPI adapter → Vite's same-origin `/api` proxy →
typed React display. The runtime API never reads reconciliation caches or
`Scenario_Results`. Custom inputs/immutable production references → separate
metered engine → SQLite result linked to revision/source → dedicated editor.
There is no physical device-control route.

`workbook.py` never reads cached Dispatch/Scenario_Results/PV_Hourly/Calc_Hourly/Scen_Monthly outputs. It reads source formulas without cached values and explicitly recalculates known links. Load rows retain original local datetimes, building/floor kW and every floor source flag; the building flag is recomputed by the workbook's all-original/mixed rule. Import validation rejects gaps, missing/unknown flags, negative or nonnumeric measurements, changed headers and unsupported formulas/sources instead of filling or substituting values.

To evaluate changed assumptions without editing the workbook, use `dataclasses.replace` on `source.inputs` and pass the result to `run_model(source, changed_inputs)`. This recalculates the model; cached workbook targets remain the original baseline and are expected to disagree with intentionally changed inputs. For example, `replace(source.inputs.pv, added_kwp_override=100)` specifies a hypothetical added-PV size. Tests exercise area/capacity, tariff, equipment cost, grid charging and profile-switch changes.

## Baseline behavior and limitations

- Within the protected engine, only `workbook_baseline` and the active Sheet_final profile route are supported. Custom simulations use a separate engine and stored snapshots. Inactive PVGIS/provisional routes fail explicitly. Both new-array profile switches 1/2 and literal added-capacity overrides are supported. Other formula changes need an explicit mapping; this is not an Excel formula evaluator.
- Load is 2019 hourly-average power including preserved flagged fills, not instantaneous telemetry. Source wall times are assumed to be interval starts at fixed UTC+07:00; both assumptions are recorded, not independently verified. PV repeats a monthly typical day and is not measured output.
- The model retains 135 panels/74.25 kWp added to existing 20 kWp, the supplied tariff/holiday simplification, battery minimum initial energy and unmatched final energy, and all finance assumptions. It retains the year-25 valuation omission in `Scenario_Results` B:Z. No correction is silently applied.
- Baseline IRR uses a guarded solver from the workbook's 5% guess. S3 and battery add-on remain unresolved (`n/a` comparison targets). Independent polynomial diagnostics find negative IRRs for those same cash flows; these are reported separately. Multiple/no-root/zero-capex metrics carry explicit statuses and nullable values; no fabricated zero, NaN or infinite result is returned. The guess solver is not a general emulator of Excel's internal algorithm.
- Supplied tariff/price assumptions, export permissions, PV orientation/physical fit, source time basis and upstream fills remain unverified. Corrected custom finance is a separate explicit mode; remaining physical/financial corrections are not silently applied to baseline. See [baseline issues](docs/baseline-issues.md).

Absolute comparison tolerances: 1e-6 kW/kWp/kW-per-kWp, 1e-5 kWh, 0.01 THB, 1e-8 dimensionless fractions, 1e-7 years/IRR rates. Counts/cycles use 1e-6. These allow floating-point aggregation/solver variation, not missing-data substitution. Tests also enforce interval energy balance, efficiency, power/energy limits, no simultaneous operation, monthly demand billing, financial timing, source independence and input sensitivity.

The current Overview supports one simulation day, S0–S3, selected-hour flows,
day energy, full-month bill and full-year comparison. The requested Overview
source/quality/baseline detail panel is removed; original flags and assumptions
remain in Python/API/saved records, and the detailed quality view is in Load Analysis.
Live Loads (optional synthetic demo), Load Analysis, Battery EMS,
Scenarios & EMS, Solar Explorer and Economics are implemented alongside Overview.
Hardware integration remains deferred. Built-in scenarios stay read-only. Custom saved
scenarios and both ground connection modes live only in the dedicated editor.

Live Loads/8B is deferred at the user's request; the existing demo remains
available and does not start automatically. Before any future 8B, specify
actual prototype measurements, sensor/meter and
electrical scope, transport/identity/authentication, clocks/boot/retransmission,
counter semantics and retention. If switching is authorized, obtain verified
GPIO/polarity, relay/load ratings, safe states and acknowledgement/interlock
requirements before implementing it. See the hardware-decision checklist in
`docs/live-device-contract.md`. No demo assumption is a hardware specification.
Held-out EMS validation, verified tariffs/15-minute data and actual ground design,
shading/sale/connection evidence remain separate unresolved analysis work.
