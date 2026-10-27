"""Opt-in REAL Frankfurter call on a persistent-cache miss. Never a fixture."""
from pathlib import Path
import json
import sys

from app.fx import FXService
from app.scenarios import ScenarioStore

path = Path(sys.argv[1] if len(sys.argv)>1 else '../data/local/solar-live-qa.sqlite3')
service = FXService(ScenarioStore(path))
result = service.display('EGP')
folder=Path('../data/processed')
folder.mkdir(parents=True,exist_ok=True)
(folder/'fx-live-check.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result,indent=2))
if result['currency'] != 'EGP': raise SystemExit(1)
