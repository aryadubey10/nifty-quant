"""The scout: which shares did something unusual today?

From the "Grok bots" post, moved to daily NSE data. Its job is to point at things worth
reading about. It never buys, and a flag is not a buy signal: proposal P005 measured that.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .config import Config
from .store import Market


@dataclass(frozen=True)
class Flag:
    cid: str
    move: float             # today's change
    volume_ratio: float     # today's volume over the median of the 20 days before
    value: float            # rupees traded


@dataclass(frozen=True)
class Scan:
    flags: list[Flag]
    funnel: list[tuple[str, int]]       # how many are left after each check


def scan(m: Market, i: int, cids: Sequence[str], cfg: Config) -> Scan:
    d = cfg.desk
    cols = np.array([m.col[c] for c in cids if c in m.col], dtype=int)
    if i < 21 or len(cols) == 0:
        return Scan([], [("in the index", len(cids))])
    close, prev, volume = m.C[i, cols], m.last_close[i - 1, cols], m.V[i, cols]
    before = m.V[i - 20:i, cols]
    usual = np.array([np.nanmedian(before[:, k]) if (~np.isnan(before[:, k])).any() else np.nan
                      for k in range(len(cols))])
    move, ratio, value = close / prev - 1, volume / usual, close * volume
    traded = ~np.isnan(close)
    liquid = traded & (value >= d.scout_min_value)
    busy = liquid & (ratio >= d.scout_volume_ratio)
    flagged = busy & (np.abs(move) >= d.scout_min_move)
    flags = [Flag(m.cids[cols[k]], float(move[k]), float(ratio[k]), float(value[k])) for k in np.flatnonzero(flagged)]
    funnel = [("in the index", len(cids)), ("traded today", int(traded.sum())), ("enough money traded", int(liquid.sum())),
              (f"volume {d.scout_volume_ratio:g}x normal", int(busy.sum())),
              (f"and moved {d.scout_min_move:.0%} or more", len(flags))]
    return Scan(sorted(flags, key=lambda f: (-f.volume_ratio, f.cid)), funnel)
