"""Checks on daily bars. Anything suspicious is reported, never silently trusted."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class QualityIssue:
    cid: str
    day: date
    kind: str      # "bad_bar", "gap", "big_move" or "freak_open"
    value: float


def check(cid: str, bars: pd.DataFrame) -> list[QualityIssue]:
    """`gap` is a jump of over 25% between one close and the next open: nearly always a split,
    demerger or rights issue that the source has not adjusted for, so it needs an entry in
    corporate_events.csv. `big_move` is a real one-day move of over 25%, for information."""
    out: list[QualityIssue] = []
    b = bars.reset_index(drop=True)
    bad = (b["high"] < b["low"]) | (b[["open", "high", "low", "close"]] <= 0).any(axis=1)
    out += [QualityIssue(cid, d, "bad_bar", float(c)) for d, c in zip(b["date"][bad], b["close"][bad])]
    prev = b["close"].shift(1)
    gap, move = b["open"] / prev - 1, b["close"] / prev - 1
    freak = freak_opens(b)
    for i in np.flatnonzero((gap.abs() > 0.25) & ~freak):
        out.append(QualityIssue(cid, b["date"][i], "gap", float(gap[i])))
    for i in np.flatnonzero((move.abs() > 0.25) & ~(gap.abs() > 0.25)):
        kind = "gap" if move[i] < -0.5 else "big_move"
        out.append(QualityIssue(cid, b["date"][i], kind, float(move[i])))
    out += [QualityIssue(cid, b["date"][i], "freak_open", float(gap[i])) for i in np.flatnonzero(freak)]
    return sorted(out, key=lambda q: q.day)


def freak_opens(b: pd.DataFrame, far: float = 0.05) -> pd.Series:
    """A first trade far from both the last close and the same day's close, on the same side.

    NIFTYBEES has several, such as 67.00 on 29 November 2016 between closes of 83.25 and
    83.40. Nobody could have bought a normal order there, so a backtest must not either."""
    prev = b["close"].shift(1)
    below = (b["open"] < prev * (1 - far)) & (b["open"] < b["close"] * (1 - far))
    above = (b["open"] > prev * (1 + far)) & (b["open"] > b["close"] * (1 + far))
    calm = (b["close"] / prev - 1).abs() < 0.03
    return (below | above) & calm


def clean_opens(b: pd.DataFrame) -> pd.DataFrame:
    """Replace freak opens by the same day's close."""
    b = b.reset_index(drop=True)
    freak = freak_opens(b)
    out = b.copy()
    out.loc[freak, "open"] = b.loc[freak, "close"]
    lo = out[["open", "close"]].min(axis=1)
    hi = out[["open", "close"]].max(axis=1)
    # The freak print was also that day's low or high.
    out.loc[freak & (b["low"] >= b["open"]), "low"] = lo
    out.loc[freak & (b["high"] <= b["open"]), "high"] = hi
    return out
