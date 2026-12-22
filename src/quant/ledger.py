"""Cash, holdings and every fill. All money rules live here and in `engine.py`.

sim/engine.js mirrors this file and engine.py. tests/test_js_parity.py checks that both
give the same fills, trades and equity, so change them together.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import date

from .config import Config
from .costs import Side, charge_rate, delivery_charges, kind_of


@dataclass(frozen=True)
class Target:
    cid: str
    qty: int


@dataclass(frozen=True)
class Fill:
    cid: str
    day: date
    qty: int            # below 0 is a sale
    price: float
    charges: float
    flag: str = ""


@dataclass(frozen=True)
class Trade:
    """A completed round trip, or part of one."""
    cid: str
    buy_day: date
    sell_day: date
    qty: int
    buy_price: float
    sell_price: float
    charges: float      # both sides
    pnl: float
    pnl_pct: float      # of the money put in
    reason: str


@dataclass
class Position:
    qty: int
    avg_price: float
    buy_charges: float
    first_day: date
    peak_close: float


class Ledger:
    def __init__(self, cash: float, cfg: Config):
        self.cash = float(cash)
        self.cfg = cfg
        self.positions: dict[str, Position] = {}
        self.fills: list[Fill] = []
        self.trades: list[Trade] = []

    def holdings(self) -> dict[str, int]:
        return {c: p.qty for c, p in self.positions.items()}

    def affordable(self, cid: str, price: float) -> int:
        """The most shares that cash can pay for, charges included."""
        rate = charge_rate(Side.BUY, kind_of(cid), self.cfg)
        return max(int(math.floor(self.cash / (price * (1 + rate)) + 1e-9)), 0)

    def buy(self, cid: str, day: date, qty: int, price: float, flag: str = "") -> Fill | None:
        qty = min(qty, self.affordable(cid, price))
        if qty <= 0:
            return None
        charges = delivery_charges(Side.BUY, kind_of(cid), qty * price, self.cfg)
        self.cash = max(self.cash - qty * price - charges, 0.0)
        p = self.positions.get(cid)
        if p is None:
            self.positions[cid] = Position(qty, price, charges, day, price)
        else:
            p.avg_price = (p.avg_price * p.qty + price * qty) / (p.qty + qty)
            p.qty += qty
            p.buy_charges += charges
        fill = Fill(cid, day, qty, price, charges, flag)
        self.fills.append(fill)
        return fill

    def sell(self, cid: str, day: date, qty: int, price: float, flag: str = "") -> Fill:
        p = self.positions[cid]
        if not 0 < qty <= p.qty:
            raise ValueError(f"cannot sell {qty} of {cid}; {p.qty} held")
        charges = delivery_charges(Side.SELL, kind_of(cid), qty * price, self.cfg)
        self.cash += qty * price - charges
        share = p.buy_charges * qty / p.qty
        pnl = (price - p.avg_price) * qty - charges - share
        self.trades.append(Trade(cid, p.first_day, day, qty, p.avg_price, price, charges + share, pnl,
                                 pnl / (p.avg_price * qty), flag or "rebalance"))
        p.buy_charges -= share
        p.qty -= qty
        if p.qty == 0:
            del self.positions[cid]
        fill = Fill(cid, day, -qty, price, charges, flag)
        self.fills.append(fill)
        return fill

    def corporate_action(self, cid: str, ratio: float, price_after: float) -> None:
        """A split or bonus: `ratio` new shares for each old one. A fraction is paid in cash."""
        p = self.positions.get(cid)
        if p is None:
            return
        exact = p.qty * ratio
        whole = int(math.floor(exact + 1e-9))
        self.cash += (exact - whole) * price_after
        p.avg_price, p.peak_close = p.avg_price / ratio, p.peak_close / ratio
        p.qty = whole
        if whole == 0:
            del self.positions[cid]

    def value(self, prices: dict[str, float]) -> float:
        return self.cash + sum(p.qty * prices[c] for c, p in self.positions.items())

    def state(self) -> dict:
        return {"cash": self.cash,
                "positions": {c: {**asdict(p), "first_day": p.first_day.isoformat()} for c, p in self.positions.items()},
                "fills": [{**asdict(f), "day": f.day.isoformat()} for f in self.fills],
                "trades": [{**asdict(t), "buy_day": t.buy_day.isoformat(), "sell_day": t.sell_day.isoformat()}
                           for t in self.trades]}

    @staticmethod
    def from_state(s: dict, cfg: Config) -> "Ledger":
        d = date.fromisoformat
        led = Ledger(s["cash"], cfg)
        led.positions = {c: Position(**{**p, "first_day": d(p["first_day"])}) for c, p in s["positions"].items()}
        led.fills = [Fill(**{**f, "day": d(f["day"])}) for f in s["fills"]]
        led.trades = [Trade(**{**t, "buy_day": d(t["buy_day"]), "sell_day": d(t["sell_day"])}) for t in s["trades"]]
        return led
