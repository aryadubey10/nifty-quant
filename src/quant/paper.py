"""Virtual accounts: pretend money, real prices, and the same engine as the backtest.

Two of them belong to the plan (Gate C) and follow the settings in config/default.toml. The ones you
open yourself choose their shares at once, and keep the settings they started with. So a setting
changed later never touches an account that is already running: open a new one beside it instead."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import metrics
from .actions import Action
from .bear import Bear, Veto, load_blocklist
from .dataset import Dataset
from .engine import Engine
from .files import write_json
from .ledger import Ledger
from .portfolio import Decide, s0, s1, s2
from .research import walk_forward

ACCOUNTS = {"paper_s1": "S1", "paper_s2": "S2"}             # the plan's own
STRATEGIES = {"S0": "holds NIFTYBEES", "S1": "holds NIFTYBEES while it is above its 200-day average", "S2": "the model picks the shares"}


class NeedsYou(RuntimeError):
    """Something only you can settle, such as confirming a split."""


def model_scores(data: Dataset, rows: list[int], horizon: str = "1m") -> tuple[dict, dict]:
    """Scores for the given rows, each from a model that knew only what had happened by then."""
    p = data.cfg.model_params(horizon)
    walk = walk_forward(data, horizon, p["half_life_years"], p["lambda_rel"], date.min, date.max, rows)
    return walk.scores, walk.errors


def decider(data: Dataset, strategy: str, rows: list[int], root: Path) -> Decide:
    if strategy in ("S0", "S1"):
        return {"S0": s0, "S1": s1}[strategy](data.market, data.cfg)
    scores, errors = model_scores(data, rows)
    veto = Veto(Bear(data.market), data.cfg, data.members.on, scores, errors, load_blocklist(root / "config/blocklist.csv"))
    return s2(data.market, data.cfg, scores, veto)


def decision_rows(data: Dataset, strategy: str, start: int, end: int) -> list[int]:
    if strategy in ("S0", "S1"):
        return list(range(start, end + 1))
    return data.decision_rows(start, end)


# --- where accounts are kept ------------------------------------------------------------------
def file_of(root: Path, account: str) -> Path:
    return root / (f"state/{account}.json" if account in ACCOUNTS else f"state/accounts/{account}.json")


def opened(root: Path) -> list[str]:
    """The accounts you have opened yourself."""
    return sorted(p.stem for p in (root / "state/accounts").glob("*.json"))


def started(root: Path) -> list[str]:
    return [a for a in ACCOUNTS if file_of(root, a).exists()] + opened(root)


def strategy_of(root: Path, account: str) -> str:
    return ACCOUNTS.get(account) or json.loads(file_of(root, account).read_text())["strategy"]


def _rules(data: Dataset, account: str, saved: dict | None) -> tuple[Dataset, str, float]:
    """The account's own settings, strategy and starting money."""
    if account in ACCOUNTS:
        a, strategy = data.cfg.account, ACCOUNTS[account]
        return data, strategy, {"S1": a.paper_s1_cash, "S2": a.paper_s2_cash}[strategy]
    return data.with_settings(data.cfg.put_back(saved["settings"])), saved["strategy"], saved["cash"]


# --- opening one, and moving it forward ---------------------------------------------------------
def open_account(data: Dataset, name: str, strategy: str, cash: float, root: Path, opened_at: str) -> Engine:
    """A new account that chooses now, after the close of the newest finished day, and buys at the next open."""
    if name in ACCOUNTS or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,30}", name):
        raise ValueError(f'"{name}" can\'t be used as a name. Use small letters, digits, - and _, and not a name of the plan\'s accounts')
    if file_of(root, name).exists():
        raise ValueError(f"the account {name} is already running. Open a new one under another name")
    if strategy not in STRATEGIES or cash <= 0:
        raise ValueError(f"the strategy must be one of {', '.join(STRATEGIES)}, and the money more than zero")
    m, end = data.market, len(data.market.days) - 1
    e = Engine(m, data.cfg, decider(data, strategy, [end], root), cash, safety=strategy == "S2")
    e.plan(end)
    day = m.days[end].isoformat()
    write_json(file_of(root, name), {"account": name, "strategy": strategy, "cash": cash, "opened_at": opened_at, "started": day,
                                     "last_day": day, "actions": [], "history": [[day, round(e.equity, 2)]], "engine": e.state(),
                                     "settings": data.cfg.to_dict()})
    return e


def advance(data: Dataset, account: str, root: Path, actions: list[Action], live: bool = False) -> tuple[Engine, dict]:
    """The account brought up to the newest day, and what its file should then say. Nothing is saved.

    `live` means that the newest day is still going on. Its prices then fill the morning's orders and
    value the shares, but nothing is chosen from them: that waits for the close."""
    m, end, path = data.market, len(data.market.days) - 1, file_of(root, account)
    saved = json.loads(path.read_text()) if path.exists() else None
    data, strategy, cash = _rules(data, account, saved)
    first = m.row[date.fromisoformat(saved["last_day"])] if saved else end
    # The plan's S2 account does nothing until its first decision day.
    rows = decision_rows(data, strategy, first, end - 1 if live else end)
    e = Engine(m, data.cfg, decider(data, strategy, rows, root), cash, safety=strategy == "S2")
    if saved is None:
        if rows and rows[-1] == end:
            e.plan(end)
        day = m.days[end].isoformat()
        return e, {"account": account, "started": day, "last_day": day, "actions": [], "history": [[day, round(e.equity, 2)]], "engine": e.state()}
    e.restore(saved["engine"])
    done, history = list(saved["actions"]), list(saved["history"])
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
        history.append([m.days[i].isoformat(), round(e.equity, 2)])
    return e, {**saved, "last_day": m.days[end].isoformat(), "actions": done, "history": history, "engine": e.state()}


def step(data: Dataset, account: str, root: Path, actions: list[Action]) -> Engine:
    """Bring one account up to the newest day. Safe to run twice: days already done are skipped."""
    e, doc = advance(data, account, root, actions)
    write_json(file_of(root, account), doc)
    return e


# --- looking at them ------------------------------------------------------------------------------
def rupees(x: float) -> str:
    """₹1,00,000, with the commas where India puts them."""
    digits = f"{abs(x):.0f}"
    head, tail = digits[:-3], digits[-3:]
    while head:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return f"{'−' if x < 0 and digits != '0' else ''}₹{tail}"


def _gain(x: float) -> str:
    return ("+" if x >= 0 else "") + rupees(x)


def _share(x: float) -> str:
    return f"{x:+.2%}".replace("-", "−")


def describe(e: Engine, doc: dict, live: str | None = None) -> str:
    """One account in plain words: its value, what it holds, and what it will do at the next open.
    `live` says when the prices are from, if the day is not over yet."""
    m, days, strategy = e.m, doc["history"], doc.get("strategy") or ACCOUNTS[doc["account"]]
    i, cash = m.row[date.fromisoformat(doc["last_day"])], days[0][1]
    before = days[-2][1] if len(days) > 1 else days[-1][1]
    out = [f"{doc['account']}: {STRATEGIES[strategy]}. Started after the close on {doc['started']} with {rupees(cash)}",
           f"  Worth {rupees(e.equity)} {live or 'after the close on ' + doc['last_day']}: {_gain(e.equity - cash)} ({_share(e.equity / cash - 1)}) in all, {_gain(e.equity - before)} on the day"]
    if e.ledger.positions:
        out.append(f"  {'holds':12s}{'shares':>7s}{'bought at':>12s}{'now':>12s}{'profit or loss':>16s}")
        close = {c: float(m.last_close[i, m.col[c]]) for c in e.ledger.positions}
        gain = {c: (close[c] - p.avg_price) * p.qty - p.buy_charges for c, p in e.ledger.positions.items()}
        for c in sorted(gain, key=lambda c: -gain[c]):
            p = e.ledger.positions[c]
            out.append(f"  {c:12s}{p.qty:7d}{p.avg_price:12,.2f}{close[c]:12,.2f}{_gain(gain[c]):>16s}")
        out.append(f"  Cash {rupees(e.ledger.cash)}. {len(e.ledger.trades)} trades finished, together {_gain(sum(t.pnl for t in e.ledger.trades))}")
    missed = [c for d, c in e.skipped if d.isoformat() == doc["last_day"]]
    if missed:
        waiting = {o.cid for o in e.orders}
        out.append(f"  Not bought: {', '.join(missed)}. The opening price was above the limit, or there was no normal trading. "
                   + ("It tries again at the next open" if waiting & set(missed) else "That was the last try"))
    if e.orders and not live:
        out.append("  At the next market open it will:")
        for o in e.orders:
            top = f", but not above {e.limit(o):,.1f}" if o.side == "BUY" and e.cfg.fills.use_limits else ""
            out.append(f"    {o.side.lower():4s} {o.qty:4d} {o.cid:11s} about {rupees(o.qty * o.ref):>8s}{top}")
    return "\n".join(out)


def recorded(data: Dataset, account: str, root: Path) -> tuple[Engine, dict]:
    """An account exactly as it was last saved."""
    doc = json.loads(file_of(root, account).read_text())
    own, _, cash = _rules(data, account, doc)
    return Engine(data.market, own.cfg, lambda *a: [], cash).restore(doc["engine"]), doc


def report(data: Dataset, account: str, root: Path) -> dict:
    """The account next to a backtest over the same days. Gate C needs them within 0.5%."""
    m, saved = data.market, json.loads(file_of(root, account).read_text())
    data, strategy, cash = _rules(data, account, saved)
    a, b = m.row[date.fromisoformat(saved["started"])], m.row[date.fromisoformat(saved["last_day"])]
    rows = decision_rows(data, strategy, a, b)
    if account not in ACCOUNTS:                                  # it chose on its first day, whatever day that was
        rows = sorted({a, *rows})
    e = Engine(m, data.cfg, decider(data, strategy, rows, root), cash, safety=strategy == "S2")
    if rows and rows[0] == a:
        e.plan(a)
    for i in range(a + 1, b + 1):
        e.step(i, i in set(rows))
    paper = saved["engine"]["equity"]
    ledger = Ledger.from_state(saved["engine"]["ledger"], data.cfg)
    return {"account": account, "from": saved["started"], "to": saved["last_day"], "paper": round(paper, 2),
            "backtest": round(e.equity, 2), "difference": float(paper / e.equity - 1), "within_gate_c": bool(abs(paper / e.equity - 1) <= 0.005),
            "round_trips": len(ledger.trades), "estimated_tax": metrics.after_tax(ledger.fills, data.cfg),
            "rebalances": len(rows)}
