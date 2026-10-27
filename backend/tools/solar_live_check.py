"""Opt-in real network integration check; never part of deterministic tests.

Run from backend: python -m tools.solar_live_check [database path]
"""
from pathlib import Path
import json
import sys

from app.pvgis import SolarComparison, SolarDesign, SolarService, SolarSite
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioStore
from app.workbook import import_workbook

source = import_workbook(DEFAULT_WORKBOOK)
path = Path(sys.argv[1] if len(sys.argv) > 1 else "../data/local/solar-live-qa.sqlite3")
service = SolarService(ScenarioStore(path))
request = SolarComparison(site_a=SolarSite(latitude=13.74, longitude=100.53, utc_offset_hours=7),
                          site_b=SolarSite(latitude=30.04, longitude=31.24, utc_offset_hours=2),
                          design=SolarDesign())
result = service.compare(request, source)
summary = {"kind": "real_provider_adapter_check", "shared_design": result["shared_design"],
           "comparison_basis": result["comparison_basis"], "runs": []}
for key in ("a", "b"):
    run = result[key]
    saved = service.save(run["id"], source)
    summary["runs"].append({"site": key, "id": run["id"], "production_id": saved["id"],
                            "cache_hit": run["cache_hit"], "annual": run["annual"],
                            "alignment": run["metadata"]["alignment"], "request": run["metadata"]["request_parameters"],
                            "retrieved_at": run["metadata"]["retrieved_at"], "response_sha256": run["metadata"]["response_sha256"]})
folder = Path("../data/processed")
folder.mkdir(parents=True, exist_ok=True)
(folder/"solar-live-check.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
print(json.dumps(summary, indent=2))
