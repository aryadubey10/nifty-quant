"""Permanent company IDs. ISINs and symbols both change; the `cid` never does."""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path


class CompanyIds:
    """A `cid` is the `current_symbol` in the first pinned snapshot files."""

    def __init__(self, isin_to_cid: dict[str, str], order: dict[str, list[str]]):
        self._cid = isin_to_cid
        self._isins = order

    @staticmethod
    def load(folder: Path | str = "vendor/pit-universe") -> "CompanyIds":
        folder = Path(folder)
        first_seen: dict[str, str] = {}
        to_cid: dict[str, str] = {}
        for name in ("NIFTY50", "NIFTY100", "NIFTY500"):
            with open(folder / f"{name}.csv", newline="") as f:
                for r in csv.DictReader(f):
                    if r["is_extra"] == "True" or not r["isin"]:
                        continue
                    to_cid.setdefault(r["isin"], r["current_symbol"])
                    first_seen[r["isin"]] = min(r["date"], first_seen.get(r["isin"], "9999"))
        order: dict[str, list[str]] = defaultdict(list)
        for isin in sorted(to_cid, key=lambda i: (first_seen[i], i)):
            order[to_cid[isin]].append(isin)
        return CompanyIds(to_cid, dict(order))

    def cid(self, isin: str) -> str:
        return self._cid[isin]

    def isins(self, cid: str) -> list[str]:
        """Oldest first."""
        return list(self._isins[cid])

    def all(self) -> list[str]:
        return sorted(self._isins)
