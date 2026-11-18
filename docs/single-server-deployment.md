# Single-server delivery — 2026-10-27

The built React application and all existing FastAPI routes can now use one
Python process, one port and one public origin. No second frontend runtime,
production Vite proxy or cross-origin API configuration is needed. Existing
hot-reload development remains available. This is packaging, not a new energy
model, hosting subscription, hosted deployment or authentication feature.

## Files and flow

- `backend/app/web.py`: `/` serves the built index with revalidation; `/assets`
  serves the compiled assets. It does not expose the project directory. The
  hash-based page navigation needs no catch-all HTML route. Unknown API routes,
  unsupported methods and missing assets retain their actual 404/405 responses.
  An unbuilt index gives an explicit 503; API-only startup remains possible.
- `backend/app/main.py`: registers delivery after the existing API routers;
  importer, calculation engines, stores and provider adapters are unchanged.
- `run.ps1`: builds the frontend and starts the local Python environment;
  `-SkipBuild` reuses the bundle and `-Port` chooses a free port. It does not
  install software, publish externally, start a demo or change saved scenarios.
- `Dockerfile` / `.dockerignore`: isolated Node 22 frontend build, Python 3.12
  runtime as a non-root user, no local caches/databases/secrets in build context.
  `PORT` is honored, otherwise 8000. One process/replica only. Persist
  `/app/data/local` on a durable volume for hosted SQLite data.

Flow: browser -> same-origin FastAPI index/assets and `/api` -> existing Python
calculations/SQLite/provider adapters. The workbook stays a read-only input;
the frontend does not download it. THB, source identities, quality flags,
production alignment, economics and protected S0–S3 are unchanged.

## Local verification

Exact setup, one-command launch, Docker and temporary tunnel instructions are
in README. QA used a separate `data/processed/single-server-qa.sqlite3` database
and port 8016, leaving the user's ordinary database and servers untouched.

Performed checks:

- Production TypeScript/Vite build: PASS.
- Full Python suite: PASS, 106 tests in 143.925 s, including existing scenario
  persistence/isolation, PVGIS/FX fixture contracts, load/EMS and demo regression
  checks. Run from `backend/` with
  `..\.venv\Scripts\python.exe -m unittest discover -s tests`.
- Four delivery tests: PASS. Index/HEAD, JavaScript, relative/absolute build
  configuration, missing build, API availability, no HTML fallback for missing
  routes, 404/405 behavior and rejection of project-file/traversal requests.
- `run.ps1` PowerShell parser: PASS. Actual `-SkipBuild -Port 8016` launch:
  PASS; React was built separately with the same build command.
- Existing Overview browser suite against **FastAPI directly** at
  `http://127.0.0.1:8016`: PASS, 10 checks. Real S0/S2 data, hour selection,
  source flags, 404 empty state, offline/reconnect and retry; source-change and
  request-failure states use explicitly identified mocks.
- Desktop 1512px and mobile 390px screenshots visually inspected; mobile has
  no horizontal page overflow and no uncaught browser errors.
- Full baseline reconciliation: PASS, 175,913 comparisons including all 48
  monthly bills. Maximum monthly bill difference 5.82e-10 THB; maximum annual
  monetary difference 2.55e-8 THB. Physical checks passed. Original workbook and
  both reference-image SHA-256 hashes still match the source audit.
- Python `pip check`: PASS. No new runtime dependency.

Browser artifacts remain ignored under `frontend/test-results/`, including
`browser-checks.json`, `overview-desktop.png` and `overview-mobile.png`.
Reconciliation is generated under ignored `data/processed/`.

## Limitations

Docker is not installed in the verified workstation environment, so the image
build, container permissions/volume initialization and hosted runtime have
**not** been exercised. Test the provided build/run commands before relying on
a container deployment. No provider account, paid resource or public tunnel was
created, and no new live PVGIS/FX request is claimed by this verification.

Single-server delivery cannot remove a provider's card requirement or supply
free permanent compute. A Quick Tunnel is an optional temporary share while
the computer and Python/tunnel processes remain on; it does not support SSE,
so Live Loads streaming is not supported through that route. The existing demo
remains inactive by default. Provider APIs still require network connectivity.

The application has no authentication. Anyone given a public URL can use the
custom scenario editing/deletion APIs against the shared server database.
Use trusted recipients and demo data; authentication and durable hosted storage
need their own scope before wider use. An empty Docker volume does not import
the existing local scenario/PVGIS/FX database automatically. Do not publish the
database or `.env` to GitHub as a workaround.
