"""Serve the built hash-routed React app without a second runtime server."""

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def mount_frontend(app: FastAPI, root: Path) -> None:
    configured = Path(os.environ.get("CHAMCHURI_FRONTEND_DIST", "frontend/dist"))
    directory = configured if configured.is_absolute() else root / configured

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def index():
        document = directory / "index.html"
        if not document.is_file():
            raise HTTPException(503, {
                "code": "frontend_not_built",
                "message": "Build the frontend with npm run build in frontend/, then reopen this page. API routes remain available.",
            })
        return FileResponse(document, headers={"Cache-Control": "no-cache"})

    # The UI uses /#page navigation. No catch-all HTML fallback: unknown API,
    # device, source-file and asset paths must retain actual 404/405 responses.
    # An API-only checkout still starts before the first frontend build. Build
    # before starting (or restart afterwards) to register the asset directory.
    if (directory / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=directory / "assets"), name="web-assets")
