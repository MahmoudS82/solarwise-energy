"""Stage audited, read-only inputs inside the Python service build boundary."""

from hashlib import sha256
import json
from pathlib import Path
import shutil

BACKEND = Path(__file__).resolve().parents[1]
WORKBOOK = "Chamchuri5_Solar_Strategy_v5_final.xlsx"


def prepare(backend=BACKEND):
    backend = Path(backend)
    preset_dir = backend / "app" / "presets"
    preset = json.loads((preset_dir / "S4.json").read_text(encoding="utf-8"))
    original = backend.parent / "data" / "raw" / WORKBOOK
    if sha256(original.read_bytes()).hexdigest() != preset["workbook_sha256"]:
        raise ValueError("Workbook hash differs from the audited S4 source; deployment stopped")
    table = preset_dir / preset["production_table"]
    if sha256(table.read_bytes()).hexdigest() != preset["table_sha256"]:
        raise ValueError("S4 table hash differs from its versioned manifest")
    destination = backend / "source-data"
    destination.mkdir(exist_ok=True)
    packaged = destination / WORKBOOK
    shutil.copyfile(original, packaged)
    if sha256(packaged.read_bytes()).hexdigest() != preset["workbook_sha256"]:
        raise ValueError("Packaged workbook integrity check failed")
    inventory = {"workbook": {"file": WORKBOOK, "sha256": preset["workbook_sha256"]},
                 "preset": {"id": "S4", "table_sha256": preset["table_sha256"]}}
    (destination / "manifest.json").write_text(json.dumps(inventory, indent=2)+"\n", encoding="utf-8")
    return inventory


if __name__ == "__main__":
    print(json.dumps(prepare(), indent=2))
