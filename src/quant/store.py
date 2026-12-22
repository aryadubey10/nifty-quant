"""Daily bars on disk, one Parquet file per company, and `Market`, the aligned tables in memory."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import ETF

COLUMNS = ["date", "open", "high", "low", "close", "volume"]


class Store:
    def __init__(self, root: Path | str = "data/bars"):
        self.root = Path(root)

    def _path(self, cid: str) -> Path:
        return self.root / f"{cid}.parquet"

    def has(self, cid: str) -> bool:
        return self._path(cid).exists()

    def replace(self, cid: str, bars: pd.DataFrame) -> None:
        frame = bars[COLUMNS].copy()
        frame["date"] = pd.to_datetime(frame["date"]).dt.date
        frame = frame.drop_duplicates("date", keep="last").sort_values("date")
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self._path(cid).with_suffix(".tmp")
        frame.to_parquet(tmp, index=False)
        tmp.replace(self._path(cid))

    def upsert(self, cid: str, bars: pd.DataFrame) -> None:
        if self.has(cid):
            bars = pd.concat([self.bars(cid), bars[COLUMNS]], ignore_index=True)
        self.replace(cid, bars)

    def bars(self, cid: str, start: date = date.min, end: date = date.max) -> pd.DataFrame:
        frame = pd.read_parquet(self._path(cid))
        return frame[(frame["date"] >= start) & (frame["date"] <= end)].reset_index(drop=True)


def rewritten(old: pd.DataFrame, new: pd.DataFrame) -> float | None:
    """How much the source changed closes we already had: old / new, or None if it did not."""
    both = old[["date", "close"]].merge(new[["date", "close"]], on="date", suffixes=("_old", "_new"))
    if both.empty:
        return None
    ratio = float((both["close_old"] / both["close_new"]).median())
    return None if abs(ratio - 1) <= 0.0005 else ratio


class Market:
    """Dates x companies tables, on the days NIFTYBEES traded. A day without a bar stays empty."""

    def __init__(self, days: Sequence[date], frames: dict[str, pd.DataFrame]):
        self.days = list(days)
        self.cids = sorted(frames)
        self.col = {c: j for j, c in enumerate(self.cids)}
        self.row = {d: i for i, d in enumerate(self.days)}
        shape = (len(self.days), len(self.cids))
        self.O, self.H, self.L, self.C, self.V = (np.full(shape, np.nan) for _ in range(5))
        for cid, frame in frames.items():
            rows = frame["date"].map(self.row)
            keep = rows.notna().to_numpy()
            idx = rows[keep].astype(int).to_numpy()
            j = self.col[cid]
            for table, name in ((self.O, "open"), (self.H, "high"), (self.L, "low"),
                                (self.C, "close"), (self.V, "volume")):
                table[idx, j] = frame[name].to_numpy(dtype=float)[keep]
        has = ~np.isnan(self.C)
        any_bar = has.any(axis=0)
        self.last_row = np.where(any_bar, len(self.days) - 1 - np.argmax(has[::-1], axis=0), -1)
        self.closes_so_far = has.cumsum(axis=0)
        self.last_close = pd.DataFrame(self.C).ffill().to_numpy()   # for valuing holdings only

    @staticmethod
    def load(store: Store, cids: Sequence[str], start: date, end: date) -> "Market":
        frames = {c: store.bars(c, start, end) for c in dict.fromkeys([*cids, ETF]) if store.has(c)}
        if ETF not in frames:
            raise FileNotFoundError(f"no {ETF} bars. Run `quant data import-community` or `quant data sync`.")
        return Market(list(frames[ETF]["date"]), frames)

    def upto(self, day: date) -> "Market":
        """A copy that knows nothing after `day`. Used by tests for looking ahead."""
        return self.window(self.days[0], day)

    def window(self, start: date, end: date) -> "Market":
        days = [d for d in self.days if start <= d <= end]
        frames = {}
        for cid, j in self.col.items():
            rows = [self.row[d] for d in days]
            f = pd.DataFrame({"date": days, "open": self.O[rows, j], "high": self.H[rows, j],
                              "low": self.L[rows, j], "close": self.C[rows, j], "volume": self.V[rows, j]})
            frames[cid] = f.dropna(subset=["close"])
        return Market(days, frames)
