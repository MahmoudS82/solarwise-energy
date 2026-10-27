"""4A gate: persistence, version/source identity, stale behavior, isolation."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from app.main import create_app
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioConflict, ScenarioStore, encode
from app.workbook import import_workbook


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = import_workbook(DEFAULT_WORKBOOK)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name) / "scenarios.sqlite3"
        self.store = ScenarioStore(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_create_save_restart_reopen_recalculate_and_isolation(self):
        a = self.store.create("A", "S2", self.source)
        b = self.store.create("B", "S2", self.source)
        self.assertTrue(a["stale"])
        calculated = self.store.calculate(a["id"], 1, self.source)
        self.assertFalse(calculated["stale"])
        original_bill = calculated["last_result"]["summary"]["annual"]["bill_thb"]
        config = deepcopy(a["config"])
        config["inputs"]["pv"]["added_kwp_override"] = 150
        saved = self.store.save(a["id"], "A changed", 1, config, self.source)
        self.assertTrue(saved["stale"])
        self.assertEqual(saved["last_result"]["revision"], 1)
        with self.assertRaises(ScenarioConflict):
            self.store.result(a["id"], self.source)
        reopened = ScenarioStore(self.path)
        self.assertEqual(reopened.get(a["id"], self.source)["revision"], 2)
        self.assertIsNone(reopened.get(b["id"], self.source)["config"]["inputs"]["pv"]["added_kwp_override"])
        result = reopened.calculate(a["id"], 2, self.source)
        self.assertLess(result["last_result"]["summary"]["annual"]["bill_thb"], original_bill)
        self.assertEqual(len(result["history"]), 2)
        self.assertEqual(result["source"]["sha256"], self.source.sha256)
        self.assertFalse(ScenarioStore(self.path).get(a["id"], self.source)["stale"])

    def test_conflicting_edits_and_protected_builtins(self):
        a = self.store.create("A", "S0", self.source)
        self.store.save(a["id"], "A", 1, a["config"], self.source)
        with self.assertRaises(ScenarioConflict):
            self.store.save(a["id"], "Lost update", 1, a["config"], self.source)
        with self.assertRaises(ScenarioConflict):
            self.store.calculate(a["id"], 1, self.source)
        for ident in ("S0", "S1", "S2", "S3"):
            with self.assertRaises(PermissionError):
                self.store.save(ident, "bad", 1, a["config"], self.source)

    def test_source_change_is_not_silent_rebase(self):
        a = self.store.create("A", "S0", self.source)
        changed = replace(self.source, sha256="different")
        self.assertTrue(self.store.get(a["id"], changed)["source_mismatch"])
        with self.assertRaises(ScenarioConflict):
            self.store.calculate(a["id"], 1, changed)

    def test_http_restart_persistence_and_restricted_writes(self):
        def app():
            return create_app(source_loader=lambda _: self.source, db_path=self.path)
        with TestClient(app()) as client:
            a = client.post("/api/scenarios", json={"name": "Saved from API", "base_scenario": "S1"}).json()
            self.assertEqual(client.post(f"/api/scenarios/{a['id']}/calculate", json={"expected_revision": 1}).status_code, 200)
        with TestClient(app()) as client:
            reopened = client.get(f"/api/scenarios/{a['id']}").json()
            self.assertFalse(reopened["stale"])
            self.assertEqual(client.get(f"/api/scenarios/{a['id']}/results?date=2019-04-29").status_code, 200)
            config = reopened["config"]
            config["inputs"]["pv"]["added_kwp_override"] = 100
            update = {"name": "Edited", "expected_revision": 1, "config": config}
            self.assertEqual(client.put(f"/api/scenarios/{a['id']}", json=update).status_code, 200)
            self.assertEqual(client.get(f"/api/scenarios/{a['id']}/results").status_code, 409)
            self.assertEqual(client.put("/api/scenarios/S1", json=update).status_code, 403)
            self.assertEqual(client.post("/api/device/command", json={"relay": True}).status_code, 404)
            self.assertEqual(client.get("/api/overview?scenario=S1").json()["annual"]["bill_thb"], 9480521.285667624)

    def test_legacy_schema_one_is_preserved_and_explicitly_upgraded(self):
        a = self.store.create("Legacy 4A fixture", "S1", self.source)
        config = {k: a["config"][k] for k in ("schema_version", "base_scenario", "inputs")}
        config["schema_version"] = 1
        with self.store.connection() as db:
            db.execute("UPDATE revisions SET config=? WHERE scenario_id=?", (encode(config), a["id"]))
        reopened = ScenarioStore(self.path)
        calculated = reopened.calculate(a["id"], 1, self.source)
        self.assertEqual(calculated["config"]["schema_version"], 1)
        self.assertAlmostEqual(calculated["last_result"]["summary"]["annual"]["bill_thb"], 9480521.285667624, places=6)
        updated = reopened.save(a["id"], "Upgraded", 1, a["config"], self.source)
        self.assertEqual(updated["config"]["schema_version"], 3)
        self.assertTrue(updated["stale"])
        with self.assertRaises(ValueError):
            reopened.save(a["id"], "Downgraded", 2, config, self.source)


if __name__ == "__main__":
    unittest.main()
