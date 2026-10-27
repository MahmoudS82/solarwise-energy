"""One real official-provider request for timestamp/provenance inspection."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import httpx

root = Path(__file__).resolve().parents[2]
url = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
params = dict(lat=13.74, lon=100.53, peakpower=1, angle=15, aspect=0,
              pvcalculation=1, raddatabase="PVGIS-ERA5", startyear=2018, endyear=2019,
              pvtechchoice="crystSi", mountingplace="free", loss=14, trackingtype=0,
              usehorizon=1, components=0, optimalinclination=0, optimalangles=0, outputformat="json")
response = httpx.get(url, params=params, timeout=90)
response.raise_for_status()
body = response.json()
folder = root / "data/processed/pvgis-real-probe"
folder.mkdir(parents=True, exist_ok=True)
(folder / "response.json").write_bytes(response.content)
hourly = body.get("outputs", {}).get("hourly", [])
summary = {"kind": "real_network_probe", "url": str(response.url), "retrieved_at": datetime.now(timezone.utc).isoformat(),
           "status": response.status_code, "response_sha256": sha256(response.content).hexdigest(),
           "inputs": body.get("inputs"), "meta": body.get("meta"), "rows": len(hourly),
           "first_rows": hourly[:2], "last_rows": hourly[-2:]}
(folder / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
print(json.dumps(summary, indent=2))
