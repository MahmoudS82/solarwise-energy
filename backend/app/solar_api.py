"""Solar Explorer endpoints. Provider access is Python-only and fixed-origin."""

from typing import Literal
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import Field

from .pv_assets import StrictModel
from .pvgis import FIRST_YEAR, LAST_YEAR, PVGISError, SolarComparison, SolarRequest
from .scenarios import ScenarioConflict, ScenarioNotFound


class Attach(StrictModel):
    scenario_id: str
    expected_revision: int = Field(ge=1)
    asset_id: Literal["ground_plant", "existing_rooftop", "added_rooftop"]
    production_id: str
    inverter_kw: float = Field(ge=0)


def make_solar_router(ready, store, service):
    router = APIRouter(prefix="/api/solar", tags=["Solar Explorer — modeled historical"])

    def call(function, *args):
        source, _ = ready()
        try:
            return function(*args, source)
        except PVGISError as exc:
            headers = {"Retry-After": exc.retry_after} if exc.retry_after else None
            raise HTTPException(exc.status, {"message": str(exc), "code": "pvgis_unavailable"}, headers=headers) from exc
        except PermissionError as exc:
            raise HTTPException(403, {"message": str(exc)}) from exc
        except ScenarioConflict as exc:
            raise HTTPException(409, {"message": str(exc)}) from exc
        except ScenarioNotFound as exc:
            raise HTTPException(404, {"message": "Scenario not found"}) from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(422, {"message": str(exc)}) from exc

    @router.get("/options")
    def options():
        return call(lambda source: {"api_version": "5.3", "dataset": "PVGIS-ERA5", "first_year": FIRST_YEAR,
                                   "last_year": LAST_YEAR, "building_year": source.hours[0].timestamp.year,
                                   "building_clock_utc_offset_hours": source.utc_offset_hours,
                                   "original_project_location": {"latitude": 13.74, "longitude": 100.53, "status": "approximate workbook site, unverified"}})

    @router.post("/fetch")
    def fetch(payload: SolarRequest):
        return call(service.fetch, payload)

    @router.post("/compare")
    def compare(payload: SolarComparison):
        return call(service.compare, payload)

    @router.get("/runs/{ident}")
    def inspect(ident: str, date: date | None = None):
        return call(lambda source: service.inspect(ident, date.isoformat() if date else None))

    @router.post("/runs/{ident}/save", status_code=201)
    def save(ident: str):
        return call(service.save, ident)

    @router.post("/attach")
    def attach(payload: Attach):
        def perform(source):
            item = store.get(payload.scenario_id, source)
            production = store.production(payload.production_id)
            meta = production["metadata"]
            if meta["kind"] != "pvgis_modeled_historical" or meta["source_sha256"] != source.sha256 or meta["period_start"] != source.hours[0].timestamp.isoformat() or meta["period_end"] != source.hours[-1].timestamp.isoformat():
                raise ValueError("Attachment requires saved PVGIS production covering the current building year")
            config = item["config"]
            if config["schema_version"] == 1:
                # Preserve effective legacy semantics when adding explicit asset fields.
                from .pv_assets import GroundAsset
                config.update(schema_version=2, ground=GroundAsset().model_dump(), building_export_limit_kw=None,
                              asset_enabled={"existing_rooftop": True, "added_rooftop": config["base_scenario"] in ("S1", "S2"), "battery": config["base_scenario"] in ("S2", "S3")})
            if config["schema_version"] == 2:
                config.update(schema_version=3, economics_mode="workbook_compatible", asset_sources={"existing_rooftop": None, "added_rooftop": None})
            link = {**meta["design"], "inverter_kw": payload.inverter_kw, "production_id": payload.production_id}
            if payload.asset_id == "ground_plant":
                g = config["ground"]
                if g.get("capacity_kwp") != link["capacity_kwp"]:
                    g["module_count"] = None  # Never infer/round physical module counts.
                g.update(link)
                # Enablement/layout/connection/costs remain explicit scenario decisions.
            else:
                sizing = config.get("rooftop_sizing", {}).get(payload.asset_id)
                if sizing and sizing["mode"] == "modules":
                    from .pv_sizing import panel_capacity_kwp
                    count, rating = sizing["module_count"], sizing["module_rating_wp"]
                    if count is None or rating is None or abs(panel_capacity_kwp(count, rating)-link["capacity_kwp"]) > 1e-8:
                        raise ValueError("PVGIS capacity must match the selected panel count/rating. Fetch matching production or explicitly select capacity mode first.")
                config["asset_sources"][payload.asset_id] = link
                if sizing and sizing["mode"] == "workbook_default":
                    # An explicit fetched-capacity attachment selects capacity sizing.
                    config["rooftop_sizing"][payload.asset_id] = {"mode": "capacity", "module_count": None, "module_rating_wp": None}
                key = "existing_kwp" if payload.asset_id == "existing_rooftop" else "added_kwp_override"
                config["inputs"]["pv"][key] = link["capacity_kwp"]
            return store.save(payload.scenario_id, item["name"], payload.expected_revision, config, source)
        return call(perform)

    return router
