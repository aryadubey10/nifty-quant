"""Turning scores into share counts. Strategies S0, S1 and S2."""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence

import numpy as np
import pandas as pd

from . import ETF
from .config import Config
from .ledger import Target
from .store import Market

# decide(row, holdings, equity, factor) -> targets, in the order they should be bought
Decide = Callable[[int, dict[str, int], float, float], list[Target]]


def ranked(scores: pd.Series) -> list[tuple[str, float]]:
    """Best first. Equal scores are put in alphabetical order so results never depend on luck."""
    return sorted(((str(c), float(s)) for c, s in scores.items()), key=lambda cs: (-cs[1], cs[0]))


def build_targets(order: Sequence[tuple[str, float]], holdings: Mapping[str, int], prices: Mapping[str, float],
                  equity: float, exposure: float, cfg: Config,
                  vetoed: Callable[[str], bool] = lambda cid: False) -> list[Target]:
    p = cfg.portfolio
    rank = {c: r for r, (c, _) in enumerate(order, 1)}
    slot = equity * p.invest * exposure / p.n_hold
    held = sorted((c for c in holdings if c in rank), key=rank.__getitem__)
    keep = [c for c in held if rank[c] <= p.keep_rank]
    leaving = [c for c in held if rank[c] > p.keep_rank]
    if holdings and len(leaving) > p.max_swaps:
        keep += leaving[:len(leaving) - p.max_swaps]
    swaps_left = p.max_swaps if holdings else p.n_hold
    out: list[Target] = []
    for cid in keep[:p.n_hold]:
        price, qty = prices[cid], holdings[cid]
        if abs(qty * price - slot) > p.rebalance_band * slot:
            qty = math.floor(slot / price)
        if qty >= 1:
            out.append(Target(cid, qty))
    for cid, _ in order:
        if len(out) >= p.n_hold or swaps_left <= 0:
            break
        if cid in holdings or vetoed(cid):
            continue
        qty = math.floor(slot / prices[cid])
        if qty < 1:
            continue                     # one share costs more than the slot: take the next rank
        out.append(Target(cid, qty))
        swaps_left -= 1
    return out


def trend_up(market: Market, days: int) -> np.ndarray:
    """True on days when NIFTYBEES closed above its average of the last `days` closes."""
    close = pd.Series(market.C[:, market.col[ETF]])
    return (close > close.rolling(days).mean()).to_numpy()


def s0(market: Market, cfg: Config) -> Decide:
    """Buy NIFTYBEES once and hold it."""
    def decide(i: int, holdings: dict[str, int], equity: float, factor: float) -> list[Target]:
        if holdings.get(ETF):
            return [Target(ETF, holdings[ETF])]
        return [Target(ETF, math.floor(cfg.portfolio.s1_invest * equity / market.C[i, market.col[ETF]]))]
    return decide


def s1(market: Market, cfg: Config) -> Decide:
    """NIFTYBEES while it is above its 200-day average, otherwise cash."""
    up, hold = trend_up(market, cfg.portfolio.regime_days), s0(market, cfg)
    return lambda i, holdings, equity, factor: hold(i, holdings, equity, factor) if up[i] else []


def s2(market: Market, cfg: Config, scores: Mapping[int, pd.Series],
       vetoed: Callable[[int, str], bool] | None = None) -> Decide:
    """The best-ranked companies in equal slots."""
    up = trend_up(market, cfg.portfolio.regime_days)

    def decide(i: int, holdings: dict[str, int], equity: float, factor: float) -> list[Target]:
        order = [(c, s) for c, s in ranked(scores[i]) if not np.isnan(market.C[i, market.col[c]])]
        prices = {c: market.C[i, market.col[c]] for c, _ in order}
        exposure = factor * (1.0 if up[i] else cfg.portfolio.regime_exposure)
        return build_targets(order, holdings, prices, equity, exposure, cfg,
                             (lambda c: vetoed(i, c)) if vetoed else (lambda c: False))
    return decide
