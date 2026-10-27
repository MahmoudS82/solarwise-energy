"""Read-only API boundaries and baseline presentation regression checks."""

from datetime import date
from hashlib import sha256
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.reconcile import DEFAULT_WORKBOOK
from app.workbook import SourceError, import_workbook


class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = import_workbook(DEFAULT_WORKBOOK)
        cls.app = create_app(source_loader=lambda _: cls.source)
        cls.client = TestClient(cls.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def get(self, scenario="S0", day="2019-04-29"):
        response = self.client.get("/api/overview", params={"scenario": scenario, "date": day})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_all_scenarios_retain_annual_and_monthly_baseline_outputs(self):
        for scenario, expected in [("S0", 9917063.466599386), ("S1", 9480521.285667624),
                                   ("S2", 9409067.949082999), ("S3", 9846974.693096602)]:
            payload = self.get(scenario)
            self.assertAlmostEqual(payload["annual"]["bill_thb"], expected, places=6)
            result = self.app.state.model.scenarios[scenario]
            for month in range(1, 13):
                data = self.get(scenario, f"2019-{month:02d}-01")
                self.assertAlmostEqual(data["accounting"]["building_bill_thb"], result.months[month - 1].bill_thb)
                self.assertEqual(data["accounting"]["period"], f"2019-{month:02d}")

    def test_hourly_balance_source_flags_and_separate_rooftop_identities(self):
        payload = self.get("S2")
        self.assertEqual(len(payload["hours"]), 24)
        self.assertEqual([a["id"] for a in payload["assets"]], ["existing_rooftop", "added_rooftop"])
        self.assertEqual(payload["ground_plant"]["status"], "not_configured_in_protected_baseline")
        for h in payload["hours"]:
            self.assertAlmostEqual(h["pv_kw"], h["existing_rooftop_kw"] + h["added_rooftop_kw"])
            self.assertAlmostEqual(h["load_kw"] + h["charge_kw"], h["pv_kw"] + h["grid_import_kw"] + h["discharge_kw"] - h["export_kw"])
            self.assertEqual(len(h["floor_sources"]), 7)
            expected = "all_orig" if all(s == "orig2019" for s in h["floor_sources"]) else "mixed"
            self.assertEqual(h["building_source"], expected)
            self.assertTrue(h["timestamp"].endswith("+07:00"))
        self.assertIn("Hourly-average", payload["source"]["power_basis"])
        self.assertEqual(payload["tariff"]["peak_start"], 9)
        self.assertEqual(payload["tariff"]["peak_end"], 22)

    def test_snapshot_isolation_financial_semantics_and_no_fake_plant(self):
        s0 = self.get("S0")
        s2 = self.get("S2")
        self.assertNotEqual(s0["scenario"]["snapshot_id"], s2["scenario"]["snapshot_id"])
        s2["scenario"]["assumptions"]["inputs"]["pv"]["existing_kwp"] = 999
        self.assertEqual(self.get("S0")["scenario"]["snapshot_id"], s0["scenario"]["snapshot_id"])
        self.assertFalse(s0["assets"][1]["enabled"])
        self.assertTrue(s2["assets"][1]["enabled"])
        ledger = s2["accounting"]
        self.assertIsNone(ledger["plant_sales_revenue_thb"])
        self.assertIsNone(ledger["plant_operating_costs_thb"])
        self.assertEqual(ledger["combined_net_energy_expenditure_thb"], ledger["building_bill_thb"])
        self.assertAlmostEqual(ledger["building_import_charges_thb"] - ledger["building_export_credit_thb"], ledger["building_bill_thb"])
        self.assertIsNone(self.get("S3")["annual"]["irr"]["value"])

    def test_invalid_scenario_date_empty_date_and_no_device_mutations(self):
        self.assertEqual(self.client.get("/api/overview?scenario=ground").status_code, 422)
        self.assertEqual(self.client.get("/api/overview?date=bad").status_code, 422)
        self.assertEqual(self.client.get("/api/overview?connection_mode=separate_export_meter").status_code, 422)
        response = self.client.get("/api/overview?date=2020-01-01")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "no_data_for_date")
        self.assertEqual(self.client.post("/api/overview", json={"connection_mode": "separate_export_meter"}).status_code, 405)
        self.assertEqual(self.client.post("/api/device/command", json={"relay": True}).status_code, 404)

    def test_source_failure_and_changed_source_are_explicit(self):
        with patch("app.main.sha256") as digest:
            digest.return_value.hexdigest.return_value = "changed"
            response = self.client.get("/api/overview")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["detail"]["code"], "source_changed")
        def fail(_):
            raise SourceError("Test missing source")
        with patch("app.main.logging.getLogger"), TestClient(create_app(source_loader=fail)) as client:
            response = client.get("/api/health")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["detail"]["code"], "source_unavailable")
        self.assertEqual(self.client.get("/api/health").json()["status"], "ready")

    def test_original_file_not_changed(self):
        self.assertEqual(sha256(DEFAULT_WORKBOOK.read_bytes()).hexdigest(), self.source.sha256)


if __name__ == "__main__":
    unittest.main()
