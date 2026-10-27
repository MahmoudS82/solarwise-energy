"""SYNTHETIC deterministic PVGIS-shaped fixture, never a provider observation.

UTC four-hour sawtooth P and alternating Int flags exercise overlap integrals.
Metadata shape follows the inspected real response; values are invented TEST
INPUTS, not measured irradiance, PVGIS estimates, or application fallback data.
"""
from datetime import datetime, timedelta


def fixture(params):
    first, last = int(params["startyear"]), int(params["endyear"])
    start, end = datetime(first, 1, 1), datetime(last+1, 1, 1)
    rows = []
    for i in range(int((end-start).total_seconds()/3600)):
        center = start+timedelta(hours=i, minutes=30)
        rows.append({"time": center.strftime("%Y%m%d:%H%M"),
                     "P": float(params["peakpower"])*1000*(center.hour % 4)/4,
                     "Int": i % 2})
    return {"fixture": "SYNTHETIC TEST ONLY — four-hour sawtooth, not real PVGIS production",
            "inputs": {"location": {"latitude": float(params["lat"]), "longitude": float(params["lon"])},
                       "meteo_data": {"radiation_db": "PVGIS-ERA5", "year_min": first, "year_max": last},
                       "pv_module": {"peak_power": float(params["peakpower"]), "system_loss": float(params["loss"])},
                       "mounting_system": {"fixed": {"slope": {"value": float(params["angle"])},
                                                      "azimuth": {"value": float(params["aspect"])},
                                                      "type": "free-standing" if params["mountingplace"] == "free" else "building-integrated"}}},
            "meta": {"outputs": {"hourly": {"timestamp": "hourly averages", "variables": {"P": {"units": "W"}}}}},
            "outputs": {"hourly": rows}}
