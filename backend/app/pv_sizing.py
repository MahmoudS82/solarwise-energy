"""Explicit custom DC sizing. No changes to protected workbook panel rounding."""
from copy import deepcopy
from decimal import Decimal
from math import isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def panel_capacity_kwp(count: int, rating_wp: float) -> float:
    capacity = float(Decimal(str(count)) * Decimal(str(rating_wp)) / Decimal(1000))
    if not isfinite(capacity) or capacity <= 0:
        raise ValueError("Panel count × rating must produce finite positive DC capacity")
    return capacity


class RooftopSizing(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["capacity", "modules", "workbook_default"]
    module_count: int | None = Field(None, gt=0, strict=True)
    module_rating_wp: float | None = Field(None, gt=0, strict=True)


def resolve_rooftop_sizing(config: dict, *, require_complete=False) -> dict:
    if "rooftop_sizing" not in config:
        return config  # Existing snapshots retain their exact meaning.
    config = deepcopy(config)
    sizing = config["rooftop_sizing"]
    if not isinstance(sizing, dict) or set(sizing) != {"existing_rooftop", "added_rooftop"}:
        raise ValueError("rooftop_sizing requires independent existing and added rooftop choices")
    for asset, raw in sizing.items():
        spec = RooftopSizing.model_validate(raw)
        pv = config["inputs"]["pv"]
        enabled = config["asset_enabled"][asset]
        if spec.mode == "workbook_default" and asset != "added_rooftop":
            raise ValueError("Area-based sizing applies only to the added rooftop")
        if spec.mode != "modules" and (spec.module_count is not None or spec.module_rating_wp is not None):
            raise ValueError("Capacity/area modes do not declare a physical panel count; clear panel metadata explicitly")
        if spec.mode == "workbook_default":
            pv["added_kwp_override"] = None
        if spec.mode == "capacity" and asset == "added_rooftop" and pv.get("added_kwp_override") is None and require_complete and enabled:
            raise ValueError("Enter an explicit added-rooftop capacity or select area-based sizing")
        if spec.mode == "modules":
            if spec.module_count is None or spec.module_rating_wp is None:
                if require_complete and enabled:
                    raise ValueError(f"{asset}: enter panel count and per-panel rating before recalculation")
            else:
                capacity = panel_capacity_kwp(spec.module_count, spec.module_rating_wp)
                pv["existing_kwp" if asset == "existing_rooftop" else "added_kwp_override"] = capacity
                if asset == "added_rooftop":
                    pv["module_kw"] = spec.module_rating_wp / 1000
                    if require_complete and enabled:
                        if pv["usable_m2"] > pv["roof_m2"] + 1e-6:
                            raise ValueError("Added usable rooftop area exceeds declared roof area")
                        if spec.module_count * pv["module_m2"] > pv["usable_m2"] + 1e-6:
                            raise ValueError("Added panel surface area exceeds its explicit usable rooftop budget; change count or area explicitly")
        sizing[asset] = spec.model_dump()
    return config
