"""Order files. They are lists for you to read. Nothing in this package can place an order."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import ETF
from .accounts import AccountState
from .config import Config
from .dataset import Dataset
from .engine import Engine, Order
from .files import write_json
from .gates import passed
from .paper import decider
from .portfolio import s0


def choose_strategy(current: str | None, equity: float, month_end: bool, gates: dict, cfg: Config) -> str | None:
    """Which strategy the real account follows. Changes at month-ends only, with a gap between
    the two limits so that it does not flip back and forth."""
    if not passed(gates, "A", "C"):
        return None
    small = "S1" if passed(gates, "B1") else "S0"
    if current is not None and not month_end:
        return current
    if not passed(gates, "B2"):
        return small
    if current == "S2":
        return "S2" if equity >= cfg.account.s2_exit_equity else small
    return "S2" if equity >= cfg.account.s2_enter_equity else small


def check_orders(orders: list[Order], equity: float, cfg: Config) -> tuple[list[Order], list[str]]:
    """Drop anything outside the limits. Sales are never blocked by size."""
    a, good, notes = cfg.account, [], []
    for o in orders:
        cap = a.max_order_share_etf if o.cid == ETF else a.max_order_share_s2
        if o.side == "BUY" and o.qty * o.ref > cap * equity:
            notes.append(f"{o.cid}: a buy of ₹{o.qty * o.ref:,.0f} is over {cap:.0%} of the account, so it was dropped")
            continue
        good.append(o)
    if len(good) > a.max_orders_per_day:
        notes.append(f"{len(good)} orders is over the limit of {a.max_orders_per_day}, so none were written")
        return [], notes
    return good, notes


def order_doc(account: str, strategy: str | None, e: Engine, data: Dataset, orders: list[Order], warnings: list[str],
              ranks: dict[str, int]) -> dict:
    day = data.market.days[-1]
    f = data.cfg.fills
    limits = []
    for o in orders:
        gap = f.limit_etf if o.cid == ETF else f.limit_stock
        limits.append({"symbol": o.cid, "side": o.side, "qty": o.qty, "reference_close": round(o.ref, 2),
                       "limit": round(o.ref * (1 + gap if o.side == "BUY" else 1 - gap), 1),
                       "attempt": o.attempts + 1, "rank": ranks.get(o.cid)})
    return {"schema": 1, "account": account, "data_date": day.isoformat(),
            "valid_until": data.calendar.next_day(day).isoformat(), "strategy": strategy,
            "model": data.cfg.model.tag if strategy == "S2" else None, "config": data.cfg.hash()[:12],
            "equity": round(e.equity, 2), "orders": limits, "warnings": warnings}


def write_paper_orders(root: Path, account: str, strategy: str, e: Engine, data: Dataset, ranks: dict[str, int]) -> Path:
    doc = order_doc(account, strategy, e, data, e.orders, [], ranks if strategy == "S2" else {})
    return write_json(root / f"signals/{account}/{data.market.days[-1]}.json", doc)


def write_real_orders(root: Path, state: AccountState, data: Dataset, gates: dict, ranks: dict[str, int]) -> Path:
    """The real account. On a decision day the plan is made afresh; on the days after it, buys
    and sales that did not happen yet are offered again, up to three times."""
    m, cfg, i = data.market, data.cfg, len(data.market.days) - 1
    day, memory = m.days[i], root / "state/real_plan.json"
    saved = json.loads(memory.read_text()) if memory.exists() else {"strategy": None, "day": None, "targets": None}
    if saved["day"] == day.isoformat():                       # a second run on the same day
        saved = saved["previous"]
    month_end = data.calendar.is_month_end(day)
    strategy = choose_strategy(saved["strategy"], state.equity, month_end, gates, cfg)
    warnings = []
    e = Engine(m, cfg, lambda *a: [], state.equity, safety=strategy == "S2")
    e.ledger, e.equity, e.peak = state.ledger, state.equity, state.equity / (1 - state.drawdown)
    held = state.ledger.holdings()
    targets, attempt = saved["targets"], saved.get("attempt", 0) + 1
    if strategy is None:
        warnings.append("Gates A and C have not both passed, so there are no real-money orders.")
        targets = None
    elif strategy in ("S0", "S1") or data.decision_rows(i, i) or strategy != saved["strategy"]:
        e.decide = decider(data, strategy, [i], root) if strategy != "S0" else s0(data.market, cfg)
        e.plan(i)
        bought = {o.cid: held.get(o.cid, 0) + o.qty for o in e.orders if o.side == "BUY"}
        sold = {o.cid: held[o.cid] - o.qty for o in e.orders if o.side == "SELL"}
        targets, attempt = {**bought, **sold}, 1
    elif targets:
        close = lambda c: float(m.last_close[i, m.col[c]])
        e.orders = [Order(c, "SELL", held[c] - q, close(c), attempt - 1) for c, q in sorted(targets.items())
                    if held.get(c, 0) > q]
        if attempt <= cfg.fills.max_attempts:
            e.orders += [Order(c, "BUY", q - held.get(c, 0), close(c), attempt - 1) for c, q in targets.items()
                         if held.get(c, 0) < q]
    if strategy in ("S0", "S1") and state.equity < cfg.account.s2_enter_equity:
        warnings.append(f"Equity ₹{state.equity:,.0f} is below ₹{cfg.account.s2_enter_equity:,.0f}: S2 is paper only.")
    orders, notes = check_orders(e.orders, state.equity, cfg)
    write_json(memory, {"day": day.isoformat(), "strategy": strategy, "targets": targets, "attempt": attempt,
                        "previous": {k: saved.get(k) for k in ("day", "strategy", "targets", "attempt") if k in saved}})
    doc = order_doc("real", strategy, e, data, orders, warnings + notes, ranks if strategy == "S2" else {})
    return write_json(root / f"signals/real/{day}.json", doc)


def is_valid(doc: dict, today: date) -> bool:
    return today <= date.fromisoformat(doc["valid_until"])
