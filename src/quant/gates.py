"""Which gates have passed. `research/gates.json` is the only place this is recorded."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import HORIZONS
from .files import write_json

GATES = ("A", "B1", "B2", "C")
STATUSES = ("not run", "passed", "failed")


def load_gates(path: Path | str = "research/gates.json") -> dict:
    empty = {"gates": {g: {"status": "not run", "date": None, "note": ""} for g in GATES},
             "horizons": {h: "untested" for h in HORIZONS}}
    path = Path(path)
    return json.loads(path.read_text()) if path.exists() else empty


def set_gate(gate: str, status: str, note: str, today: date, path: Path | str = "research/gates.json") -> None:
    if gate not in GATES or status not in STATUSES:
        raise ValueError(f"gate must be one of {GATES} and status one of {STATUSES}")
    if not note:
        raise ValueError("say what the evidence is with --note")
    doc = load_gates(path)
    doc["gates"][gate] = {"status": status, "date": today.isoformat(), "note": note}
    write_json(Path(path), doc)


def passed(doc: dict, *gates: str) -> bool:
    return all(doc["gates"][g]["status"] == "passed" for g in gates)
