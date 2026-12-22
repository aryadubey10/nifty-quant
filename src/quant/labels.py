"""Labels: what actually happened after each decision, and the first day we may know it."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date

import numpy as np
import pandas as pd

from .store import Market


def step_rows(horizon: str, market: Market, is_week_end: Callable[[date], bool],
              is_month_end: Callable[[date], bool]) -> list[int]:
    """The rows on which a horizon's model learns."""
    if horizon == "1d":
        return list(range(len(market.days)))
    test = is_week_end if horizon == "1w" else is_month_end
    return [i for i, d in enumerate(market.days) if test(d)]


def label_end(horizon: str, i: int, steps: Sequence[int], n_days: int) -> tuple[int, str] | None:
    """(row, "open" or "close") at which the label for a decision on row i is complete.

    `1d` runs from the next open to the open after it, because a one-day position is held
    overnight. The others run from the next open to a later step day's close. None means the
    label is not complete inside the data."""
    if horizon == "1d":
        return (i + 2, "open") if i + 2 < n_days else None
    later = steps[np.searchsorted(steps, i, side="right"):]
    k = 12 if horizon == "1y" else 1
    return (int(later[k - 1]), "close") if len(later) >= k else None


def labels(market: Market, cids: Sequence[str], i: int, end: tuple[int, str]) -> pd.Series:
    """Return from the open after row i to the label end, minus the average across `cids`."""
    row, where = end
    out = {}
    for c in cids:
        j = market.col[c]
        start = market.O[i + 1, j]
        if where == "open" and not np.isnan(market.O[row, j]):
            stop = market.O[row, j]
        else:
            seen = np.flatnonzero(~np.isnan(market.C[i + 1:row + 1, j]))   # last close by the end day
            stop = market.C[i + 1 + seen[-1], j] if len(seen) else np.nan
        out[c] = stop / start - 1
    s = pd.Series(out, dtype=float).dropna()
    return s - s.mean()
