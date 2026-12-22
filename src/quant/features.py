"""Features: what the model is allowed to know about a company at the close of day T."""
from __future__ import annotations

from bisect import bisect_right

import numpy as np
import pandas as pd

from .store import Market
from .universe import Universe

CORE = ("mom_12_1", "mom_6_1", "rev_21", "rev_5", "rev_1", "vol_126", "high_52w", "turnover_chg", "liq_126")
# Four numbers that describe the whole candle, not just the close (idea from Kronos).
CANDLE = ("close_place_5", "body_5", "gap_5", "range_21")


def names(feature_set: str) -> tuple[str, ...]:
    return {"core9": CORE, "candle13": CORE + CANDLE}[feature_set]


def raw_features(bars: pd.DataFrame) -> pd.DataFrame:
    """One company's bars, oldest first. Every value on a row uses that row and earlier ones only."""
    p, o, h, lo = bars["close"], bars["open"], bars["high"], bars["low"]
    value = p * bars["volume"]
    log_ret = np.log(p / p.shift(1))
    spread = (h - lo).where(h > lo)
    return pd.DataFrame({
        "mom_12_1": p.shift(21) / p.shift(252) - 1,
        "mom_6_1": p.shift(21) / p.shift(126) - 1,
        "rev_21": p / p.shift(21) - 1,
        "rev_5": p / p.shift(5) - 1,
        "rev_1": p / p.shift(1) - 1,
        "vol_126": log_ret.rolling(126).std(),
        "high_52w": p / p.rolling(252).max(),
        "turnover_chg": value.rolling(21).mean() / value.rolling(126).mean(),
        "liq_126": np.log(value.rolling(126).median().clip(lower=1)),
        "close_place_5": ((2 * p - h - lo) / spread).fillna(0).rolling(5).mean(),
        "body_5": (p / o - 1).rolling(5).sum(),
        "gap_5": (o / p.shift(1) - 1).rolling(5).sum(),
        "range_21": ((h - lo) / p).rolling(21).mean(),
    }, index=bars.index)


def rank_scale(frame: pd.DataFrame) -> pd.DataFrame:
    """Each column becomes ranks spread evenly from -0.5 to +0.5. Ties share their average rank."""
    if len(frame) <= 1:
        return frame * 0.0
    return (frame.rank(method="average") - 1) / (len(frame) - 1) - 0.5


class Panel:
    """Raw features for every company and day, worked out once and shared by every experiment."""

    def __init__(self, market: Market, feature_set: str = "core9"):
        self.market = market
        self.names = names(feature_set)
        self.values = np.full((len(market.days), len(market.cids), len(self.names)), np.nan)
        for cid, j in market.col.items():
            rows = np.flatnonzero(~np.isnan(market.C[:, j]))
            if len(rows) == 0:
                continue
            bars = pd.DataFrame({"open": market.O[rows, j], "high": market.H[rows, j], "low": market.L[rows, j],
                                 "close": market.C[rows, j], "volume": market.V[rows, j]})
            self.values[rows, j, :] = raw_features(bars)[list(self.names)].to_numpy()

    def on(self, i: int, cids: list[str]) -> pd.DataFrame:
        """Rank-scaled features on day i for the companies that have a bar and a full history."""
        cols = [self.market.col[c] for c in cids if c in self.market.col]
        frame = pd.DataFrame(self.values[i, cols, :], index=[self.market.cids[j] for j in cols], columns=self.names)
        return rank_scale(frame.dropna())


class Members:
    """The tradable list for each day: made at a month-end, used until the next one."""

    def __init__(self, market: Market, universe: Universe, month_ends: list[int], min_closes: int = 253):
        self._made = []
        for i in month_ends:
            try:
                names_ = universe.members(market.days[i])
            except ValueError:
                if self._made:
                    raise
                continue            # before the membership file starts
            ok = [c for c in names_ if c in market.col and market.closes_so_far[i, market.col[c]] >= min_closes]
            self._made.append((i, ok))
        self._rows = [i for i, _ in self._made]

    def on(self, i: int) -> list[str]:
        k = bisect_right(self._rows, i)
        return self._made[k - 1][1] if k else []


def month_end_rows(market: Market, is_month_end) -> list[int]:
    return [i for i, d in enumerate(market.days) if is_month_end(d)]

