"""Custom scenario API, isolated from built-in overview routes."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .scenarios import ScenarioConflict, ScenarioNotFound, ScenarioStore
from .pv_assets import ProductionImport, HypotheticalProduction
from .presets import PresetProductionConfirmation, catalog, production_input


class CreateScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    base_scenario: Literal["S0", "S1", "S2", "S3"]
    preset_id: Literal["S4"] | None = None


class SaveScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    expected_revision: int = Field(ge=1)
    config: dict


class CalculateScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)


class DeleteScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1, strict=True)


def make_router(ready, store: ScenarioStore):
    router = APIRouter(prefix="/api/scenarios", tags=["Custom simulations"])

    def call(function, *args):
        source, _ = ready()
        try:
            return function(*args, source)
        except PermissionError as exc:
            raise HTTPException(403, {"message": str(exc)}) from exc
        except ScenarioNotFound as exc:
            raise HTTPException(404, {"message": "Scenario not found"}) from exc
        except ScenarioConflict as exc:
            raise HTTPException(409, {"message": str(exc)}) from exc
        except (TypeError, ValueError, ArithmeticError, KeyError) as exc:
            raise HTTPException(422, {"message": str(exc)}) from exc

    @router.get("")
    def listing():
        return call(store.list)

    @router.post("", status_code=201)
    def create(payload: CreateScenario):
        if not payload.name.strip():
            raise HTTPException(422, {"message": "Scenario name cannot be blank"})
        return call(lambda n, b, s: store.create(n, b, s, preset_id=payload.preset_id), payload.name.strip(), payload.base_scenario)

    @router.get("/templates")
    def templates():
        return catalog()

    @router.post("/production/presets/S4", status_code=201)
    def preset_production(payload: PresetProductionConfirmation):
        def attach(source):
            metadata, values, flags, csv_text = production_input(payload, source)
            return store.store_production(metadata, values, flags, csv_text)
        return call(attach)

    @router.get("/{ident}")
    def detail(ident: str):
        return call(store.get, ident)

    @router.put("/{ident}")
    def save(ident: str, payload: SaveScenario):
        if not payload.name.strip():
            raise HTTPException(422, {"message": "Scenario name cannot be blank"})
        return call(store.save, ident, payload.name.strip(), payload.expected_revision, payload.config)

    @router.delete("/{ident}")
    def delete(ident: str, payload: DeleteScenario):
        # Deletion is independent of source availability and never recalculates.
        try:
            return store.delete(ident, payload.expected_revision)
        except PermissionError as exc:
            raise HTTPException(403, {"message": str(exc)}) from exc
        except ScenarioNotFound as exc:
            raise HTTPException(404, {"message": "Scenario not found"}) from exc
        except ScenarioConflict as exc:
            raise HTTPException(409, {"message": str(exc)}) from exc

    @router.post("/{ident}/calculate")
    def calculate(ident: str, payload: CalculateScenario):
        return call(store.calculate, ident, payload.expected_revision)

    @router.get("/{ident}/results")
    def results(ident: str, request: Request, date: date | None = None):
        if request.app.state.runtime.serverless and date is None:
            raise HTTPException(422, {"code": "profile_date_required", "message": "On Vercel, request one day's hourly results with ?date=YYYY-MM-DD to stay within function response limits. Monthly and annual summaries remain included. Full-year results remain stored; no intervals are discarded."})
        return call(lambda i, s: store.result(i, s, date), ident)

    @router.get("/production/sources")
    def production_sources():
        return call(store.list_productions)

    @router.post("/production/import", status_code=201)
    def import_production(payload: ProductionImport):
        return call(store.import_production, payload)

    @router.post("/production/hypothetical", status_code=201)
    def hypothetical(payload: HypotheticalProduction):
        return call(store.hypothetical, payload)

    return router
