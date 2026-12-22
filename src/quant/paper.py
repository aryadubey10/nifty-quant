"""Paper accounts: pretend money, real prices, and the same engine as the backtest."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import metrics
from .actions import Action
from .bear import Bear, Veto, load_blocklist
from .config import Config
from .dataset import Dataset
from .engine import Engine
from .files import write_json
from .ledger import Ledger
from .portfolio import Decide, s1, s2
from .research import walk_forward

ACCOUNTS = {"paper_s1": "S1", "paper_s2": "S2"}


class NeedsYou(RuntimeError):
    """Something only you can settle, such as confirming a split."""


def model_scores(data: Dataset, rows: list[int], horizon: str = "1m") -> tuple[dict, dict]:
    """Scores for the given rows, each from a model that knew only what had happened by then."""
    p = data.cfg.model_params(horizon)
    walk = walk_forward(data, horizon, p["half_life_years"], p["lambda_rel"], date.min, date.max, rows)
    return walk.scores, walk.errors


def decider(data: Dataset, strategy: str, rows: list[int], root: Path) -> Decide:
    if strategy == "S1":
        return s1(data.market, data.cfg)
    scores, errors = model_scores(data, rows)
    veto = Veto(Bear(data.market), data.cfg, data.members.on, scores, errors, load_blocklist(root / "config/blocklist.csv"))
    return s2(data.market, data.cfg, scores, veto)


def decision_rows(data: Dataset, strategy: str, start: int, end: int) -> list[int]:
    if strategy == "S1":
        return list(range(start, end + 1))
    return [i for i in data.month_ends if start <= i <= end]


def step(data: Dataset, account: str, root: Path, actions: list[Action]) -> Engine:
    """Bring one account up to the newest day. Safe to run twice: days already done are skipped."""
    m, cfg, strategy = data.market, data.cfg, ACCOUNTS[account]
    path, end = root / f"state/{account}.json", len(m.days) - 1
    saved = json.loads(path.read_text()) if path.exists() else None
    first = m.row[date.fromisoformat(saved["last_day"])] if saved else end
    # A new S2 account does nothing until the next month-end.
    rows = decision_rows(data, strategy, first, end)
    cash = {"S1": cfg.account.paper_s1_cash, "S2": cfg.account.paper_s2_cash}[strategy]
    e = Engine(m, cfg, decider(data, strategy, rows, root), cash, safety=strategy == "S2")
    if saved is None:
        if rows and rows[-1] == end:
            e.plan(end)
        _save(path, e, account, m.days[end], m.days[end], [])
        return e
    e.restore(saved["engine"])
    done = list(saved["actions"])
    for a in actions:
        if a.key in done or a.day < m.days[first]:
            continue
        if a.cid in e.ledger.positions or any(o.cid == a.cid for o in e.orders):
            if not a.confirmed:
                raise NeedsYou(f"{a.cid}: old prices changed by {a.ratio:g}x. Check the company's notice, then run "
                               f"`quant data confirm {a.cid}`")
            e.corporate_action(a.cid, a.ratio, float(m.last_close[end, m.col[a.cid]]))
        done.append(a.key)
    todo = set(rows)
    for i in range(first + 1, end + 1):
        e.step(i, i in todo)
    _save(path, e, account, m.days[end], date.fromisoformat(saved["started"]), done)
    return e


def _save(path: Path, e: Engine, account: str, day: date, started: date, done: list[str]) -> None:
    write_json(path, {"account": account, "started": started.isoformat(), "last_day": day.isoformat(),
                      "actions": done, "engine": e.state()})


def report(data: Dataset, account: str, root: Path) -> dict:
    """The paper account next to a backtest over the same days. Gate C needs them within 0.5%."""
    m, cfg, strategy = data.market, data.cfg, ACCOUNTS[account]
    saved = json.loads((root / f"state/{account}.json").read_text())
    a, b = m.row[date.fromisoformat(saved["started"])], m.row[date.fromisoformat(saved["last_day"])]
    rows = decision_rows(data, strategy, a, b)
    cash = {"S1": cfg.account.paper_s1_cash, "S2": cfg.account.paper_s2_cash}[strategy]
    e = Engine(m, cfg, decider(data, strategy, rows, root), cash, safety=strategy == "S2")
    if rows and rows[0] == a:
        e.plan(a)
    for i in range(a + 1, b + 1):
        e.step(i, i in set(rows))
    paper = saved["engine"]["equity"]
    ledger = Ledger.from_state(saved["engine"]["ledger"], cfg)
    return {"account": account, "from": saved["started"], "to": saved["last_day"], "paper": round(paper, 2),
            "backtest": round(e.equity, 2), "difference": float(paper / e.equity - 1), "within_gate_c": bool(abs(paper / e.equity - 1) <= 0.005),
            "round_trips": len(ledger.trades), "estimated_tax": metrics.after_tax(ledger.fills, cfg),
            "rebalances": len(rows)}

