"""Splits and bonuses found while downloading. You confirm them; the ledgers then use them."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

COLUMNS = ["cid", "date", "ratio", "status"]


@dataclass(frozen=True)
class Action:
    cid: str
    day: date
    ratio: float        # new shares for each old share
    confirmed: bool

    @property
    def key(self) -> str:
        return f"{self.cid}:{self.day}"


def load_actions(path: Path | str) -> list[Action]:
    if not Path(path).exists():
        return []
    with open(path, newline="") as f:
        return [Action(r["cid"], date.fromisoformat(r["date"]), float(r["ratio"]), r["status"] == "confirmed")
                for r in csv.DictReader(f)]


def log_action(path: Path | str, cid: str, seen: date, ratio: float) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(COLUMNS)
        w.writerow([cid, seen.isoformat(), f"{ratio:.6g}", "unconfirmed"])


def confirm(path: Path | str, cid: str) -> int:
    """Mark a company's actions as checked by you. Returns how many changed."""
    path, rows, changed = Path(path), [], 0
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["cid"] == cid and r["status"] != "confirmed":
                r["status"], changed = "confirmed", changed + 1
            rows.append(r)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return changed
