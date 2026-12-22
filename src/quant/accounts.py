"""What you really did with real money. Rows are added to state/real_ledger.csv, never edited."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .actions import Action
from .config import Config
from .costs import Side, delivery_charges, kind_of
from .ledger import Ledger
from .store import Market

COLUMNS = ["date", "kind", "symbol", "side", "qty", "price", "amount", "reference"]


class Refused(ValueError):
    pass


@dataclass(frozen=True)
class AccountState:
    ledger: Ledger
    equity: float
    peak: float             # of the deposit-free index, starting at 1
    growth: float           # that index now: 1.10 means a 10% gain, whatever was deposited
    drawdown: float
    slippage: float | None  # average, against the reference close, as a share of price

    @property
    def cash(self) -> float:
        return self.ledger.cash


class RealAccount:
    def __init__(self, path: Path | str, cfg: Config):
        self.path, self.cfg = Path(path), cfg

    def rows(self) -> list[dict]:
        if not self.path.exists():
            return []
        with open(self.path, newline="") as f:
            return sorted(csv.DictReader(f), key=lambda r: r["date"])     # sorting keeps the order within a day

    def deposit(self, amount: float, day: date) -> None:
        if amount <= 0:
            raise Refused("the amount must be above zero")
        self._add({"date": day, "kind": "deposit", "amount": amount})

    def withdraw(self, amount: float, day: date) -> None:
        if amount <= 0:
            raise Refused("the amount must be above zero")
        self._add({"date": day, "kind": "withdraw", "amount": amount})

    def fill(self, symbol: str, side: str, qty: int, price: float, day: date, reference: float | None = None) -> None:
        if side not in ("BUY", "SELL") or qty <= 0 or price <= 0:
            raise Refused("side must be BUY or SELL, and quantity and price must be above zero")
        self._add({"date": day, "kind": "fill", "symbol": symbol, "side": side, "qty": qty, "price": price,
                   "reference": reference or ""})

    def _add(self, row: dict) -> None:
        full = {c: str(row.get(c, "")) for c in COLUMNS}
        self._replay([*self.rows(), full], [])       # raises Refused before anything is saved
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.path.exists()
        with open(self.path, "a", newline="") as f:
            w = csv.DictWriter(f, COLUMNS)
            if new:
                w.writeheader()
            w.writerow(full)

    def _replay(self, rows: list[dict], actions: list[Action], upto: date = date.max) -> Ledger:
        led = Ledger(0.0, self.cfg)
        waiting = sorted((a for a in actions if a.confirmed), key=lambda a: a.day)
        for r in sorted(rows, key=lambda r: r["date"]):
            day = date.fromisoformat(r["date"])
            if day > upto:
                break
            while waiting and waiting[0].day <= day:
                a = waiting.pop(0)
                led.corporate_action(a.cid, a.ratio, 0.0)
            _apply(led, r, self.cfg)
        for a in waiting:
            if a.day <= upto:
                led.corporate_action(a.cid, a.ratio, 0.0)
        return led

    def load(self, market: Market, asof: date, actions: list[Action] = ()) -> AccountState:
        """Growth is worked out day by day, so adding money never looks like profit."""
        rows = self.rows()
        i = market.row[asof]
        led = self._replay(rows, list(actions), asof)
        equity = led.value({c: float(market.last_close[i, market.col[c]]) for c in led.positions})
        growth, peak, before = 1.0, 1.0, 0.0
        if rows:
            begin = date.fromisoformat(rows[0]["date"])
            for k, day in enumerate(market.days[:i + 1]):
                if day < begin:
                    continue
                since = market.days[k - 1] if k and market.days[k - 1] >= begin else None
                flow = sum(_flow(r) for r in rows if date.fromisoformat(r["date"]) <= day
                           and (since is None or date.fromisoformat(r["date"]) > since))
                now = self._replay(rows, list(actions), day)
                value = now.value({c: float(market.last_close[k, market.col[c]]) for c in now.positions})
                if before + flow > 0:
                    growth *= value / (before + flow)
                peak, before = max(peak, growth), value
        gaps = [(float(r["price"]) / float(r["reference"]) - 1) * (1 if r["side"] == "BUY" else -1)
                for r in rows if r["kind"] == "fill" and r["reference"]]
        return AccountState(led, equity, peak, growth, 1 - growth / peak, sum(gaps) / len(gaps) if gaps else None)


def _flow(r: dict) -> float:
    return {"deposit": 1, "withdraw": -1}.get(r["kind"], 0) * float(r["amount"] or 0)


def _apply(led: Ledger, r: dict, cfg: Config) -> None:
    day = date.fromisoformat(r["date"])
    if r["kind"] != "fill":
        led.cash += _flow(r)
        if led.cash < -0.005:
            raise Refused(f"that would take out more cash than the account has on {day}")
        return
    qty, price, cid = int(r["qty"]), float(r["price"]), r["symbol"]
    if r["side"] == "BUY":
        need = qty * price + delivery_charges(Side.BUY, kind_of(cid), qty * price, cfg)
        if need > led.cash + 0.005:
            raise Refused(f"buying {qty} {cid} needs ₹{need:,.2f}, but the record shows ₹{led.cash:,.2f} in cash")
        led.cash += 0.01                          # lets a purchase of exactly all the cash through
        led.buy(cid, day, qty, price)
        led.cash = max(led.cash - 0.01, 0.0)
    else:
        held = led.positions[cid].qty if cid in led.positions else 0
        if qty > held:
            raise Refused(f"selling {qty} {cid}, but the record shows {held}")
        led.sell(cid, day, qty, price)
