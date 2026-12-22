"""Writing files so that a crash never leaves half of one."""
from __future__ import annotations

import json
from pathlib import Path


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)
    return path


def write_json(path: Path, doc: object) -> Path:
    return write_text(path, json.dumps(doc, indent=2, sort_keys=False, ensure_ascii=False) + "\n")
