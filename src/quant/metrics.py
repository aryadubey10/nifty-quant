"""How good was it, and could it have been luck?"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from statistics import NormalDist

import numpy as np
import pandas as pd

from .config import Config

N = NormalDist()
GAMMA = 0.5772156649


def cagr(equity: pd.Series) -> float:
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    return float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1) if years > 0 else 0.0


def max_drawdown(equity: Sequence[float]) -> float:
    e = np.asarray(equity, float)
    return float(np.max(1 - e / np.maximum.accumulate(e)))


def ann_vol(equity: pd.Series) -> float:
    return float(equity.pct_change().dropna().std() * math.sqrt(252))


def sharpe(equity: pd.Series, risk_free_annual: float) -> float:
    r = equity.pct_change().dropna() - ((1 + risk_free_annual) ** (1 / 252) - 1)
    return float(r.mean() / r.std() * math.sqrt(252)) if r.std() > 0 else 0.0


def monthly(equity: pd.Series) -> pd.Series:
    """Month-by-month returns. The first value runs from the first day; it is left out if that
    month has only the starting day in it."""
    s = pd.Series(equity.to_numpy(), index=pd.to_datetime(equity.index))
    groups = s.groupby(s.index.to_period("M"))
    out = groups.last().pct_change()
    out.iloc[0] = groups.last().iloc[0] / s.iloc[0] - 1
    return out.iloc[1:] if groups.size().iloc[0] == 1 else out


def active_returns(strategy: pd.Series, index: pd.Series) -> pd.Series:
    """Monthly return of the strategy minus the index."""
    return (monthly(strategy) - monthly(index)).dropna()


def rank_ic(scores: pd.Series, actual: pd.Series) -> float:
    both = pd.concat([scores, actual], axis=1).dropna()
    if len(both) < 3:
        return float("nan")
    a, b = both.iloc[:, 0].rank(), both.iloc[:, 1].rank()
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0


def tstat(values: Sequence[float]) -> float:
    v = np.asarray([x for x in values if not math.isnan(x)], float)
    return float(v.mean() / v.std(ddof=1) * math.sqrt(len(v))) if len(v) > 1 and v.std() > 0 else 0.0


def deflated_sharpe(sr: float, sr_var: float, n_trials: int, n_obs: int, skew: float, kurtosis: float) -> float:
    """The chance that a per-period Sharpe is real, after allowing for how many variants were tried."""
    sr0 = 0.0
    if n_trials > 1:
        sr0 = math.sqrt(sr_var) * ((1 - GAMMA) * N.inv_cdf(1 - 1 / n_trials)
                                   + GAMMA * N.inv_cdf(1 - 1 / (n_trials * math.e)))
    spread = math.sqrt(1 - skew * sr + (kurtosis - 1) / 4 * sr * sr)
    return N.cdf((sr - sr0) * math.sqrt(n_obs - 1) / spread)


def financial_year(d: date) -> int:
    """The year in which the Indian financial year starts."""
    return d.year if d.month >= 4 else d.year - 1


def after_tax(fills: Sequence, cfg: Config) -> dict[int, float]:
    """An estimate of capital-gains tax by financial year. Oldest shares are sold first.

    Losses reduce gains of the same year only. Not tax advice."""
    lots: dict[str, list[list]] = defaultdict(list)
    short, long_ = defaultdict(float), defaultdict(float)
    for f in fills:
        if f.qty > 0:
            lots[f.cid].append([f.day, f.qty, f.price])
            continue
        left = -f.qty
        while left > 0 and lots[f.cid]:
            lot = lots[f.cid][0]
            q = min(left, lot[1])
            gain = q * (f.price - lot[2])
            held_long = (f.day - lot[0]).days > 365
            (long_ if held_long else short)[financial_year(f.day)] += gain
            lot[1] -= q
            left -= q
            if lot[1] == 0:
                lots[f.cid].pop(0)
    m, out = cfg.metrics, {}
    for y in sorted(set(short) | set(long_)):
        s, g = short[y], long_[y]
        if s < 0:
            s, g = 0.0, g + s
        if g < 0:
            g = 0.0
        out[y] = (max(s, 0) * m.stcg + max(g - m.ltcg_exempt, 0) * m.ltcg) * (1 + m.cess)
    return out
