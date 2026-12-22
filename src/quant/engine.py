"""One trading day at a time. The backtest, the paper accounts and the simulator all use this.

Each day, in this order:
  1. Orders decided after yesterday's close are filled at today's open. Sales go first.
  2. If exit rules are on, stops are checked against today's low. A stop starts working the
     day after the purchase, so the plan never makes an intraday trade.
  3. Holdings are valued at today's close.
  4. On a decision day, new orders are worked out for tomorrow.
"""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import asdict, dataclass
from datetime import date

import numpy as np
import pandas as pd

from . import ETF
from .config import Config
from .ledger import Fill, Ledger, Trade
from .portfolio import Decide
from .store import Market


@dataclass
class Order:
    cid: str
    side: str           # "BUY" or "SELL"
    qty: int
    ref: float          # the close the limit is measured from
    attempts: int = 0


@dataclass
class Result:
    equity: pd.Series
    fills: list[Fill]
    trades: list[Trade]
    ledger: Ledger
    skipped: list[tuple[date, str]]


class Engine:
    def __init__(self, market: Market, cfg: Config, decide: Decide, cash: float, safety: bool = False):
        self.m, self.cfg, self.decide = market, cfg, decide
        self.ledger = Ledger(cash, cfg)
        self.orders: list[Order] = []
        self.skipped: list[tuple[date, str]] = []
        self.safety = safety and cfg.safety.enabled
        self.peak = float(cash)
        self.pause_left = 0
        self.equity = float(cash)

    # --- one day -----------------------------------------------------------------------
    def step(self, i: int, is_decision: bool) -> float:
        self._fill_orders(i)
        self._ended(i)
        if self.cfg.exits.enabled:
            self._stops(i)
        self.equity = self.ledger.value({c: self.m.last_close[i, self.m.col[c]] for c in self.ledger.positions})
        for c, p in self.ledger.positions.items():
            p.peak_close = max(p.peak_close, self.m.last_close[i, self.m.col[c]])
        self.peak = max(self.peak, self.equity)
        self.pause_left = max(self.pause_left - 1, 0)
        if is_decision:
            self.plan(i)
        return self.equity

    def plan(self, i: int) -> None:
        """Decide after the close of row i. Orders that were still waiting are dropped."""
        factor, may_buy = self._safety()
        held = self.ledger.holdings()
        targets = self.decide(i, held, self.equity, factor)
        want = {t.cid: t.qty for t in targets}
        close = lambda c: float(self.m.last_close[i, self.m.col[c]])
        sells = [Order(c, "SELL", q - want.get(c, 0), close(c)) for c, q in sorted(held.items()) if want.get(c, 0) < q]
        buys = [Order(t.cid, "BUY", t.qty - held.get(t.cid, 0), close(t.cid)) for t in targets
                if t.qty > held.get(t.cid, 0)]
        self.orders = sells + (buys if may_buy else [])

    def _safety(self) -> tuple[float, bool]:
        if not self.safety:
            return 1.0, True
        s = self.cfg.safety
        if self.pause_left > 0:
            return 1.0, False
        fall = 1 - self.equity / self.peak
        if fall >= s.dd_stop:
            # In a backtest, waiting `pause_days` stands in for your review.
            self.pause_left, self.peak = s.pause_days, self.equity
            return 1.0, False
        return (0.5 if fall >= s.dd_half else 1.0), True

    # --- parts of a day ------------------------------------------------------------------
    def limit(self, o: Order) -> float:
        f = self.cfg.fills
        return o.ref * (1 + (f.limit_etf if o.cid == ETF else f.limit_stock))

    def _fill_orders(self, i: int) -> None:
        waiting, slip, day = [], self.cfg.fills.slippage, self.m.days[i]
        for o in self.orders:
            j = self.m.col[o.cid]
            opening = self.m.O[i, j]
            # No bar, or one price all day (stuck at a circuit limit): nobody would trade with us.
            stuck = np.isnan(opening) or self.m.H[i, j] == self.m.L[i, j]
            if o.side == "SELL":
                held = self.ledger.positions.get(o.cid)
                if held is None:
                    continue
                if stuck:
                    waiting.append(o)
                else:
                    self.ledger.sell(o.cid, day, min(o.qty, held.qty), float(opening) * (1 - slip))
                continue
            if stuck or (self.cfg.fills.use_limits and opening > self.limit(o)):
                self.skipped.append((day, o.cid))
                o.attempts += 1
                if o.attempts < self.cfg.fills.max_attempts:
                    o.ref = float(self.m.last_close[i, j])
                    waiting.append(o)
                continue
            self.ledger.buy(o.cid, day, o.qty, float(opening) * (1 + slip))
        self.orders = waiting

    def _ended(self, i: int) -> None:
        """A company that has stopped trading for good is sold at its last close, and flagged."""
        for c in sorted(self.ledger.positions):
            j = self.m.col[c]
            if self.m.last_row[j] < i:
                p = self.ledger.positions[c]
                self.ledger.sell(c, self.m.days[i], p.qty, float(self.m.last_close[i, j]), "data_ended")

    def stop_level(self, cid: str) -> tuple[float, str]:
        x, p = self.cfg.exits, self.ledger.positions[cid]
        level, why = p.avg_price * (1 - x.stop_loss), "stop_loss"
        if p.peak_close >= p.avg_price * (1 + x.trail_start) and p.peak_close * (1 - x.trail) > level:
            level, why = p.peak_close * (1 - x.trail), "trailing_stop"
        return level, why

    def _stops(self, i: int) -> None:
        day, slip = self.m.days[i], self.cfg.fills.slippage
        for c in sorted(self.ledger.positions):
            p, j = self.ledger.positions[c], self.m.col[c]
            if c == ETF or p.first_day == day or np.isnan(self.m.L[i, j]):
                continue
            level, why = self.stop_level(c)
            if self.m.L[i, j] <= level:
                # If the day opened below the stop, the sale happens at that worse price.
                price = min(float(self.m.O[i, j]), level) * (1 - slip)
                self.ledger.sell(c, day, p.qty, price, why)

    def corporate_action(self, cid: str, ratio: float, price_after: float) -> None:
        """A split or bonus. Orders still waiting are converted too."""
        self.ledger.corporate_action(cid, ratio, price_after)
        for o in self.orders:
            if o.cid == cid:
                o.qty, o.ref = int(o.qty * ratio + 1e-9), o.ref / ratio

    # --- saving, for paper accounts --------------------------------------------------------
    def state(self) -> dict:
        return {"ledger": self.ledger.state(), "orders": [asdict(o) for o in self.orders], "peak": self.peak,
                "pause_left": self.pause_left, "equity": self.equity,
                "skipped": [[d.isoformat(), c] for d, c in self.skipped]}

    def restore(self, s: dict) -> "Engine":
        self.ledger = Ledger.from_state(s["ledger"], self.cfg)
        self.orders = [Order(**o) for o in s["orders"]]
        self.peak, self.pause_left, self.equity = s["peak"], s["pause_left"], s["equity"]
        self.skipped = [(date.fromisoformat(d), c) for d, c in s["skipped"]]
        return self


def run(market: Market, cfg: Config, decide: Decide, decision_rows: Collection[int], start: int, end: int,
        cash: float, safety: bool = False) -> Result:
    """Decide after the close of row `start`, trade from row `start + 1`, and stop after row `end`."""
    e = Engine(market, cfg, decide, cash, safety)
    e.plan(start)
    days, values = [market.days[start]], [float(cash)]
    rows = set(decision_rows)
    for i in range(start + 1, end + 1):
        values.append(e.step(i, i in rows))
        days.append(market.days[i])
    return Result(pd.Series(values, index=days, dtype=float), e.ledger.fills, e.ledger.trades, e.ledger, e.skipped)
