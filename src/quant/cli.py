"""The `quant` command. Run `quant --help`, or `quant <group> --help`.

Exit codes: 0 fine, 1 a problem to fix, 2 stale prices (nothing new was written), 3 the STOP file exists.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Collection
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from . import ETF
from .config import Config, parse_date

IST = ZoneInfo("Asia/Kolkata")
SESSION_OVER = 18          # 6 PM, after the closing auction and the data vendors' updates
OPENS, CLOSES = (9, 15), (15, 30)


def now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


class Project:
    """The folder the command runs in, with the pieces most commands need."""

    def __init__(self, root: Path, changes: dict[str, object]):
        self.root = root
        self.cfg = Config.load(root / "config/default.toml").with_values(changes)

    def store(self):
        from .store import Store
        return Store(self.root / "data/bars")

    def calendar(self):
        from .calendar import Calendar
        return Calendar.load(list(self.store().bars(ETF)["date"]), self.root / "config")

    def data(self, end: date):
        from .dataset import open_dataset
        return open_dataset(self.cfg, end, self.root)

    def index(self, market):
        from .dataset import index_closes
        return index_closes(self.cfg, market, self.root)

    def ids(self):
        from .ids import CompanyIds
        return CompanyIds.load(self.root / "vendor/pit-universe")

    def actions(self):
        from .actions import load_actions
        return load_actions(self.root / "state/corporate_actions.csv")

    def checked_jumps(self) -> set[tuple[str, date]]:
        """Splits, demergers and real crashes that are already in config/corporate_events.csv."""
        from .community import load_events
        return {(c, e["date"]) for c, rows in load_events(self.root / "config/corporate_events.csv").items() for e in rows}

    def expected(self) -> date:
        """The newest day whose session is over, from the exchange calendar."""
        t = now()
        return self.calendar().last_completed(t.date(), t.hour >= SESSION_OVER)


def read_token(root: Path) -> None:
    """Find the Upstox token in .env when a command is typed by hand, as ops/daily.sh does for the daily job."""
    path = root / ".env"
    if os.environ.get("UPSTOX_TOKEN") or not path.exists():
        return
    for line in path.read_text().splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "UPSTOX_TOKEN":
            os.environ["UPSTOX_TOKEN"] = value.strip().strip("'\"")


# --- data -------------------------------------------------------------------------------------
def data_update(p: Project, a=None) -> int:
    """The newest prices, from the source named in the settings."""
    ways = {"community": [data_import], "upstox": [data_sync], "community+upstox": [data_import, data_top_up]}
    if p.cfg.data.source not in ways:
        raise ValueError(f'data.source must be one of: {", ".join(ways)}. It is "{p.cfg.data.source}"')
    for way in ways[p.cfg.data.source]:
        if code := way(p, argparse.Namespace(end=None, all=False)):
            return code
    return 0


def data_top_up(p: Project, a) -> int:
    """Add the finished days that the free files don't have yet."""
    from .universe import Universe
    from .upstox import Upstox, top_up
    u, end = Universe(p.root / f"vendor/pit-universe/{p.cfg.data.universe}.csv"), p.expected()
    # Last month's members too, because a share that has just left the index must still be sold at a real price.
    cids = sorted({*u.members(end), *u.members(end.replace(day=1) - timedelta(days=1))})
    for note in top_up(Upstox(pause=0.25), p.store(), p.ids(), cids, end, p.checked_jumps()):
        print(f"Note: {note}")
    print(f"With Upstox's newest days, prices now end on {p.store().bars(ETF)['date'].iloc[-1]}")
    return 0


def data_import(p: Project, a) -> int:
    from .community import import_community
    from .universe import Universe
    cids = Universe(p.root / f"vendor/pit-universe/{p.cfg.data.universe}.csv").everyone()
    extra = [] if p.cfg.data.universe == "NIFTY50" else ["NIFTY 500"]
    print(f"Downloading {len(cids)} companies. This takes about {max(len(cids) // 300, 1)} minute(s).")
    missing = import_community(p.store(), [*cids, *extra], p.cfg.data.start, p.root / "config/corporate_events.csv",
                               p.root / "vendor/community_removed.json", p.root / "state/corporate_actions.csv")
    print(f"Done. Newest day: {p.store().bars(ETF)['date'].iloc[-1]}. Not available: {', '.join(missing) or 'none'}")
    return 0


def data_sync(p: Project, a) -> int:
    from .universe import Universe
    from .upstox import Upstox, sync
    u = Universe(p.root / f"vendor/pit-universe/{p.cfg.data.universe}.csv")
    end = parse_date(a.end) if a.end else (p.expected() if p.store().has(ETF) else now().date() - timedelta(days=1))
    cids = u.everyone() if a.all or not p.store().has(ETF) else u.members(end)
    for note in sync(Upstox(), p.store(), p.ids(), cids, parse_date(p.cfg.data.start), end, p.root / "state/corporate_actions.csv"):
        print(note)
    return 0


def data_verify(p: Project, a) -> int:
    from .quality import check
    from .universe import Universe
    store, u = p.store(), Universe(p.root / f"vendor/pit-universe/{p.cfg.data.universe}.csv", 400)
    issues, dates = [], {}
    for c in [ETF, *u.everyone()]:
        if store.has(c):
            bars = store.bars(c)
            dates[c] = set(bars["date"])
            issues += check(c, bars)
    known = p.checked_jumps()
    issues = [q for q in issues if (q.cid, q.day) not in known]
    table = pd.DataFrame([vars(q) for q in issues], columns=["cid", "day", "kind", "value"])
    table.to_csv(p.root / "data/quality.csv", index=False)
    need = have = 0
    for y, m in u.months():
        month = {d for d in dates[ETF] if (d.year, d.month) == (y, m)}
        for c in u.members(date(y, m, 1)):
            need += len(month)
            have += len(dates.get(c, set()) & month)
    share, floor = (have / need if need else 0.0), 0.98 if p.cfg.data.universe == "NIFTY50" else 0.95
    print(table["kind"].value_counts().to_string() if len(table) else "No odd bars.")
    print(f"Coverage: {share:.2%} of member days have a bar ({floor:.0%} needed). Details: data/quality.csv")
    gaps = table[table["kind"].isin(["gap", "bad_bar"])]
    if len(gaps):
        print("Look at these. A gap is usually a split or demerger missing from config/corporate_events.csv:")
        print(gaps.to_string(index=False))
    return 0 if share >= floor and gaps.empty else 1


def data_confirm(p: Project, a) -> int:
    from .actions import confirm
    print(f"Confirmed {confirm(p.root / 'state/corporate_actions.csv', a.company)} change(s) for {a.company}")
    return 0


def universe_update(p: Project, a) -> int:
    """Fetch newer membership lists. Company IDs that already exist are kept."""
    import csv
    import io

    import requests

    from .universe import compare
    ids, folder, clean = p.ids(), p.root / "vendor/pit-universe", True
    for name in ("NIFTY50", "NIFTY100", "NIFTY500"):
        r = requests.get(f"https://raw.githubusercontent.com/marketcalls/india-index-pit-universe/{a.ref}/{a.folder}{name}.csv", timeout=60)
        r.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(r.text)))
        known = {i for c in ids.all() for i in ids.isins(c)}
        fresh = {}
        for x in rows:
            if x["isin"] in known:
                x["current_symbol"] = ids.cid(x["isin"])
            elif x["isin"] and x["is_extra"] != "True":          # extra lines are not members
                fresh[x["isin"]] = x["symbol"]
        new = folder / f"{name}.new.csv"
        with open(new, "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
        changes = compare(folder / f"{name}.csv", new)
        clean = clean and not changes
        newcomers = ", ".join(f"{symbol} ({isin})" for isin, symbol in fresh.items()) or "none"
        print(f"{name}: newest month {rows[-1]['date']}. Past months changed: {changes or 'none'}. New ISINs: {newcomers}")
        if a.accept:
            new.replace(folder / f"{name}.csv")
    if not a.accept:
        print("Nothing was replaced. Check the new ISINs (a new ISIN can be an old company), then run it again with --accept.")
    return 0 if clean else 1


# --- every day ----------------------------------------------------------------------------------
def rank(p: Project, a) -> int:
    from .rankings import StaleData, rank_final, rank_preview
    if a.mode == "preview":
        return _preview(p)
    day = parse_date(a.asof) if a.asof else p.expected()
    try:
        r = rank_final(p.data(day), p.root, day, p.ids())
    except StaleData as e:
        print(f"Stale: {e}. The last good ranking stays, marked as stale.")
        return 2
    print(r.table.head(10).to_string(index=False))
    print(f"Written: rankings/{r.day}.csv and .json. Status: {r.doc['horizons']['1m']['status']}")
    return 0


def _preview(p: Project) -> int:
    from .rankings import rank_preview
    r = rank_preview(with_today(p), p.root, p.ids())
    print(r.table.head(10).to_string(index=False))
    print(f"Preview only. Written: rankings/preview/{r.day}.csv")
    return 0


def with_today(p: Project, only: Collection[str] | None = None):
    """The stored days plus today's bars, held in memory only. Nothing is saved.

    Today must be over. The one exception is `only`, a live look at an account: those shares alone get
    today's prices so far, to fill its orders and value it. They are never ranked, learned or chosen from."""
    from .dataset import Dataset
    from .store import Market
    from .universe import Universe
    from .upstox import Upstox, etf_key, follow
    t, cal, store = now(), p.calendar(), p.store()
    today, last = t.date(), store.bars(ETF)["date"].iloc[-1]
    if only is not None and ((t.hour, t.minute) < OPENS or not cal.is_trading_day(today)):
        raise RuntimeError("there are no live prices now. The market opens at 9:15 AM on trading days")
    if only is None and (t.hour < SESSION_OVER or not cal.is_trading_day(today)):
        raise RuntimeError("today's prices can be used only after 6 PM on a trading day. A half-finished day is never ranked")
    if last == today:
        return p.data(today)
    if last != cal.prev_day(today):
        raise RuntimeError(f"stored prices end on {last}, so a day is missing before today. Run `quant data update` first")
    u, ids, api, known = Universe(p.root / f"vendor/pit-universe/{p.cfg.data.universe}.csv"), p.ids(), Upstox(pause=0.25), p.checked_jumps()
    frames = {c: store.bars(c, parse_date(p.cfg.data.start)) for c in [ETF, *u.everyone()] if store.has(c)}
    for c in dict.fromkeys([ETF, *(u.members(today) if only is None else sorted(only))]):
        if c not in frames:
            continue
        bar = api.today(etf_key() if c == ETF else f"NSE_EQ|{ids.isins(c)[-1]}")
        new, why = follow(frames[c], bar[bar["date"] == today], {d for x, d in known if x == c}, shared=False)
        if why:
            print(f"Note: {c}: {why}")
        elif len(new):
            frames[c] = pd.concat([frames[c], new], ignore_index=True)
    return Dataset(Market(list(frames[ETF]["date"]), frames), cal, u, p.cfg)


def learned(p: Project, a) -> int:
    """What each model has learned from, up to the newest stored day. Dates and counts, never results."""
    from .dataset import Learner
    data = p.data(parse_date(a.asof) if a.asof else now().date())
    days, last, rows = data.market.days, len(data.market.days) - 1, []
    for h, name, steps in (("1d", "day", "every day"), ("1w", "week", "week-ends"), ("1m", "month", "month-ends"), ("1y", "year", "month-ends")):
        k = p.cfg.model_params(h)
        m = Learner(data, h, k["half_life_years"], k["lambda_rel"])
        m.learn_upto(last)
        got = [row for row, _ in m.log]
        rows.append({"model": name, "learns from": "every day" if m.daily else steps, "lessons": len(got),
                     "first day": days[got[0]] if got else "none yet", "newest day": days[got[-1]] if got else "none yet",
                     "its result came in": days[data.known_at(h, got[-1], m.daily)] if got else ""})
    print(f"Prices end on {days[-1]}. What each model has learned from by then:\n")
    print(pd.DataFrame(rows).to_string(index=False))
    print("\nA lesson is one day's choice together with what happened next. The newest days are missing only because\n"
          "their result does not exist yet: a month-long result needs 21 trading days. S2 trades on the month model.")
    return 0


def paper_start(p: Project, a) -> int:
    """Open a virtual account. It chooses now, from finished days only, and buys at the next market open."""
    from .paper import advance, describe, open_account
    from .rankings import StaleData, check_fresh
    from .signal import write_paper_orders
    day = p.expected()
    data = p.data(day)
    try:
        check_fresh(data, day)
    except StaleData as e:
        print(f"Stale: {e}. Run `quant data update` first. No account was opened.")
        return 2
    e = open_account(data, a.name, a.strategy, a.cash, p.root, now().isoformat(timespec="minutes"))
    path = write_paper_orders(p.root, a.name, a.strategy, e, data, {})
    print(describe(*advance(data, a.name, p.root, [])))
    print(f"\nWritten: {path.relative_to(p.root)}. This is pretend money, and nothing was sent to any broker.")
    return 0


def paper_show(p: Project, a) -> int:
    """The virtual accounts in plain words. Looking never moves them."""
    from .paper import advance, describe, recorded, started
    names = started(p.root)
    if not names:
        print("There is no virtual account yet. Open one with: quant paper start NAME --strategy S2 --cash 100000")
        return 1
    if a.live:
        return _watch(p, names, a.every)
    data = with_today(p) if a.today else p.data(now().date())
    for name in names:
        print(describe(*(advance(data, name, p.root, p.actions()) if a.today else recorded(data, name, p.root))) + "\n")
    if a.today:
        print("This is a look with today's closing prices. It is not recorded: `quant paper step` does that once the day is stored.")
    return 0


def _watch(p: Project, names: list[str], every: int | None) -> int:
    """The accounts at the latest prices while the market is open. With `every`, again and again until it closes."""
    from .paper import advance, describe
    from .upstox import UpstoxError
    actions, finished = p.actions(), p.data(now().date())
    needed = set()                                      # what each account holds or is about to buy after the finished days
    for name in names:
        e, _ = advance(finished, name, p.root, actions)
        needed |= {*e.ledger.positions, *(o.cid for o in e.orders)}
    try:
        while True:
            t = now()
            is_open = (t.hour, t.minute) < CLOSES
            if every and sys.stdout.isatty():
                print("\033[2J\033[H", end="")          # start again at the top of the screen
            try:
                data = with_today(p, needed)
                when = f"at {t:%H:%M} on {t.date()}, with the market {'open' if is_open else 'closed'}"
                for name in names:
                    print(describe(*advance(data, name, p.root, actions, live=True), when) + "\n")
                print("A live look with pretend money. It is not recorded, and no share is chosen before the day is over.")
            except UpstoxError as why:
                if not every:
                    raise
                print(f"{t:%H:%M}: {why}. Trying again")
            if not every or not is_open:
                return 0
            print(f"Next look in {every} seconds. Press Ctrl+C to stop.", flush=True)
            time.sleep(every)
    except KeyboardInterrupt:
        print("\nStopped looking. The accounts are unchanged.")
        return 0


def paper_step(p: Project, a) -> int:
    from .paper import ACCOUNTS, NeedsYou, opened, step, strategy_of
    from .signal import write_paper_orders
    names = opened(p.root) if getattr(a, "mine", False) else [*ACCOUNTS, *opened(p.root)]
    if not names:
        print("You have not opened an account yet. Open one with: quant paper start NAME --strategy S2 --cash 100000")
        return 1
    day = parse_date(a.asof) if a.asof else p.expected()
    data = p.data(day)
    if data.market.days[-1] != day:
        print(f"Stale: prices end on {data.market.days[-1]}, not {day}. No order files were written.")
        return 2
    for account in names:
        try:
            e = step(data, account, p.root, p.actions())
        except NeedsYou as why:
            print(f"{account}: {why}")
            return 1
        path = write_paper_orders(p.root, account, strategy_of(p.root, account), e, data, {})
        print(f"{account}: ₹{e.equity:,.2f}, {len(e.ledger.positions)} holdings, {len(e.orders)} orders in {path.relative_to(p.root)}")
    return 0


def paper_report(p: Project, a) -> int:
    from .paper import report, started
    names = started(p.root)
    if not names:
        print("There is no paper account yet. Start both with: quant paper step")
        return 1
    data = p.data(parse_date(a.asof) if a.asof else p.expected())
    for account in names:
        print(json.dumps(report(data, account, p.root), indent=2))
    return 0


def desk(p: Project, a) -> int:
    from .bear import Bear
    from .desk import desk_day, write_desk
    from .gates import load_gates
    from .ids import CompanyIds
    from .rankings import check_fresh, learners, make_ranking
    day = parse_date(a.asof) if a.asof else p.expected()
    data = p.data(day)
    missing, i = check_fresh(data, day), len(data.market.days) - 1
    gates = load_gates(p.root / "research/gates.json")
    models = learners(data, i, p.root / "state/models" / p.cfg.model.tag)
    r = make_ranking(data, i, "final", models, CompanyIds.load(p.root / "vendor/pit-universe"), gates, missing)
    d = desk_day(data.market, i, data.members.on(i), r.scores["1m"], r.errors["1m"], Bear(data.market), p.cfg)
    orders = p.root / f"signals/paper_s2/{day}.json"
    todo = json.loads(orders.read_text())["orders"] if orders.exists() else []
    path = write_desk(p.root, day, d, r.table, todo, r.doc["warnings"], r.doc["horizons"]["1m"]["status"])
    print(path.read_text())
    return 0


def signal(p: Project, a) -> int:
    from .accounts import RealAccount
    from .gates import load_gates
    from .signal import write_real_orders
    day = p.expected()
    data = p.data(day)
    if data.market.days[-1] != day:
        print(f"Stale: prices end on {data.market.days[-1]}, not {day}. No order file was written.")
        return 2
    state = RealAccount(p.root / "state/real_ledger.csv", p.cfg).load(data.market, day, p.actions())
    path = write_real_orders(p.root, state, data, load_gates(p.root / "research/gates.json"), {})
    print(path.read_text())
    return 0


def daily(p: Project, a) -> int:
    """The scheduled job. Each step must succeed before the next one runs."""
    if (p.root / "STOP").exists():
        print("The STOP file exists, so nothing was run.")
        return 3
    try:
        p.calendar().days(now().date(), now().date() + timedelta(days=40))
    except ValueError as e:
        print(f"Warning: {e}")
    if a.when == "evening":
        return rank(p, argparse.Namespace(mode="preview", asof=None))
    none = argparse.Namespace(mode="final", asof=None)
    steps = [data_update, rank, paper_step, desk] + ([signal] if (p.root / "state/real_ledger.csv").exists() else [])
    for step in steps:
        code = step(p, none)
        if code:
            return code
    return 0


# --- the real account -------------------------------------------------------------------------
def real(p: Project, a) -> int:
    from .accounts import RealAccount
    account = RealAccount(p.root / "state/real_ledger.csv", p.cfg)
    if a.what == "deposit":
        account.deposit(a.amount, parse_date(a.date))
    elif a.what == "withdraw":
        account.withdraw(a.amount, parse_date(a.date))
    elif a.what == "fill":
        account.fill(a.symbol, a.side, a.qty, a.price, parse_date(a.date), a.reference)
    m = p.data(now().date()).market
    s = account.load(m, m.days[-1], p.actions())
    print(f"On {m.days[-1]}: cash ₹{s.cash:,.2f}, equity ₹{s.equity:,.2f}, growth {s.growth - 1:+.2%}, below peak {s.drawdown:.2%}")
    for c, q in s.ledger.holdings().items():
        print(f"  {q} {c}")
    if s.slippage is not None:
        print(f"Average slippage: {s.slippage:.3%} (the backtest assumes {p.cfg.fills.slippage:.3%})")
    return 0


# --- research -----------------------------------------------------------------------------------
def research_grid(p: Project, a) -> int:
    from .research import Trials, grid
    data = p.data(p.cfg.dev_end)
    out = grid(data, p.cfg, p.index(data.market), Trials(p.root / "research/trials.csv"), now(), p.cfg.account.paper_s2_cash)
    print(out[["horizon", "half_life", "lambda", "mean_ic", "ic_tstat", "s2_cagr", "s2_active_sharpe"]].round(4).to_string(index=False))
    return 0


def research_trial(p: Project, a) -> int:
    from .research import Trials, trial
    if not a.set and not a.changes:
        print("Name the changed setting, for example --set exits.enabled=true")
        return 1
    data = p.data(p.cfg.dev_end)
    out = trial(data, p.cfg, a.horizon, a.proposal, a.what, p.index(data.market), Trials(p.root / "research/trials.csv"), now(),
                p.cfg.account.paper_s2_cash)
    print(json.dumps({k: round(float(v), 4) for k, v in out.items()}, indent=2))
    return 0


def research_scout(p: Project, a) -> int:
    from .research import Trials, scout_study
    out = scout_study(p.data(p.cfg.dev_end), p.cfg, a.proposal, Trials(p.root / "research/trials.csv"), now())
    print(json.dumps({k: round(float(v), 5) for k, v in out.items()}, indent=2))
    return 0


def research_compare(p: Project, a) -> int:
    """S0, S1, S2 and plain comparisons over the development years. Changes no setting, so it is not a trial."""
    from . import metrics
    from .research import backtest_etf, backtest_s2, equal_weight, momentum_scores, s2_walk, summary
    cfg, data = p.cfg, p.data(p.cfg.dev_end)
    index, m, cash = p.index(data.market), data.market, p.cfg.account.paper_s2_cash
    _, scores = s2_walk(data, cfg, date.min, cfg.dev_end)
    start, end = min(scores), len(m.days) - 1
    first = max(i for i, d in enumerate(m.days) if d < date(2015, 1, 1))
    runs = {f"S2 since {m.days[start]}": backtest_s2(data, cfg, scores, cash),
            "S2 with safety rules": backtest_s2(data, cfg, scores, cash, safety=True),
            "S2 rules, plain momentum": backtest_s2(data, cfg, momentum_scores(data, sorted(scores)), cash),
            "S0 same years": backtest_etf(data, cfg, "S0", start, cash), "S1 same years": backtest_etf(data, cfg, "S1", start, cash),
            f"S0 since {m.days[first]}, ₹10,000": backtest_etf(data, cfg, "S0", first, 10_000.0),
            f"S1 since {m.days[first]}, ₹10,000": backtest_etf(data, cfg, "S1", first, 10_000.0)}
    rows = {name: summary(r, index, cfg) for name, r in runs.items()}
    for name, e in (("Index (price)", index.iloc[start:end + 1]), ("Every member equally, no costs", equal_weight(data, start, end))):
        rows[name] = {"cagr": metrics.cagr(e), "sharpe": metrics.sharpe(e, cfg.metrics.risk_free_annual), "max_drawdown": metrics.max_drawdown(e)}
    table = pd.DataFrame(rows).T[["cagr", "sharpe", "max_drawdown", "active_sharpe", "trades", "win_rate", "charges"]]
    print(table.round(3).to_string())
    return 0


def research_s1_trades(p: Project, a) -> int:
    """For Gate A: S1's trades with limits off, as TradingView would make them. Development years only."""
    from .research import backtest_etf
    data = p.data(p.cfg.dev_end)
    first = max(i for i, d in enumerate(data.market.days) if d < date(2015, 1, 1))
    r = backtest_etf(data, p.cfg.with_values({"fills.use_limits": False, "fills.slippage": 0.0}), "S1", first, 100_000.0)
    out = pd.DataFrame([{"bought": t.buy_day, "buy_price": round(t.buy_price, 2), "sold": t.sell_day,
                         "sell_price": round(t.sell_price, 2), "qty": t.qty} for t in r.trades])
    out.to_csv(p.root / "research/s1_trades.csv", index=False)
    print(out.to_string(index=False))
    print("Written: research/s1_trades.csv. Compare the dates and prices with TradingView's List of trades.")
    return 0


def holdout(p: Project, a) -> int:
    from .gates import load_gates, passed
    from .research import Trials, gate_b1, gate_b2, open_holdout
    from .files import write_json
    a0, b0 = p.cfg.holdout
    needs = "A" if a.which == "s1" else None
    if needs and not passed(load_gates(p.root / "research/gates.json"), needs):
        print("Gate A has not passed. Match S1 with TradingView first.")
        return 1
    if a.which == "s2" and p.cfg.data.universe != "NIFTY500":
        print("The holdout is saved for the NIFTY 500 model. NIFTY 50 models are never tested on it.")
        return 1
    data = p.data(b0)
    log = p.root / "research/holdout_log.csv"
    if a.which == "s1":
        open_holdout("S1", p.cfg, a.open_holdout, now(), log)
        out = gate_b1(data, p.cfg, a0, b0, p.cfg.account.paper_s1_cash)
    else:
        rows = [r for r in Trials(p.root / "research/trials.csv").read() if r["horizon"] == "1m" and r["metric"] == "s2_active_sharpe"]
        rates = pd.Series([float(r["value"]) / 12 ** 0.5 for r in rows])
        open_holdout("S2-NIFTY500", p.cfg, a.open_holdout, now(), log)
        out = gate_b2(data, p.cfg, p.index(data.market), a0, b0, p.cfg.account.paper_s2_cash, len(rows), float(rates.var()))
    write_json(p.root / f"research/holdout_{a.which}.json", json.loads(json.dumps(out, default=lambda x: x.item())))
    print(json.dumps(out, indent=2, default=lambda x: x.item()))
    print(f"Record it: quant gate {'B1' if a.which == 's1' else 'B2'} {'passed' if out['passed'] else 'failed'} --note \"...\"")
    return 0


def gate(p: Project, a) -> int:
    from .gates import set_gate
    set_gate(a.gate, a.status, a.note, now().date(), p.root / "research/gates.json")
    return 0


def kronos(p: Project, a) -> int:
    from . import kronos_adapter as K
    data = p.data(p.expected() if a.what == "forecast" else now().date())
    if a.what == "score":
        card = K.score_card(data.market, p.root, a.size)
        if not card["periods"]:
            print("No Kronos forecast has had its five trading days yet. Save them with: quant kronos forecast")
            return 1
        print(json.dumps(card, indent=2))
        return 0
    i = len(data.market.days) - 1
    f = K.forecast(K.load_predictor(a.size, p.root / "third_party/Kronos"), data.market, i, data.members.on(i), data.calendar)
    print(f.sort_values("score", ascending=False).head(10).round(4).to_string())
    print(f"Saved: {K.save_forecast(f, data.market.days[i], p.root, a.size).relative_to(p.root)}")
    return 0


# --- the simulator ----------------------------------------------------------------------------
def sim(p: Project, a) -> int:
    from .simexport import add_check, build_data, build_page, development_curves
    data = with_today(p) if a.today else p.data(parse_date(a.end) if a.end else now().date())
    last = data.market.days[-1]
    first = parse_date(a.start) if a.start else max(p.cfg.holdout[1] + timedelta(days=1), last - timedelta(days=75))
    free = "a volunteer's copy of NSE daily files (GitHub, eod2_data)"
    source = {"community": free, "upstox": "Upstox", "community+upstox": f"{free}, and Upstox for the newest days"}[p.cfg.data.source]
    doc = build_data(data, first, last, source)
    add_check(doc, data)
    dev = p.data(p.cfg.dev_end)
    doc["development"] = development_curves(dev, p.cfg.account.paper_s2_cash)
    out = build_page(doc, p.root / "sim", p.root / "vendor/lightweight-charts/lightweight-charts.standalone.production.js",
                     p.root / a.out)
    print(f"Written: {out}. Decisions from {doc['days'][doc['first']]} to {last}. Open it in a browser. Do not publish it: "
          "it contains price data.")
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="quant", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    top.add_argument("--root", default=".", help="the project folder")
    top.add_argument("--change", dest="changes", action="append", default=[], metavar="NAME=VALUE",
                     help="change a setting for this run, for example portfolio.n_hold=5")
    groups = top.add_subparsers(dest="group", required=True)

    def add(parent, name, run, help_, *args):
        s = parent.add_parser(name, help=help_)
        for flags, kw in args:
            s.add_argument(*flags, **kw)
        s.set_defaults(run=run)
        return s

    asof = (["--asof"], {"help": "use this day instead of the newest, YYYY-MM-DD"})
    g = groups.add_parser("data", help="prices").add_subparsers(dest="cmd", required=True)
    add(g, "update", data_update, "get the newest prices, from the source named in the settings")
    add(g, "import-community", data_import, "download the free weekly prices from GitHub")
    add(g, "sync", data_sync, "download from Upstox", (["--end"], {}), (["--all"], {"action": "store_true"}))
    add(g, "verify", data_verify, "look for odd bars and missing days")
    add(g, "confirm", data_confirm, "confirm a split you have checked", (["company"], {}))
    g = groups.add_parser("universe", help="index membership").add_subparsers(dest="cmd", required=True)
    add(g, "update", universe_update, "fetch newer membership lists", (["--accept"], {"action": "store_true"}),
        (["--ref"], {"default": "main"}), (["--folder"], {"default": "broad/snapshots/"}))
    add(groups, "rank", rank, "rank every member", (["--mode"], {"choices": ["final", "preview"], "default": "final"}), asof)
    add(groups, "learned", learned, "what each model has learned from, and up to which day", asof)
    g = groups.add_parser("paper", help="paper accounts").add_subparsers(dest="cmd", required=True)
    add(g, "start", paper_start, "open a virtual account that chooses its shares now", (["name"], {}),
        (["--strategy"], {"choices": ["S0", "S1", "S2"], "default": "S2"}), (["--cash"], {"type": float, "default": 100_000.0}))
    add(g, "show", paper_show, "what the virtual accounts hold, and what they made",
        (["--today"], {"action": "store_true", "help": "after 6 PM, look ahead with today's closing prices"}),
        (["--live"], {"action": "store_true", "help": "while the market is open, use the latest prices"}),
        (["--every"], {"type": int, "metavar": "SECONDS", "help": "with --live: look again and again until the market closes"}))
    add(g, "step", paper_step, "bring every virtual account up to date and write its orders", asof,
        (["--mine"], {"action": "store_true", "help": "only the accounts you opened yourself, not the plan's two"}))
    add(g, "report", paper_report, "compare paper with a backtest", asof)
    add(groups, "desk", desk, "the morning brief: scout, filter, model, bear, risk", asof)
    add(groups, "signal", signal, "the real account's order file")
    add(groups, "daily", daily, "everything, in order", (["when"], {"choices": ["morning", "evening"]}))
    g = groups.add_parser("real", help="record what you really did").add_subparsers(dest="what", required=True)
    for name in ("deposit", "withdraw"):
        add(g, name, real, name, (["--amount"], {"type": float, "required": True}), (["--date"], {"required": True}))
    add(g, "fill", real, "a completed order", (["--symbol"], {"required": True}), (["--side"], {"required": True, "choices": ["BUY", "SELL"]}),
        (["--qty"], {"type": int, "required": True}), (["--price"], {"type": float, "required": True}),
        (["--date"], {"required": True}), (["--reference"], {"type": float}))
    add(g, "status", real, "cash, holdings and growth")
    g = groups.add_parser("research", help="experiments on development data").add_subparsers(dest="cmd", required=True)
    add(g, "grid", research_grid, "the 28 fixed settings")
    add(g, "compare", research_compare, "S0, S1, S2 and plain comparisons")
    add(g, "trial", research_trial, "one changed setting", (["--proposal"], {"required": True}), (["--horizon"], {"default": "1m"}),
        (["--what"], {"required": True}), (["--set"], {"action": "append", "default": [], "metavar": "NAME=VALUE"}))
    add(g, "scout", research_scout, "do scout flags predict anything?", (["--proposal"], {"required": True}))
    add(g, "s1-trades", research_s1_trades, "S1's trades, to compare with TradingView (Gate A)")
    add(groups, "holdout", holdout, "open the locked years, once", (["which"], {"choices": ["s1", "s2"]}),
        (["--open-holdout"], {"action": "store_true"}))
    add(groups, "gate", gate, "record a gate result", (["gate"], {}), (["status"], {}), (["--note"], {"default": ""}))
    add(groups, "kronos", kronos, "the Kronos challenger", (["what"], {"choices": ["forecast", "score"]}),
        (["--size"], {"choices": ["mini", "small", "base"], "default": "small"}))
    g = groups.add_parser("sim", help="the simulator").add_subparsers(dest="cmd", required=True)
    add(g, "build", sim, "build simulator.html", (["--start"], {}), (["--end"], {}), (["--out"], {"default": "simulator.html"}),
        (["--today"], {"action": "store_true", "help": "after 6 PM, include today's finished prices without saving them"}))
    return top


def read_changes(pairs: list[str]) -> dict[str, object]:
    import tomllib
    out = {}
    for pair in pairs:
        name, _, value = pair.partition("=")
        try:
            out[name] = tomllib.loads(f"v = {value}")["v"]
        except tomllib.TOMLDecodeError:
            out[name] = value
    return out


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    read_token(Path(a.root))
    try:
        p = Project(Path(a.root), read_changes([*a.changes, *getattr(a, "set", [])]))
        return a.run(p, a)
    except (RuntimeError, PermissionError, FileNotFoundError, ValueError, KeyError) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
