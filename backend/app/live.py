"""Isolated, synthetic telemetry adapter. No historical imports or hardware commands."""
from __future__ import annotations

import asyncio
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, model_validator


def utcnow():
    return datetime.now(timezone.utc)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Reading(StrictModel):
    value: StrictFloat | StrictInt | None = None
    unit: str
    quality: Literal["synthetic", "missing", "invalid"]

    @model_validator(mode="after")
    def valid_value(self):
        if (self.quality == "synthetic") != (self.value is not None):
            raise ValueError("Synthetic readings need a finite value; missing/invalid readings require null")
        return self


class Channel(StrictModel):
    active_power: Reading | None = None
    voltage: Reading | None = None
    current: Reading | None = None
    power_factor: Reading | None = None
    cumulative_energy: Reading | None = None
    reported_relay_state: Literal["on", "off", "unknown"] = "unknown"

    @model_validator(mode="after")
    def check_units(self):
        units = {"active_power": "W", "voltage": "V", "current": "A",
                 "power_factor": "1", "cumulative_energy": "Wh"}
        for name, unit in units.items():
            reading = getattr(self, name)
            if reading is not None:
                if reading.unit != unit:
                    raise ValueError(f"{name} requires {unit}; no implicit conversion")
                if reading.value is not None and (reading.value < 0 or (name == "power_factor" and reading.value > 1)):
                    raise ValueError(f"{name} outside supported aggregate consumption range")
        return self


class TelemetryPacket(StrictModel):
    schema_version: Literal[1]
    source_kind: Literal["demo"]
    device_id: Literal["demo-total"]
    session_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    sequence: StrictInt = Field(ge=0, le=9223372036854775807)
    measured_at: datetime
    measurement_quality: Literal["synthetic"]
    power_basis: Literal["instantaneous_sample"]
    channels: dict[Literal["aggregate"], Channel] = Field(min_length=1, max_length=1)

    @model_validator(mode="after")
    def aware_time(self):
        if self.measured_at.tzinfo is None or self.measured_at.utcoffset() is None:
            raise ValueError("measured_at must include a timezone")
        self.measured_at = self.measured_at.astimezone(timezone.utc)
        return self


class TelemetryConflict(ValueError):
    pass


def power(packet: dict | None):
    reading = (packet or {}).get("channels", {}).get("aggregate", {}).get("active_power")
    return reading["value"] if reading and reading["quality"] == "synthetic" else None


class DemoStore:
    """One explicit demo identity; bounded packets AND session summaries. Never scenario DB."""
    def __init__(self, path: Path, *, max_packets=3600, max_sessions=32,
                 retention_seconds=86400, max_gap_seconds=5, stale_seconds=5, disconnect_seconds=15):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.max_packets, self.max_sessions = max_packets, max_sessions
        self.retention_seconds, self.max_gap_seconds = retention_seconds, max_gap_seconds
        self.stale_seconds, self.disconnect_seconds = stale_seconds, disconnect_seconds
        if min(max_packets, max_sessions, retention_seconds, max_gap_seconds, stale_seconds) <= 0 or disconnect_seconds <= stale_seconds:
            raise ValueError("Invalid retention/freshness policy")
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS demo_sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL, created REAL NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS demo_packets (id INTEGER PRIMARY KEY, session TEXT NOT NULL, sequence INTEGER NOT NULL, received REAL NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, UNIQUE(session,sequence))")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def prune(self, db, now):
        db.execute("DELETE FROM demo_packets WHERE received < ?", (now.timestamp()-self.retention_seconds,))
        db.execute("DELETE FROM demo_packets WHERE id NOT IN (SELECT id FROM demo_packets ORDER BY id DESC LIMIT ?)", (self.max_packets,))
        db.execute("DELETE FROM demo_sessions WHERE id NOT IN (SELECT id FROM demo_sessions ORDER BY created DESC, rowid DESC LIMIT ?)", (self.max_sessions,))
        db.execute("DELETE FROM demo_packets WHERE session NOT IN (SELECT id FROM demo_sessions)")

    def interrupt(self, now=None):
        """Restart never resumes a producer; retain last readings and accumulated coverage."""
        now = now or utcnow()
        with self.lock, closing(self.connect()) as db, db:
            for row in db.execute("SELECT id,state FROM demo_sessions").fetchall():
                state = json.loads(row["state"])
                if state["running"]:
                    state.update(running=False, stop_reason="backend_restarted", stopped_at=now.isoformat())
                    db.execute("UPDATE demo_sessions SET state=? WHERE id=?", (json.dumps(state), row["id"]))
            self.prune(db, now)

    def begin(self, now=None, session_id=None):
        now = now or utcnow()
        with self.lock, closing(self.connect()) as db, db:
            rows = db.execute("SELECT state FROM demo_sessions").fetchall()
            if any(json.loads(r[0])["running"] for r in rows):
                raise TelemetryConflict("Demo already running; stop it before starting a new boot/session")
            state = dict(session_id=session_id or uuid4().hex, running=True, started_at=now.isoformat(),
                         stopped_at=None, stop_reason=None, last=None, last_digest=None, last_received_at=None,
                         covered_energy_wh=0., covered_seconds=0., uncovered_seconds=0., gaps=0,
                         accepted_packets=0, counter_first_wh=None, counter_last_wh=None, counter_samples=0,
                         counter_first_at=None)
            try:
                db.execute("INSERT INTO demo_sessions VALUES (?,?,?)", (state["session_id"], json.dumps(state), now.timestamp()))
            except sqlite3.IntegrityError as exc:
                raise TelemetryConflict("Session/boot identity already used") from exc
            self.prune(db, now)
        return state

    def stop(self, now=None, *, reason="explicit_stop"):
        now = now or utcnow()
        with self.lock, closing(self.connect()) as db, db:
            row = db.execute("SELECT id,state FROM demo_sessions ORDER BY created DESC,rowid DESC LIMIT 1").fetchone()
            if row:
                state = json.loads(row["state"])
                if state["running"]:
                    state.update(running=False, stopped_at=now.isoformat(), stop_reason=reason)
                    db.execute("UPDATE demo_sessions SET state=? WHERE id=?", (json.dumps(state), row["id"]))
            self.prune(db, now)

    def receive(self, packet: TelemetryPacket | dict, *, received_at=None):
        """Adapter boundary: server receipt time, validation, ordering, integration, persistence."""
        packet = TelemetryPacket.model_validate(packet)
        received = received_at or utcnow()
        payload = packet.model_dump(mode="json")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = sha256(encoded.encode()).hexdigest()
        with self.lock, closing(self.connect()) as db, db:
            row = db.execute("SELECT state FROM demo_sessions WHERE id=?", (packet.session_id,)).fetchone()
            if not row:
                raise TelemetryConflict("Unknown or expired boot/session; begin a deliberate demo session")
            state = json.loads(row[0])
            # Exact retries are idempotent, even after deliberate stop; never update freshness.
            prior = db.execute("SELECT digest FROM demo_packets WHERE session=? AND sequence=?", (packet.session_id, packet.sequence)).fetchone()
            if prior:
                if prior[0] == digest:
                    return {"status": "duplicate", "sequence": packet.sequence}
                raise TelemetryConflict("Conflicting duplicate sequence")
            if not state["running"]:
                raise TelemetryConflict("Session stopped; old boots cannot become active again")
            if abs((packet.measured_at-received).total_seconds()) > 30:
                raise TelemetryConflict("Demo clock differs from server receipt by more than 30 seconds")
            last = state["last"]
            if last and packet.sequence <= last["sequence"]:
                raise TelemetryConflict("Out-of-order or expired duplicate packet")
            if last and packet.measured_at <= datetime.fromisoformat(last["measured_at"]):
                raise TelemetryConflict("Measurement time must increase within a boot/session")
            if last and received < datetime.fromisoformat(state["last_received_at"]):
                raise TelemetryConflict("Server receipt clock moved backwards")
            channel = payload["channels"]["aggregate"]
            counter = channel.get("cumulative_energy")
            if counter and counter["quality"] == "synthetic":
                value = counter["value"]
                if state["counter_last_wh"] is not None and value < state["counter_last_wh"]:
                    raise TelemetryConflict("Cumulative counter reset needs a new boot/session")
                if state["counter_first_wh"] is None:
                    state.update(counter_first_wh=value, counter_first_at=payload["measured_at"])
                state.update(counter_last_wh=value, counter_samples=state["counter_samples"]+1)
            if last:
                dt = (packet.measured_at-datetime.fromisoformat(last["measured_at"])).total_seconds()
                p0, p1 = power(last), power(payload)
                continuous = dt <= self.max_gap_seconds and packet.sequence == last["sequence"]+1 and p0 is not None and p1 is not None
                if continuous:
                    state["covered_energy_wh"] += (p0+p1)/2 * dt/3600
                    state["covered_seconds"] += dt
                else:
                    state["uncovered_seconds"] += dt
                    state["gaps"] += 1
            state.update(last=payload, last_digest=digest, last_received_at=received.isoformat(), accepted_packets=state["accepted_packets"]+1)
            db.execute("INSERT INTO demo_packets(session,sequence,received,payload,digest) VALUES (?,?,?,?,?)", (packet.session_id, packet.sequence, received.timestamp(), encoded, digest))
            db.execute("UPDATE demo_sessions SET state=? WHERE id=?", (json.dumps(state, allow_nan=False), packet.session_id))
            self.prune(db, received)
        return {"status": "accepted", "sequence": packet.sequence}

    def snapshot(self, now=None):
        now = now or utcnow()
        with self.lock, closing(self.connect()) as db, db:
            self.prune(db, now)
            row = db.execute("SELECT state FROM demo_sessions ORDER BY created DESC,rowid DESC LIMIT 1").fetchone()
            state = json.loads(row[0]) if row else None
            recent = db.execute("SELECT payload,received FROM demo_packets WHERE session=? ORDER BY sequence DESC LIMIT 120", (state["session_id"] if state else "",)).fetchall()
        age = max(0., (now-datetime.fromisoformat(state["last"]["measured_at"])).total_seconds()) if state and state["last"] else None
        status = "disconnected"
        if state and state["running"]:
            waiting_age = (now-datetime.fromisoformat(state["started_at"])).total_seconds()
            status = ("waiting" if waiting_age <= self.disconnect_seconds else "disconnected") if age is None else "disconnected" if age > self.disconnect_seconds else "stale" if age > self.stale_seconds else "connected"
        points = []
        for row in reversed(recent):
            p = json.loads(row["payload"])
            last = points[-1] if points else None
            dt = (datetime.fromisoformat(p["measured_at"])-datetime.fromisoformat(last["measured_at"])).total_seconds() if last else None
            points.append(dict(measured_at=p["measured_at"], received_at=datetime.fromtimestamp(row["received"], timezone.utc).isoformat(),
                               sequence=p["sequence"], power_w=power(p),
                               connects_previous=bool(last and dt <= self.max_gap_seconds and p["sequence"] == last["sequence"]+1 and power(p) is not None and last["power_w"] is not None)))
        energy = None
        if state:
            energy = dict(covered_wh=state["covered_energy_wh"] if state["covered_seconds"] > 0 else None,
                          covered_seconds=state["covered_seconds"], uncovered_seconds=state["uncovered_seconds"], gaps=state["gaps"],
                          status="insufficient_samples" if state["covered_seconds"] == 0 else "partial_coverage" if state["gaps"] else "covered_segments_only",
                          reported_counter_delta_wh=state["counter_last_wh"]-state["counter_first_wh"] if state["counter_samples"] >= 2 else None,
                          counter_first_at=state["counter_first_at"])
        return dict(schema_version=1, source_kind="demo", device_id="demo-total", server_time=now.isoformat(),
                    connection_state=status, running=bool(state and state["running"]), measurement_age_seconds=age,
                    current_power_w=power(state["last"]) if state and status == "connected" else None,
                    session=state, energy=energy, recent=points,
                    policy=dict(stale_seconds=self.stale_seconds, disconnect_seconds=self.disconnect_seconds,
                                max_gap_seconds=self.max_gap_seconds, max_packets=self.max_packets,
                                max_sessions=self.max_sessions, retention_seconds=self.retention_seconds))


class DemoService:
    def __init__(self, store: DemoStore):
        self.store = store
        self.task = None
        self.lock = asyncio.Lock()
        self.failure = None

    async def start(self):
        async with self.lock:
            if self.task and not self.task.done():
                raise TelemetryConflict("Demo already running")
            state = self.store.begin()
            self.failure = None
            self.task = asyncio.create_task(self.produce(state["session_id"]))
            return self.store.snapshot()

    async def stop(self, *, reason="explicit_stop"):
        async with self.lock:
            if self.task:
                self.task.cancel()
                try:
                    await self.task
                except asyncio.CancelledError:
                    pass
                self.task = None
            self.store.stop(reason=reason)
            return self.store.snapshot()

    async def produce(self, session_id):
        sequence = 0
        try:
            while True:
                # Deliberately synthetic aggregate W only; no pretend V/I/PF/appliance sensors.
                packet = TelemetryPacket(schema_version=1, source_kind="demo", device_id="demo-total",
                    session_id=session_id, sequence=sequence, measured_at=utcnow(), measurement_quality="synthetic",
                    power_basis="instantaneous_sample", channels={"aggregate": Channel(active_power=Reading(
                        value=[100., 200., 300., 200.][sequence % 4], unit="W", quality="synthetic"))})
                self.store.receive(packet)
                sequence += 1
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            raise
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Demo producer stopped")
            self.failure = "Demo source failed; stop and start deliberately to retry."
            self.store.stop(reason="source_failure")


def make_live_router(service: DemoService):
    router = APIRouter(prefix="/api/live/demo", tags=["Synthetic demo telemetry only"])

    @router.get("/state")
    def state():
        return {**service.store.snapshot(), "source_error": service.failure}

    @router.post("/start")
    async def start():
        try:
            return await service.start()
        except TelemetryConflict as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.post("/stop")
    async def stop():
        return await service.stop()

    @router.get("/events")
    async def events(request: Request):
        async def stream():
            while not await request.is_disconnected():
                yield "event: telemetry\ndata: " + json.dumps({**service.store.snapshot(), "source_error": service.failure}, allow_nan=False) + "\n\n"
                await asyncio.sleep(1)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return router
