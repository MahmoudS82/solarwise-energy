"""Protected baseline API with an isolated custom simulation router. No device commands."""

from contextlib import asynccontextmanager
from datetime import date as Date, datetime, timezone
from hashlib import sha256
import logging
import os
from pathlib import Path
from typing import Literal
from threading import Lock

from fastapi import FastAPI, HTTPException, Query, Request, Response

from .calculations import BASELINE_MODE, run_model
from .overview import project_overview
from .workbook import import_workbook
from .scenarios import ScenarioStore
from .scenario_api import make_router
from .runtime import Runtime, WORKBOOK

ROOT = Path(__file__).resolve().parents[2]

def create_app(workbook_path: Path | None = None, *, source_loader=import_workbook, db_path: Path | None = None,
               demo_db_path: Path | None = None) -> FastAPI:
    runtime = Runtime()
    default_source = Path(__file__).resolve().parents[1] / "source-data" / WORKBOOK if runtime.serverless else Path("data/raw") / WORKBOOK
    configured = workbook_path or Path(os.environ.get("CHAMCHURI_WORKBOOK", str(default_source)))
    configured = configured if configured.is_absolute() else ROOT / configured
    initialization_lock = Lock()

    def initialize_baseline(app):
        # Some function adapters invoke ASGI without lifespan. Load once per
        # warm instance, using the independent engine, never cached results.
        with initialization_lock:
            if runtime.serverless and app.state.initialization_attempted:
                return
            app.state.initialization_attempted = True
            app.state.model = app.state.source = None
            try:
                source = source_loader(configured)
                app.state.model = run_model(source)
                app.state.source = source
                app.state.computed_at = datetime.now(timezone.utc).isoformat()
            except Exception:
                logging.getLogger(__name__).exception("Baseline workbook could not be loaded")

    @asynccontextmanager
    async def lifespan(app):
        initialize_baseline(app)
        if not runtime.serverless:
            app.state.demo_service.store.interrupt()
        try:
            yield
        finally:
            if not runtime.serverless:
                await app.state.demo_service.stop(reason="backend_shutdown")

    app = FastAPI(title="Chamchuri Energy", version="0.3.0", lifespan=lifespan)
    app.state.model = app.state.source = None
    app.state.initialization_attempted = False
    app.state.runtime = runtime

    @app.middleware("http")
    async def hosting_boundary(request: Request, call_next):
        response = runtime.blocked(request.url.path, request.method)
        if response is None:
            response = await call_next(request)
        if request.url.path == "/api" or request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            if runtime.serverless:
                response.headers["X-Chamchuri-Storage"] = runtime.storage_mode
                response.headers["X-Chamchuri-Instance"] = runtime.instance_id
        return response

    @app.get("/api/runtime")
    def runtime_status():
        return runtime.snapshot()

    def ready():
        if runtime.serverless:
            initialize_baseline(app)
        if app.state.model is None:
            raise HTTPException(503, {"code": "source_unavailable", "message": "Baseline source unavailable. Check backend configuration and restart."})
        source = app.state.source
        try:
            unchanged = sha256(source.path.read_bytes()).hexdigest() == source.sha256
        except OSError:
            unchanged = False
        if not unchanged:
            raise HTTPException(503, {"code": "source_changed", "message": "Source changed since calculation. Restart the backend to reload; previous results are stale."})
        return source, app.state.model

    @app.get("/api/health")
    def health():
        source, _ = ready()
        return {"status": "ready", "mode": BASELINE_MODE, "source_sha256": source.sha256}

    @app.get("/api/overview")
    def overview(response: Response, request: Request, scenario: Literal["S0", "S1", "S2", "S3"] = "S0",
                 date: Date | None = Query(None)):
        response.headers["Cache-Control"] = "no-store"
        if set(request.query_params) - {"scenario", "date"}:
            raise HTTPException(422, {"code": "unsupported_option", "message": "This protected endpoint accepts only baseline scenario and date selection. Edit plant design and connection modes through custom scenarios."})
        source, model = ready()
        return project_overview(source, model, scenario, date, app.state.computed_at)

    database = db_path or runtime.database()
    database = database if database.is_absolute() else ROOT / database
    store = ScenarioStore(database)
    app.include_router(make_router(ready, store))
    from .pvgis import SolarService
    from .solar_api import make_solar_router
    app.state.solar_service = SolarService(store)
    app.include_router(make_solar_router(ready, store, app.state.solar_service))
    from .fx import FXService
    from .economics import make_economics_router
    app.state.fx_service = FXService(store)
    app.include_router(make_economics_router(ready, store, app.state.fx_service))
    from .load_analysis import make_load_router
    app.include_router(make_load_router(ready))
    from .ems import make_ems_router
    app.include_router(make_ems_router(ready,store))
    if not runtime.serverless:
        from .live import DemoStore, DemoService, make_live_router
        demo_database = demo_db_path or (database.with_name(database.stem + "-demo.sqlite3") if db_path else
                                      Path(os.environ.get("CHAMCHURI_DEMO_DB", "data/local/demo-telemetry.sqlite3")))
        demo_database = demo_database if demo_database.is_absolute() else ROOT / demo_database
        if demo_database.resolve() == database.resolve():
            raise ValueError("Demo telemetry requires a separate database from scenarios/PVGIS/FX")
        app.state.demo_service = DemoService(DemoStore(demo_database))
        app.include_router(make_live_router(app.state.demo_service))
        from .web import mount_frontend
        mount_frontend(app, ROOT)
    return app


app = create_app()
