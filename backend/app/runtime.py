"""Hosting capabilities, not a replacement for durable shared persistence."""

import os
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

from fastapi.responses import JSONResponse

WORKBOOK = "Chamchuri5_Solar_Strategy_v5_final.xlsx"


class Runtime:
    def __init__(self):
        self.serverless = os.environ.get("VERCEL") == "1"
        self.instance_id = uuid4().hex if self.serverless else None
        self.storage_mode = os.environ.get("CHAMCHURI_STORAGE_MODE", "unconfigured") if self.serverless else "local_sqlite"
        if self.serverless and self.storage_mode not in ("unconfigured", "ephemeral"):
            raise ValueError("Vercel currently supports only explicit ephemeral SQLite testing. External durable storage needs an adapter; a DATABASE_URL alone is not supported.")

    def database(self):
        if self.serverless:
            # Never write into the read-only deployment or suggest a durable mount.
            return Path(gettempdir()) / "chamchuri-energy" / "scenarios.sqlite3"
        return Path(os.environ.get("CHAMCHURI_SCENARIO_DB", "data/local/scenarios.sqlite3"))

    def snapshot(self):
        return {"hosting": "vercel_functions" if self.serverless else "local",
                "storage_mode": self.storage_mode,
                "durable_shared_storage": False if self.serverless else None,
                "instance_id": self.instance_id,
                "interactive_storage_enabled": not self.serverless or self.storage_mode == "ephemeral",
                "live_demo_available": not self.serverless,
                "message": ("Temporary storage on this server instance only. Saved scenarios, calculations, imported production, PVGIS/FX caches and EMS archives can disappear or be unavailable on another instance. External shared storage is required for reliable saves."
                            if self.serverless and self.storage_mode == "ephemeral" else
                            "Persistent storage is not configured. Scenario, production, EMS and FX operations are unavailable. Set CHAMCHURI_STORAGE_MODE=ephemeral only to test temporary interactive calculations; this does not enable durable saves."
                            if self.serverless else "Local SQLite persistence; preserve and back up its files.")}

    def blocked(self, path, method):
        if not self.serverless:
            return None
        if path == "/api/live" or path.startswith("/api/live/"):
            return JSONResponse(status_code=503, content={"detail": {
                "code": "live_runtime_unsupported", "message": "Live Loads requires a persistent producer and shared telemetry service. Local demo tasks and SSE are disabled on Vercel; no hardware or replacement data is started."}})
        storage_path = any(path == prefix or path.startswith(prefix+"/") for prefix in ("/api/scenarios", "/api/solar", "/api/ems", "/api/fx"))
        if self.storage_mode != "ephemeral" and (storage_path or method in ("POST", "PUT", "PATCH", "DELETE")):
            return JSONResponse(status_code=503, content={"detail": {
                "code": "persistent_storage_required", "message": self.snapshot()["message"]}})
        return None
