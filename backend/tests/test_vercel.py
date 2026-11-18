"""Local Vercel-contract checks; these do not simulate a hosted Vercel build."""

from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app, ROOT
from app.runtime import Runtime
from app.reconcile import DEFAULT_WORKBOOK
from app.workbook import import_workbook


class VercelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = import_workbook(DEFAULT_WORKBOOK)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.scratch = Path(self.temp.name)
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"VERCEL": "1", "CHAMCHURI_STORAGE_MODE": "ephemeral"}).start()
        patch("app.runtime.gettempdir", return_value=str(self.scratch)).start()

    def app(self, **kwargs):
        return create_app(source_loader=lambda _: self.source, **kwargs)

    def test_configuration_routes_keep_paths_methods_and_query_intact(self):
        config = json.loads((ROOT / "vercel.json").read_text())
        self.assertEqual(set(config["services"]), {"frontend", "backend"})
        self.assertEqual(config["services"]["backend"]["entrypoint"], "app.main:app")
        self.assertEqual(config["services"]["frontend"]["buildCommand"], "npm run build:vercel")
        self.assertNotIn("framework", config)
        for service in config["services"].values():
            self.assertNotIn("bindings", service)
        def owner(path):
            for rule in config["rewrites"]:
                if re.fullmatch(rule["source"], path):
                    self.assertNotIn("path", rule["destination"])
                    return rule["destination"]["service"]
        for path in ("/api", "/api/health", "/api/scenarios", "/api/solar/fetch", "/api/unknown"):
            self.assertEqual(owner(path), "backend")
        for path in ("/", "/assets/x.js", "/apiculture", "/economics"):
            self.assertEqual(owner(path), "frontend")
        with TestClient(self.app()) as client:
            self.assertEqual(client.get("/api/overview?scenario=S2&date=2019-04-29").json()["scenario"]["id"], "S2")
            self.assertEqual(client.post("/api/health").status_code, 405)
            self.assertEqual(client.get("/api/not-found").status_code, 404)
            self.assertEqual(client.get("/health").status_code, 404)
            self.assertEqual(client.get("/source-data/"+DEFAULT_WORKBOOK.name).status_code, 404)

    def test_temporary_interactive_create_edit_recalculate_and_isolation(self):
        with TestClient(self.app()) as client:
            runtime = client.get("/api/runtime").json()
            self.assertFalse(runtime["durable_shared_storage"])
            self.assertTrue(runtime["interactive_storage_enabled"])
            a = client.post("/api/scenarios", json={"name": "A", "base_scenario": "S1"}).json()
            b = client.post("/api/scenarios", json={"name": "B", "base_scenario": "S1"}).json()
            url = "/api/scenarios/"+a["id"]
            result = client.post(url+"/calculate", json={"expected_revision": 1})
            self.assertEqual(result.status_code, 200, result.text)
            bill = result.json()["last_result"]["summary"]["annual"]["bill_thb"]
            config = deepcopy(a["config"])
            config["inputs"]["pv"]["added_kwp_override"] = 150
            self.assertTrue(client.put(url, json={"name": "A changed", "expected_revision": 1, "config": config}).json()["stale"])
            self.assertEqual(client.get(url+"/results?date=2019-04-29").status_code, 409)
            result = client.post(url+"/calculate", json={"expected_revision": 2}).json()
            self.assertLess(result["last_result"]["summary"]["annual"]["bill_thb"], bill)
            self.assertEqual(client.get(url+"/results").json()["detail"]["code"], "profile_date_required")
            daily = client.get(url+"/results?date=2019-04-29")
            self.assertEqual(len(daily.json()["hours"]), 24)
            self.assertEqual(len(daily.json()["monthly"]), 12)
            self.assertLess(len(daily.content), 4_500_000)
            self.assertEqual(client.get("/api/scenarios/"+b["id"]).json()["revision"], 1)
            economics = client.get("/api/economics", params={"scenario": a["id"], "baseline": "S0"})
            self.assertEqual(economics.status_code, 200, economics.text)
            self.assertEqual(economics.headers["x-chamchuri-storage"], "ephemeral")
        # Reopening the same scratch directory can work, but is NOT a durability promise.
        with TestClient(self.app()) as client:
            self.assertEqual(client.get(url).json()["revision"], 2)
        with patch("app.runtime.gettempdir", return_value=str(self.scratch / "another-instance")):
            with TestClient(self.app()) as client:
                self.assertEqual(client.get(url).status_code, 404)

    def test_storage_requires_opt_in_and_live_never_starts(self):
        with patch.dict(os.environ, {"CHAMCHURI_STORAGE_MODE": "unconfigured"}):
            app = self.app()
            with TestClient(app) as client:
                self.assertEqual(client.get("/api/health").status_code, 200)
                self.assertEqual(client.get("/api/economics?scenario=S1&baseline=S0").status_code, 200)
                for path in ("/api/scenarios", "/api/solar/options", "/api/ems/options", "/api/fx/display?currency=EGP"):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 503)
                    self.assertEqual(response.json()["detail"]["code"], "persistent_storage_required")
                self.assertEqual(client.post("/api/scenarios", json={"name": "Blocked", "base_scenario": "S0"}).status_code, 503)
        app = self.app()
        self.assertFalse(hasattr(app.state, "demo_service"))
        with TestClient(app) as client:
            for method, path in (("GET", "state"), ("GET", "events"), ("POST", "start"), ("POST", "stop")):
                response = client.request(method, "/api/live/demo/"+path)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["detail"]["code"], "live_runtime_unsupported")

    def test_scratch_paths_and_no_fake_external_database_mode(self):
        with patch.dict(os.environ, {"CHAMCHURI_SCENARIO_DB": "/read-only/deployment.sqlite3"}):
            runtime = Runtime()
            self.assertTrue(runtime.database().is_relative_to(self.scratch))
        with patch.dict(os.environ, {"CHAMCHURI_STORAGE_MODE": "postgres"}):
            with self.assertRaisesRegex(ValueError, "adapter"):
                Runtime()

    def test_no_lifespan_adapter_initializes_real_baseline_once(self):
        app = self.app()
        client = TestClient(app)  # Deliberately no context: no ASGI lifespan.
        with patch("app.main.run_model", wraps=__import__("app.calculations", fromlist=["run_model"]).run_model) as engine:
            for _ in range(2):
                response = client.get("/api/overview?scenario=S2&date=2019-04-29")
                self.assertEqual(response.status_code, 200, response.text)
                self.assertAlmostEqual(response.json()["annual"]["bill_thb"], 9409067.949082999)
            self.assertEqual(engine.call_count, 1)

    def test_packaged_source_independent_of_cwd_and_originals_unchanged(self):
        spec = importlib.util.spec_from_file_location("prepare_vercel", ROOT / "backend/tools/prepare_vercel.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        backend = self.scratch / "checkout/backend"
        shutil.copytree(ROOT / "backend/app/presets", backend / "app/presets")
        raw = backend.parent / "data/raw"
        raw.mkdir(parents=True)
        shutil.copyfile(DEFAULT_WORKBOOK, raw / DEFAULT_WORKBOOK.name)
        original_sha = sha256(DEFAULT_WORKBOOK.read_bytes()).hexdigest()
        inventory = module.prepare(backend)
        self.assertEqual(inventory["workbook"]["sha256"], original_sha)
        packaged = backend / "source-data" / DEFAULT_WORKBOOK.name
        self.assertEqual(sha256(packaged.read_bytes()).hexdigest(), original_sha)
        # Actual staged deployment file is the default without a host-specific env path.
        module.prepare()
        with patch.dict(os.environ):
            os.environ.pop("CHAMCHURI_WORKBOOK", None)
            previous_cwd = Path.cwd()
            try:
                os.chdir(self.scratch)
                app = create_app()
                with TestClient(app) as client:
                    self.assertEqual(client.get("/api/health").json()["source_sha256"], original_sha)
            finally:
                os.chdir(previous_cwd)
        (raw / DEFAULT_WORKBOOK.name).write_bytes(b"bad fixture")
        with self.assertRaisesRegex(ValueError, "hash"):
            module.prepare(backend)
        self.assertEqual(sha256(DEFAULT_WORKBOOK.read_bytes()).hexdigest(), original_sha)


if __name__ == "__main__":
    unittest.main()
