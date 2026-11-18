"""Single-origin delivery must not hide API errors or expose project files."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.web import mount_frontend


class WebTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.dist = self.root / "frontend" / "dist"
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_text('<html><script src="/assets/app.js"></script></html>', encoding="utf-8")
        (self.dist / "assets" / "app.js").write_text('console.log("test fixture");', encoding="utf-8")
        (self.root / ".env").write_text("TEST_SECRET=not_public", encoding="utf-8")

    def client(self, **configuration):
        app = FastAPI()

        @app.get("/api/health")
        def health():
            return {"status": "test_fixture"}

        with patch.dict(os.environ, configuration):
            mount_frontend(app, self.root)
        return TestClient(app)

    def test_index_assets_and_api_share_origin(self):
        client = self.client(CHAMCHURI_FRONTEND_DIST="frontend/dist")
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertEqual(response.headers["cache-control"], "no-cache")
        self.assertEqual(client.head("/").content, b"")
        self.assertIn('test fixture', client.get("/assets/app.js").text)
        self.assertEqual(client.get("/api/health").json(), {"status": "test_fixture"})

    def test_missing_paths_and_methods_do_not_become_html(self):
        client = self.client(CHAMCHURI_FRONTEND_DIST="frontend/dist")
        for url in ("/api/missing", "/api/device/command", "/assets/missing.js", "/.env", "/data/raw/book.xlsx", "/backend/app/main.py", "/assets/%2e%2e/%2e%2e/.env"):
            with self.subTest(url=url):
                response = client.get(url)
                self.assertEqual(response.status_code, 404)
                self.assertNotIn("<html>", response.text)
                self.assertNotIn("not_public", response.text)
        self.assertEqual(client.post("/api/health").status_code, 405)
        self.assertEqual(client.post("/api/device/command").status_code, 404)

    def test_unbuilt_frontend_is_explicit_and_api_remains_available(self):
        client = self.client(CHAMCHURI_FRONTEND_DIST="missing-build")
        response = client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "frontend_not_built")
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertEqual(client.get("/assets/app.js").status_code, 404)

    def test_absolute_build_directory_override(self):
        client = self.client(CHAMCHURI_FRONTEND_DIST=str(self.dist))
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/assets/app.js").status_code, 200)
