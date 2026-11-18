"""Versioned local custom scenarios; the protected baseline is never written."""

from dataclasses import asdict
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .calculations import run_model
from .workbook import Battery, Finance, ModelInputs, PVInputs, Tariff, validate_inputs
from .pv_assets import GroundAsset, RooftopSource, parse_production, hypothetical_production
from .pv_sizing import resolve_rooftop_sizing

ENGINE_VERSION = "custom-v3-pvgis-1"
BUILTINS = {"S0", "S1", "S2", "S3"}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def now():
    return datetime.now(timezone.utc).isoformat()


class ScenarioConflict(ValueError):
    pass


class ScenarioNotFound(KeyError):
    pass


def decode_inputs(raw):
    raw = dict(raw)
    groups = {name: cls(**raw.pop(name)) for name, cls in
              [("pv", PVInputs), ("tariff", Tariff), ("battery", Battery), ("finance", Finance)]}
    inputs = ModelInputs(**groups, **raw)
    validate_inputs(inputs)
    # Reject bool/string/NaN overrides in numeric dataclass fields.
    for group_name, group in groups.items():
        for name, value in vars(group).items():
            if value is None and name == "added_kwp_override":
                continue
            if name == "grid_charge":
                if type(value) is not bool:
                    raise ValueError("grid_charge must be boolean")
            elif type(value) not in (int, float):
                raise ValueError(f"{group_name}.{name} must be numeric")
    return inputs


def validate_config(config):
    common = {"schema_version", "base_scenario", "inputs"}
    if config.get("schema_version") == 1:
        if set(config) != common:
            raise ValueError("Unexpected version-1 snapshot fields")
    elif config.get("schema_version") in (2, 3):
        extra = {"economics_mode", "asset_sources"} if config["schema_version"] == 3 else set()
        if config["schema_version"] == 3 and "rooftop_sizing" in config:
            extra = extra | {"rooftop_sizing"}
        if set(config) != common | {"asset_enabled", "building_export_limit_kw", "ground"} | extra:
            raise ValueError("Unexpected snapshot fields")
        if config["schema_version"] == 3:
            if config["economics_mode"] not in ("corrected", "workbook_compatible"):
                raise ValueError("Explicit economics_mode must be corrected or workbook_compatible")
            links = config["asset_sources"]
            if set(links) != {"existing_rooftop", "added_rooftop"}:
                raise ValueError("Both independent rooftop source slots are required")
            config = {**config, "asset_sources": {k: RooftopSource.model_validate(v).model_dump() if v is not None else None for k, v in links.items()}}
        flags = config["asset_enabled"]
        if set(flags) != {"existing_rooftop", "added_rooftop", "battery"} or any(type(v) is not bool for v in flags.values()):
            raise ValueError("Each rooftop/battery enabled state must be boolean")
        limit = config["building_export_limit_kw"]
        if limit is not None and (type(limit) not in (int, float) or not 0 <= limit < float("inf")):
            raise ValueError("Building meter export limit must be nonnegative finite kW or the explicit legacy null")
        config = {**config, "ground": GroundAsset.model_validate(config["ground"]).model_dump()}
    else:
        raise ValueError("Supported scenario schema versions: 1, 2 and 3")
    if config["base_scenario"] not in BUILTINS:
        raise ValueError("Custom scenarios must originate from S0–S3")
    config = resolve_rooftop_sizing(config)
    decode_inputs(config["inputs"])
    return json.loads(encode(config))


def source_reference(source):
    return {"filename": source.path.name, "sha256": source.sha256,
            "timezone_basis": source.timezone_basis, "utc_offset_hours": source.utc_offset_hours,
            "load_reference": "Hourly_Load!A2:T8761", "existing_pv_reference": "PV_From_SheetFinal!B17:M40",
            "added_pv_reference": "PV_From_SheetFinal!B48:M71", "input_mapping": "backend/app/workbook.py:INPUT_MAP"}


def calculate_custom(source, config):
    if config["schema_version"] >= 2:
        raise ValueError("Version-2 simulation needs the metered asset engine")
    inputs = decode_inputs(config["inputs"])
    model = run_model(source, inputs)
    selected = model.scenarios[config["base_scenario"]]
    return {"mode": "custom_scenario", "engine_version": ENGINE_VERSION,
            "annual": {**selected.metrics, "payback": asdict(selected.payback), "irr": asdict(selected.irr)},
            "monthly": [asdict(m) for m in selected.months],
            "hours": [{**asdict(h), "timestamp": h.timestamp.isoformat()} for h in selected.hours],
            "source_sha256": source.sha256,
            "economics_mode": "workbook_compatible",
            "assumptions": ["Explicit workbook_compatible mode: year-25 valuation omission and unmatched terminal energy retained.", "Custom simulation based on workbook rules; hourly averages, not live measurements.",
                            "Workbook tariff, holiday simplification and terminal-energy/finance conventions retained."]}


class ScenarioStore:
    def __init__(self, path):
        self.path = Path(path).resolve()
        root = Path(__file__).resolve().parents[2]
        if any(self.path.is_relative_to(root / folder) for folder in ("data/raw", "reference")):
            raise ValueError("Scenario database cannot be inside immutable source folders")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS scenarios (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, revision INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS revisions (
                    scenario_id TEXT NOT NULL, revision INTEGER NOT NULL, config TEXT NOT NULL,
                    source TEXT NOT NULL, saved_at TEXT NOT NULL, PRIMARY KEY(scenario_id,revision));
                CREATE TABLE IF NOT EXISTS results (
                    scenario_id TEXT NOT NULL, revision INTEGER NOT NULL, engine TEXT NOT NULL,
                    source_sha TEXT NOT NULL, payload TEXT NOT NULL, calculated_at TEXT NOT NULL,
                    PRIMARY KEY(scenario_id,revision,engine));
                CREATE TABLE IF NOT EXISTS productions (
                    id TEXT PRIMARY KEY, metadata TEXT NOT NULL, values_json TEXT NOT NULL,
                    flags TEXT NOT NULL, original_csv TEXT, created_at TEXT NOT NULL);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self, name, base, source, preset_id=None):
        config = validate_config({"schema_version": 3, "base_scenario": base, "inputs": asdict(source.inputs),
                                  "economics_mode": "corrected", "asset_sources": {"existing_rooftop": None, "added_rooftop": None},
                                  "asset_enabled": {"existing_rooftop": True, "added_rooftop": base in ("S1", "S2"), "battery": base in ("S2", "S3")},
                                  "building_export_limit_kw": None, "ground": GroundAsset().model_dump()})
        reference = source_reference(source)
        if preset_id is not None:
            from .presets import definition, ground_defaults
            preset = definition(preset_id)
            if source.sha256 != preset["workbook_sha256"]:
                raise ValueError("S4 requires its audited workbook source")
            config["ground"] = ground_defaults()
            config = validate_config(config)
            reference["preset"] = preset
        ident = "custom-" + uuid4().hex
        with self.connection() as db:
            db.execute("INSERT INTO scenarios VALUES (?,?,1)", (ident, name))
            db.execute("INSERT INTO revisions VALUES (?,1,?,?,?)", (ident, encode(config), encode(reference), now()))
        return self.get(ident, source)

    def get(self, ident, source):
        if ident in BUILTINS:
            raise PermissionError("Built-in scenarios are read-only. Create a custom copy.")
        with self.connection() as db:
            row = db.execute("SELECT s.id,s.name,r.* FROM scenarios s JOIN revisions r ON r.scenario_id=s.id AND r.revision=s.revision WHERE s.id=?", (ident,)).fetchone()
            if not row:
                raise ScenarioNotFound(ident)
            last = db.execute("SELECT * FROM results WHERE scenario_id=? ORDER BY revision DESC, calculated_at DESC LIMIT 1", (ident,)).fetchone()
            history = db.execute("SELECT revision,saved_at FROM revisions WHERE scenario_id=? ORDER BY revision DESC", (ident,)).fetchall()
        reference = json.loads(row["source"])
        stale = not last or last["revision"] != row["revision"] or last["engine"] != ENGINE_VERSION or last["source_sha"] != source.sha256
        previous = json.loads(last["payload"]) if last else None
        return {"id": ident, "name": row["name"], "revision": row["revision"], "config": json.loads(row["config"]),
                "source": reference, "saved_at": row["saved_at"], "stale": stale,
                "source_mismatch": reference["sha256"] != source.sha256,
                "last_result": {"revision": last["revision"], "calculated_at": last["calculated_at"],
                                "summary": {k: v for k, v in previous.items() if k != "hours"}} if last else None,
                "history": [dict(h) for h in history]}

    def list(self, source):
        with self.connection() as db:
            rows = db.execute("SELECT s.*,r.source FROM scenarios s JOIN revisions r ON r.scenario_id=s.id AND r.revision=s.revision ORDER BY s.rowid DESC").fetchall()
            items = []
            for row in rows:
                last = db.execute("SELECT revision,engine,source_sha FROM results WHERE scenario_id=? ORDER BY revision DESC,calculated_at DESC LIMIT 1", (row["id"],)).fetchone()
                items.append({"id": row["id"], "name": row["name"], "revision": row["revision"],
                              "stale": not last or last["revision"] != row["revision"] or last["engine"] != ENGINE_VERSION or last["source_sha"] != source.sha256,
                              "source_mismatch": json.loads(row["source"])["sha256"] != source.sha256})
        return items

    def delete(self, ident, expected_revision):
        """Remove this custom scenario only; immutable shared sources/EMS archives survive."""
        if ident in BUILTINS:
            raise PermissionError("Built-in S0–S3 scenarios cannot be deleted")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT revision FROM scenarios WHERE id=?", (ident,)).fetchone()
            if not current:
                raise ScenarioNotFound(ident)
            if current[0] != expected_revision:
                raise ScenarioConflict("Scenario revision changed. Reopen it before deleting.")
            results = db.execute("DELETE FROM results WHERE scenario_id=?", (ident,)).rowcount
            revisions = db.execute("DELETE FROM revisions WHERE scenario_id=?", (ident,)).rowcount
            db.execute("DELETE FROM scenarios WHERE id=?", (ident,))
        return {"deleted": True, "id": ident, "deleted_revisions": revisions, "deleted_results": results}

    def save(self, ident, name, expected_revision, config, source):
        current = self.get(ident, source)
        config = validate_config(config)
        if config["schema_version"] < current["config"]["schema_version"]:
            raise ValueError("Scenario schemas cannot be downgraded; keep explicit source and economics assumptions")
        if config["base_scenario"] != current["config"]["base_scenario"]:
            raise ValueError("The originating built-in scenario is immutable; create a new custom copy")
        if current["source_mismatch"]:
            raise ScenarioConflict("Workbook source differs from the saved snapshot. Create a new copy against the new source.")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute("UPDATE scenarios SET name=?,revision=revision+1 WHERE id=? AND revision=?", (name, ident, expected_revision))
            if updated.rowcount != 1:
                raise ScenarioConflict("Scenario revision changed. Reopen it before saving.")
            db.execute("INSERT INTO revisions VALUES (?,?,?,?,?)", (ident, expected_revision+1, encode(config), encode(current["source"]), now()))
        return self.get(ident, source)

    def calculate(self, ident, expected_revision, source):
        item = self.get(ident, source)
        if item["revision"] != expected_revision or item["source_mismatch"]:
            raise ScenarioConflict("Saved revision/source changed; reopen the scenario before calculating.")
        config = validate_config(item["config"])
        if config["schema_version"] >= 2:
            from .metered import calculate_metered
            ground = GroundAsset.model_validate(config["ground"])
            production = self.production(ground.production_id) if ground.enabled and ground.production_id else None
            rooftops = {k: self.production(v["production_id"]) for k, v in config.get("asset_sources", {}).items() if v is not None and config["asset_enabled"][k]}
            if any(p["metadata"]["kind"] != "pvgis_modeled_historical" for p in rooftops.values()):
                raise ValueError("Rooftop source overrides currently require validated PVGIS production; other source kinds remain ground-import options")
            result = calculate_metered(source, config, production, rooftops)
        else:
            result = calculate_custom(source, config)
        try:
            unchanged = sha256(source.path.read_bytes()).hexdigest() == source.sha256
        except OSError:
            unchanged = False
        if not unchanged:
            raise ScenarioConflict("Workbook changed during calculation. Restart the backend and reopen the source before recalculating.")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT revision FROM scenarios WHERE id=?", (ident,)).fetchone()
            if not current or current[0] != expected_revision:
                raise ScenarioConflict("Inputs changed during calculation. Recalculate the latest saved revision.")
            db.execute("INSERT OR REPLACE INTO results VALUES (?,?,?,?,?,?)",
                       (ident, expected_revision, ENGINE_VERSION, source.sha256, encode(result), now()))
        return self.get(ident, source)

    def result(self, ident, source, selected_date=None):
        item = self.get(ident, source)
        if item["stale"]:
            raise ScenarioConflict("Results are stale or missing. Save and recalculate this scenario first.")
        with self.connection() as db:
            db.execute("BEGIN")  # Consistent identity/result read if another request edits/deletes.
            current = db.execute("SELECT revision FROM scenarios WHERE id=?", (ident,)).fetchone()
            if not current:
                raise ScenarioNotFound(ident)
            if current[0] != item["revision"]:
                raise ScenarioConflict("Scenario changed while reading results. Reopen the latest saved revision.")
            row = db.execute("SELECT payload FROM results WHERE scenario_id=? AND revision=? AND engine=?", (ident, item["revision"], ENGINE_VERSION)).fetchone()
            if not row:
                raise ScenarioConflict("Saved results changed or are missing. Reopen and recalculate this scenario.")
        result = json.loads(row[0])
        if selected_date:
            result["hours"] = [h for h in result["hours"] if h["timestamp"].startswith(selected_date.isoformat())]
        return {"scenario_id": ident, "revision": item["revision"], "snapshot_hash": sha256(encode(item["config"]).encode()).hexdigest(), **result}

    def store_production(self, metadata, values, flags, original_csv=None):
        digest = sha256(encode({"metadata": metadata, "values": values, "flags": flags}).encode()).hexdigest()
        ident = "pv-" + digest
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO productions VALUES (?,?,?,?,?,?)",
                       (ident, encode(metadata), encode(values), encode(flags), original_csv, now()))
        return {"id": ident, "metadata": metadata, "hour_count": len(values), "content_sha256": digest}

    def import_production(self, request, source):
        metadata, values, flags = parse_production(request, source)
        return self.store_production(metadata, values, flags, request.csv_text)

    def hypothetical(self, request, source):
        return self.store_production(*hypothetical_production(request, source))

    def production(self, ident):
        with self.connection() as db:
            row = db.execute("SELECT * FROM productions WHERE id=?", (ident,)).fetchone()
        if not row:
            raise ValueError("Production source not found. Import or explicitly generate a ground profile first.")
        record = {"id": ident, "metadata": json.loads(row["metadata"]), "values": json.loads(row["values_json"]), "flags": json.loads(row["flags"])}
        content = {k: record[k] for k in ("metadata", "values", "flags")}
        if ident != "pv-" + sha256(encode(content).encode()).hexdigest():
            raise ValueError("Stored production content changed or is corrupt; import a new validated source")
        if row["original_csv"] is not None and sha256(row["original_csv"].encode()).hexdigest() != record["metadata"]["csv_sha256"]:
            raise ValueError("Stored original CSV no longer matches its source hash")
        return record

    def list_productions(self, source):
        with self.connection() as db:
            rows = db.execute("SELECT id,metadata FROM productions ORDER BY created_at DESC").fetchall()
        return [{"id": r["id"], "metadata": json.loads(r["metadata"])} for r in rows if json.loads(r["metadata"])["source_sha256"] == source.sha256]
