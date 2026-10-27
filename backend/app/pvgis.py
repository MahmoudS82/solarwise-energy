"""Pinned PVGIS 5.3 ERA5 historical model, immutable cache and explicit alignment.

Only ERA5 is accepted: its HH:30 UTC records represent hourly averages centred
on the timestamp. Satellite instantaneous irradiance needs a different contract.
"""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import fsum, isfinite
from threading import Lock
from typing import Literal

import httpx
from pydantic import Field

from .pv_assets import StrictModel
from .scenarios import encode, now

ENDPOINT = "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc"
ADAPTER_VERSION = "pvgis-5.3-era5-overlap-v1"
FIRST_YEAR, LAST_YEAR = 2005, 2023


class SolarSite(StrictModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    utc_offset_hours: float = Field(7.0, ge=-12, le=14)


class SolarDesign(StrictModel):
    capacity_kwp: float = Field(100.0, gt=0, le=1_000_000)
    tilt_deg: float = Field(15.0, ge=0, le=90)
    azimuth_deg: float = Field(180.0, ge=0, lt=360)
    loss_percent: float = Field(14.0, ge=0, lt=100)
    mountingplace: Literal["free", "building"] = "free"
    inverter_kw: float = Field(100.0, ge=0, le=1_000_000)
    year: int = Field(2019, ge=FIRST_YEAR, le=LAST_YEAR, strict=True)


class SolarRequest(StrictModel):
    site: SolarSite
    design: SolarDesign


class SolarComparison(StrictModel):
    site_a: SolarSite
    site_b: SolarSite
    design: SolarDesign


class PVGISError(Exception):
    def __init__(self, message, status=502, retry_after=None):
        super().__init__(message)
        self.status, self.retry_after = status, retry_after


def aspect(azimuth):
    return azimuth - 180  # north=-180, east=-90, south=0, west=90


def target_period(year, offset):
    zone = timezone(timedelta(hours=offset))
    start, end = datetime(year, 1, 1, tzinfo=zone), datetime(year+1, 1, 1, tzinfo=zone)
    return [start + timedelta(hours=i) for i in range(int((end-start).total_seconds()/3600))], end


def provider_params(request, offset):
    targets, end = target_period(request.design.year, offset)
    first = targets[0].astimezone(timezone.utc).year
    last = (end.astimezone(timezone.utc) - timedelta(microseconds=1)).year
    if first < FIRST_YEAR or last > LAST_YEAR:
        raise ValueError("Requested building-clock year needs boundary data outside ERA5 2005–2023 coverage")
    d, s = request.design, request.site
    return dict(lat=s.latitude, lon=s.longitude, startyear=first, endyear=last,
                raddatabase="PVGIS-ERA5", pvcalculation=1, peakpower=d.capacity_kwp,
                pvtechchoice="crystSi", mountingplace=d.mountingplace, loss=d.loss_percent,
                trackingtype=0, angle=d.tilt_deg, aspect=aspect(d.azimuth_deg),
                usehorizon=1, components=0, optimalinclination=0, optimalangles=0, outputformat="json")


def align_response(payload, request, targets):
    """Overlap integrals; no filling, nearest-neighbour shifting or extrapolation."""
    try:
        meta = payload["meta"]["outputs"]["hourly"]
        if meta["variables"]["P"]["units"] != "W" or "hourly averages" not in meta["timestamp"].lower():
            raise ValueError("Provider P must be W and explicitly hourly averages")
        if payload["inputs"]["meteo_data"]["radiation_db"] != "PVGIS-ERA5":
            raise ValueError("Unexpected radiation dataset; no fallback is allowed")
        hourly = payload["outputs"]["hourly"]
        starts, values, flags = [], [], []
        for row in hourly:
            center = datetime.strptime(row["time"], "%Y%m%d:%H%M").replace(tzinfo=timezone.utc)
            if center.minute != 30:
                raise ValueError("ERA5 timestamp must be centred at HH:30 UTC")
            start = center-timedelta(minutes=30)
            if starts and start-starts[-1] != timedelta(hours=1):
                raise ValueError("Provider timestamps have gaps, duplicates or ordering changes")
            p = row["P"]
            if type(p) not in (int, float) or not isfinite(p) or p < 0 or row["Int"] not in (0, 1):
                raise ValueError("Invalid modeled power or radiation-reconstruction quality flag")
            starts.append(start)
            values.append(p/1000)  # modeled system W -> kW, losses already included
            flags.append(row["Int"])
        if not starts:
            raise ValueError("Provider returned no production records")
    except (KeyError, TypeError) as exc:
        raise ValueError("PVGIS response is missing the documented production/time contract") from exc
    result, quality, used = [], [], set()
    energy_in_window = []
    index = 0
    for target in targets:
        left = target.astimezone(timezone.utc)
        right = left+timedelta(hours=1)
        while index < len(starts) and starts[index]+timedelta(hours=1) <= left:
            index += 1
        k, coverage, contributions, reconstruction = index, 0., [], set()
        while k < len(starts) and starts[k] < right:
            seconds = max(0., (min(right, starts[k]+timedelta(hours=1))-max(left, starts[k])).total_seconds())
            if seconds:
                coverage += seconds
                contributions.append(values[k]*seconds/3600)
                reconstruction.add(str(flags[k]))
                used.add(k)
            k += 1
        if abs(coverage-3600) > 1e-6:
            raise ValueError(f"Insufficient boundary coverage at {target.isoformat()}; gaps are never filled")
        energy = fsum(contributions)
        energy_in_window.append(energy)
        result.append(energy/request.design.capacity_kwp)
        quality.append("pvgis_modeled;Int="+"+".join(sorted(reconstruction)))
    normalized_energy = fsum(result)*request.design.capacity_kwp
    alignment = {"method": "integrate overlaps of ERA5 timestamp-centred one-hour bins onto building-clock intervals",
                 "provider_timestamp_basis": "UTC HH:30, hourly average centred on timestamp",
                 "target_timestamp_basis": "explicit-offset interval start, one-hour average",
                 "provider_records": len(starts), "contributing_records": len(used),
                 "outside_window_records": len(starts)-len(used),
                 "boundary_policy": "UTC calendar years requested in full; only documented target window integrated",
                 "selected_window_input_energy_kwh": fsum(energy_in_window),
                 "aligned_energy_kwh": normalized_energy,
                 "energy_residual_kwh": normalized_energy-fsum(energy_in_window),
                 "all_returned_utc_years_energy_kwh": fsum(values),
                 "coverage_seconds_each_interval": 3600}
    return result, quality, alignment


class SolarService:
    def __init__(self, store, client=None):
        self.store, self.client = store, client
        self.lock = Lock()
        with store.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS solar_raw (
                    id TEXT PRIMARY KEY, request TEXT NOT NULL, body BLOB NOT NULL,
                    response_sha TEXT NOT NULL, retrieved_at TEXT NOT NULL, url TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS solar_runs (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            """)

    def fetch(self, request, source):
        params = provider_params(request, source.utc_offset_hours)
        key = sha256(encode({"endpoint": ENDPOINT, "params": params}).encode()).hexdigest()
        with self.lock:  # one in-flight request; repeated identical calls share immutable response
            with self.store.connection() as db:
                cached = db.execute("SELECT * FROM solar_raw WHERE id=?", (key,)).fetchone()
            hit = cached is not None
            if cached:
                raw, retrieved, url, digest = bytes(cached["body"]), cached["retrieved_at"], cached["url"], cached["response_sha"]
                if sha256(raw).hexdigest() != digest:
                    raise PVGISError("Cached PVGIS response failed its integrity hash")
            else:
                try:
                    if self.client is not None:
                        response = self.client.get(ENDPOINT, params=params)
                    else:
                        with httpx.Client(timeout=httpx.Timeout(60, connect=10)) as client:
                            response = client.get(ENDPOINT, params=params)
                except httpx.TimeoutException as exc:
                    raise PVGISError("PVGIS timed out; retry explicitly. No alternate production was substituted.", 504) from exc
                except httpx.RequestError as exc:
                    raise PVGISError("PVGIS network unavailable; no alternate production was substituted.", 503) from exc
                if response.status_code != 200:
                    status = response.status_code
                    message = ("PVGIS rate limit or temporary overload; retry later" if status in (429, 529) else
                               "PVGIS rejected the request or location is outside coverage" if status in (400, 404, 422) else
                               "PVGIS service unavailable")
                    raise PVGISError(message, 429 if status in (429, 529) else 422 if status in (400, 404, 422) else 502,
                                     response.headers.get("Retry-After"))
                raw, retrieved, url = response.content, now(), str(response.url)
                digest = sha256(raw).hexdigest()
            try:
                payload = json.loads(raw)
                targets, end = target_period(request.design.year, source.utc_offset_hours)
                values, flags, alignment = align_response(payload, request, targets)
                self.verify_echo(payload, params)
            except (ValueError, KeyError, TypeError) as exc:
                raise PVGISError(f"Unsupported or invalid PVGIS response: {exc}") from exc
            if not hit:
                with self.store.connection() as db:
                    db.execute("INSERT INTO solar_raw VALUES (?,?,?,?,?,?)", (key, encode(params), raw, digest, retrieved, url))
        design = {**request.site.model_dump(), **request.design.model_dump(exclude={"year", "inverter_kw"})}
        metadata = {"name": f"PVGIS ERA5 {request.design.year} {request.site.latitude}, {request.site.longitude}",
                    "kind": "pvgis_modeled_historical", "declaration": "modeled_historical",
                    "reference": url, "design": design, "units": "kW_per_kWp",
                    "power_stage": "ac_before_inverter_limit", "losses_included": True,
                    "power_stage_basis": "loss-adjusted PVGIS system output, before this application's explicit inverter cap; not raw DC",
                    "source_sha256": source.sha256, "period_start": targets[0].isoformat(),
                    "period_end": targets[-1].isoformat(), "period_end_exclusive": end.isoformat(),
                    "interval_hours": 1, "year": request.design.year,
                    "building_clock_utc_offset_hours": source.utc_offset_hours,
                    "building_source_year": source.hours[0].timestamp.year,
                    "provider": "European Commission JRC PVGIS", "api_version": "5.3",
                    "adapter_version": ADAPTER_VERSION, "dataset": "PVGIS-ERA5",
                    "request_parameters": params, "raw_response_id": key, "response_sha256": digest,
                    "retrieved_at": retrieved, "provider_inputs": payload["inputs"], "provider_meta": payload["meta"],
                    "alignment": alignment, "quality_flag_basis": "Int: 1 radiation reconstructed by provider; P remains modeled",
                    "limitations": ["Historical modeled production; neither measurements nor a forecast.",
                                    "PVGIS system loss is already included. No second loss factor is applied.",
                                    "Configured inverter AC rating is not a PVGIS seriescalc parameter. Local hourly-average cap is applied once; subhourly clipping and detailed inverter efficiency are unresolved.",
                                    "The aggregate loss input must exclude the additional configured cap loss. Provider implicit losses cannot be disaggregated; local clipping is an additional cap estimate, not recovered source clipping.",
                                    "Building-clock year is retained at every location. Site offset is a fixed user assumption, not a timezone/DST lookup.",
                                    "Different-location PV with historical building load is a counterfactual scenario; building and tariff remain unchanged."]}
        run = {"request": request.model_dump(), "metadata": metadata, "values": values, "flags": flags}
        ident = "solar-"+sha256(encode(run).encode()).hexdigest()
        with self.store.connection() as db:
            db.execute("INSERT OR IGNORE INTO solar_runs VALUES (?,?)", (ident, encode(run)))
        return {**self.inspect(ident), "cache_hit": hit}

    @staticmethod
    def verify_echo(payload, params):
        inputs = payload["inputs"]
        checks = [(inputs["location"]["latitude"], params["lat"]), (inputs["location"]["longitude"], params["lon"]),
                  (inputs["pv_module"]["peak_power"], params["peakpower"]), (inputs["pv_module"]["system_loss"], params["loss"]),
                  (inputs["mounting_system"]["fixed"]["slope"]["value"], params["angle"]),
                  (inputs["mounting_system"]["fixed"]["azimuth"]["value"], params["aspect"])]
        if any(not isfinite(float(a)) or abs(float(a)-float(b)) > 1e-6 for a, b in checks):
            raise ValueError("Provider design echo differs from requested design")
        weather = inputs["meteo_data"]
        if weather["year_min"] != params["startyear"] or weather["year_max"] != params["endyear"]:
            raise ValueError("Provider period echo differs from requested boundary years")
        expected_mount = "free-standing" if params["mountingplace"] == "free" else "building-integrated"
        if inputs["mounting_system"]["fixed"]["type"] != expected_mount:
            raise ValueError("Provider mounting echo differs from request")

    def load(self, ident):
        with self.store.connection() as db:
            row = db.execute("SELECT payload FROM solar_runs WHERE id=?", (ident,)).fetchone()
        if not row:
            raise ValueError("Solar run not found")
        run = json.loads(row[0])
        if ident != "solar-"+sha256(encode(run).encode()).hexdigest():
            raise ValueError("Stored solar analysis failed its integrity hash")
        return run

    def inspect(self, ident, selected_date=None):
        run = self.load(ident)
        request = SolarRequest.model_validate(run["request"])
        times, _ = target_period(request.design.year, run["metadata"]["building_clock_utc_offset_hours"])
        before = [v*request.design.capacity_kwp for v in run["values"]]
        after = [min(v, request.design.inverter_kw) for v in before]
        day = selected_date or f"{request.design.year}-04-29"
        rows = [{"timestamp": t.isoformat(), "modeled_kw": b, "available_kw": a, "quality_flag": f}
                for t, b, a, f in zip(times, before, after, run["flags"], strict=True) if t.date().isoformat() == day]
        return {"id": ident, "request": run["request"], "metadata": run["metadata"],
                "annual": {"modeled_kwh": fsum(before), "available_kwh": fsum(after),
                           "yield_kwh_per_kwp": fsum(after)/request.design.capacity_kwp,
                           "inverter_clipping_kwh": fsum(b-a for b, a in zip(before, after, strict=True))},
                "monthly": [{"month": m, "available_kwh": fsum(v for t, v in zip(times, after, strict=True) if t.month == m)} for m in range(1, 13)],
                "date": day, "hours": rows, "attachable_to_building_year": request.design.year == run["metadata"].get("building_source_year")}

    def save(self, ident, source):
        run = self.load(ident)
        if run["metadata"]["source_sha256"] != source.sha256 or run["metadata"]["period_start"] != source.hours[0].timestamp.isoformat() or run["metadata"]["period_end"] != source.hours[-1].timestamp.isoformat():
            raise ValueError("Only a complete source-year run aligned to the current workbook can be saved for attachment; weather years are never remapped")
        return self.store.store_production(run["metadata"], run["values"], run["flags"])

    def compare(self, request, source):
        a = self.fetch(SolarRequest(site=request.site_a, design=request.design), source)
        b = self.fetch(SolarRequest(site=request.site_b, design=request.design), source)
        return {"a": a, "b": b, "shared_design": request.design.model_dump(),
                "comparison_basis": "identical fixed design and building-clock period; location only, no optimization"}
