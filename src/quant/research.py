"""Experiments. Every run is written to research/trials.csv, and the holdout stays shut.

There are two locks. Development runs load no data after `dev_end` at all, so they cannot
see the holdout even by mistake. Holdout runs go through `open_holdout`, which works once
for each strategy and leaves a record.
"""
from __future__ import annotations

import csv
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__, engine, metrics
from .bear import Bear, Veto
from .config import Config
from .dataset import Dataset, Learner
from .portfolio import Decide, s0, s1, s2
from .scout import scan

HALF_LIVES = (2.0, 5.0, 0.0)          # years; 0 is infinite
LAMBDAS = (0.01, 0.1, 1.0)
GRID_LIMIT = {"1d": 9, "1w": 9, "1m": 9, "1y": 1}
QUARTER_BUDGET = 20
COLUMNS = ["time", "commit", "proposal", "universe", "horizon", "config", "what", "metric", "value"]


class BudgetError(RuntimeError):
    pass


class HoldoutError(RuntimeError):
    pass


@dataclass
class Walk:
    scores: dict[int, pd.Series]      # by row
    errors: dict[int, pd.Series]      # one standard error of each score
    ic: pd.Series                     # rank IC on step dates whose result is known
    learner: Learner


def walk_forward(data: Dataset, horizon: str, half_life_years: float, lambda_rel: float, start: date, end: date,
                 rows: Sequence[int] | None = None, freeze_after: date | None = None, learn: str | None = None) -> Walk:
    """Score each decision row using only results that were known by then.

    `rows` defaults to the horizon's own step dates."""
    learner = Learner(data, horizon, half_life_years, lambda_rel, freeze_after=freeze_after, learn=learn)
    days, steps = data.market.days, set(data.steps[horizon])
    scores, errors, ic = {}, {}, {}
    for i in (data.steps[horizon] if rows is None else rows):
        if days[i] > end:
            break
        learner.learn_upto(i)
        if days[i] < start or not learner.ready:
            continue
        scores[i], errors[i] = learner.scores(i), learner.errors(i)
        if i in steps and (y := data.y(horizon, i)) is not None:
            ic[days[i]] = metrics.rank_ic(scores[i], y)
    return Walk(scores, errors, pd.Series(ic, dtype=float), learner)


def s2_walk(data: Dataset, cfg: Config, start: date, end: date,
            freeze_after: date | None = None) -> tuple[Walk, dict[int, pd.Series]]:
    """The month model's walk, and its scores on the days S2 decides. However often S2 decides,
    the rank IC uses month-ends only, so that overlapping months can't flatter it."""
    p, decisions = cfg.model_params("1m"), data.decision_rows(0, len(data.market.days) - 1)
    walk = walk_forward(data, "1m", p["half_life_years"], p["lambda_rel"], start, end,
                        sorted({*decisions, *data.steps["1m"]}), freeze_after, p["learn"])
    return walk, {i: walk.scores[i] for i in decisions if i in walk.scores}


def summary(result: engine.Result, index: pd.Series, cfg: Config) -> dict[str, float]:
    eq = result.equity
    active = metrics.active_returns(eq, index.loc[eq.index[0]:eq.index[-1]])
    closed = [t for t in result.trades if t.qty]
    return {
        "cagr": metrics.cagr(eq), "sharpe": metrics.sharpe(eq, cfg.metrics.risk_free_annual),
        "max_drawdown": metrics.max_drawdown(eq), "vol": metrics.ann_vol(eq),
        "active_sharpe": float(active.mean() / active.std() * 12 ** 0.5) if active.std() > 0 else 0.0,
        "active_months": len(active), "active_skew": float(active.skew()), "active_kurtosis": float(active.kurt()) + 3,
        "trades": len(closed), "win_rate": float(np.mean([t.pnl > 0 for t in closed])) if closed else 0.0,
        "charges": sum(f.charges for f in result.fills), "end": float(eq.iloc[-1]),
    }


def backtest_s2(data: Dataset, cfg: Config, scores: dict[int, pd.Series], cash: float, end: date | None = None,
                safety: bool = False, vetoed: Callable[[int, str], bool] | None = None) -> engine.Result:
    rows = sorted(scores)
    last = len(data.market.days) - 1 if end is None else max(i for i, d in enumerate(data.market.days) if d <= end)
    return engine.run(data.market, cfg, s2(data.market, cfg, scores, vetoed), rows, rows[0], last, cash, safety)


def backtest_etf(data: Dataset, cfg: Config, which: str, start: int, cash: float, end: int | None = None) -> engine.Result:
    """S0 or S1 from the close of row `start`."""
    decide: Decide = {"S0": s0, "S1": s1}[which](data.market, cfg)
    last = len(data.market.days) - 1 if end is None else end
    return engine.run(data.market, cfg, decide, range(start, last + 1), start, last, cash)


def momentum_scores(data: Dataset, rows: Sequence[int]) -> dict[int, pd.Series]:
    """A plain comparison: rank by 12-month momentum, no model."""
    return {i: data.x(i)["mom_12_1"] for i in rows}


def equal_weight(data: Dataset, start: int, end: int) -> pd.Series:
    """Every member in equal parts, rebalanced monthly, with no costs."""
    m, value, out = data.market, 1.0, {data.market.days[start]: 1.0}
    marks = [start, *[i for i in data.month_ends if start < i <= end]]
    for a, b in zip(marks, [*marks[1:], end]):
        cols = [m.col[c] for c in data.members.on(a)]
        path = m.last_close[a + 1:b + 1, cols] / m.last_close[a, cols]
        for k, r in enumerate(np.nanmean(path, axis=1)):
            out[m.days[a + 1 + k]] = value * r
        value = out[m.days[b]] if b > a else value
    return pd.Series(out)


# --- the log ------------------------------------------------------------------------------
class Trials:
    def __init__(self, path: Path | str = "research/trials.csv"):
        self.path = Path(path)

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        with open(self.path, newline="") as f:
            return list(csv.DictReader(f))

    def configs(self, universe: str, horizon: str, proposal: str = "grid") -> set[str]:
        return {r["config"] for r in self.read()
                if (r["universe"], r["horizon"], r["proposal"]) == (universe, horizon, proposal)}

    def used_this_quarter(self, now: datetime) -> set[tuple[str, str]]:
        """Trials from the shared research budget, across all proposals."""
        q = (now.year, (now.month - 1) // 3)
        out = set()
        for r in self.read():
            t = datetime.fromisoformat(r["time"])
            if r["proposal"] != "grid" and r["metric"] != "refused" and (t.year, (t.month - 1) // 3) == q:
                out.add((r["horizon"], r["config"]))
        return out

    def check(self, cfg: Config, horizon: str, proposal: str, now: datetime) -> None:
        """Raise BudgetError if this trial would go over the limit. The refusal is logged."""
        key = cfg.hash()[:12]
        if proposal == "grid":
            seen = self.configs(cfg.data.universe, horizon)
            over = key not in seen and len(seen) >= GRID_LIMIT[horizon]
        else:
            used = self.used_this_quarter(now)
            over = (horizon, key) not in used and len(used) >= QUARTER_BUDGET
        if over:
            self.log(cfg, horizon, proposal, "over the limit", {"refused": 1.0}, now)
            raise BudgetError(f"the {horizon} limit for {'the grid' if proposal == 'grid' else 'this quarter'} is used up")

    def log(self, cfg: Config, horizon: str, proposal: str, what: str, values: dict[str, float], now: datetime) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.path.exists()
        with open(self.path, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(COLUMNS)
            for name, value in values.items():
                w.writerow([now.isoformat(timespec="seconds"), git_commit(), proposal, cfg.data.universe, horizon,
                            cfg.hash()[:12], what, name, f"{value:.6g}"])


def git_commit() -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or f"v{__version__}"
    except OSError:
        return f"v{__version__}"


def with_params(cfg: Config, horizon: str, half_life: float, lam: float) -> Config:
    return cfg.with_values({f"model.{horizon}.half_life_years": half_life, f"model.{horizon}.lambda_rel": lam})


def grid(data: Dataset, cfg: Config, index: pd.Series, trials: Trials, now: datetime, cash: float,
         start: date = date(2015, 1, 1)) -> pd.DataFrame:
    """The nine settings for 1d, 1w and 1m, and the single fixed one for 1y. Development data only."""
    if data.market.days[-1] > cfg.dev_end:
        raise HoldoutError(f"the grid may only see data up to {cfg.dev_end}")
    out = []
    for horizon in ("1d", "1w", "1m", "1y"):
        settings = [(0.0, 0.1)] if horizon == "1y" else [(h, lam) for h in HALF_LIVES for lam in LAMBDAS]
        for half_life, lam in settings:
            c = with_params(cfg, horizon, half_life, lam)
            trials.check(c, horizon, "grid", now)
            if horizon == "1m":
                walk, scores = s2_walk(data, c, start, cfg.dev_end)
            else:
                walk = walk_forward(data, horizon, half_life, lam, start, cfg.dev_end)
            values = {"mean_ic": walk.ic.mean(), "ic_tstat": metrics.tstat(walk.ic), "ic_count": len(walk.ic)}
            if horizon == "1m":
                values |= {f"s2_{k}": v for k, v in summary(backtest_s2(data, c, scores, cash), index, c).items()}
            trials.log(c, horizon, "grid", f"half_life={half_life:g} lambda={lam:g}", values, now)
            out.append({"horizon": horizon, "half_life": half_life, "lambda": lam, **values})
    return pd.DataFrame(out)


def trial(data: Dataset, cfg: Config, horizon: str, proposal: str, what: str, index: pd.Series, trials: Trials,
          now: datetime, cash: float, start: date = date(2015, 1, 1)) -> dict[str, float]:
    """One changed setting, tested on development data and charged to the quarter's budget of 20."""
    if data.market.days[-1] > cfg.dev_end:
        raise HoldoutError(f"trials may only see data up to {cfg.dev_end}")
    trials.check(cfg, horizon, proposal, now)
    p = cfg.model_params(horizon)
    if horizon == "1m":
        walk, scores = s2_walk(data, cfg, start, cfg.dev_end)
    else:
        walk = walk_forward(data, horizon, p["half_life_years"], p["lambda_rel"], start, cfg.dev_end, learn=p["learn"])
    values = {"mean_ic": walk.ic.mean(), "ic_tstat": metrics.tstat(walk.ic), "ic_count": len(walk.ic)}
    if horizon == "1m":
        veto = Veto(Bear(data.market), cfg, data.members.on, walk.scores, walk.errors) if cfg.desk.bear_veto else None
        result = backtest_s2(data, cfg, scores, cash, vetoed=veto)
        values |= {f"s2_{k}": v for k, v in summary(result, index, cfg).items()}
    trials.log(cfg, horizon, proposal, what, values, now)
    return values


def scout_study(data: Dataset, cfg: Config, proposal: str, trials: Trials, now: datetime,
                start: date = date(2015, 1, 1)) -> dict[str, float]:
    """Did flagged shares beat the rest over the next five days? Averaged by week, so that a
    busy week counts once."""
    if data.market.days[-1] > cfg.dev_end:
        raise HoldoutError(f"trials may only see data up to {cfg.dev_end}")
    trials.check(cfg, "1w", proposal, now)
    m, up, down = data.market, {}, {}
    for i, d in enumerate(m.days[:-6]):
        members = data.members.on(i)
        if d < start or not members:
            continue
        flags = scan(m, i, members, cfg).flags
        if not flags:
            continue
        cols = [m.col[c] for c in members]
        ahead = m.last_close[i + 5, cols] / m.O[i + 1, cols] - 1
        ahead = dict(zip(members, ahead - np.nanmean(ahead)))
        for f in flags:
            (up if f.move > 0 else down).setdefault(d.isocalendar()[:2], []).append(ahead[f.cid])
    values = {}
    for name, weeks in (("up", up), ("down", down)):
        means = [float(np.nanmean(v)) for v in weeks.values()]
        values |= {f"{name}_flags": sum(map(len, weeks.values())), f"{name}_next5d": float(np.nanmean(means)),
                   f"{name}_tstat": metrics.tstat(means)}
    trials.log(cfg, "1w", proposal, "scout flags, next five days against the other members", values, now)
    return values


# --- the holdout --------------------------------------------------------------------------
def open_holdout(what: str, cfg: Config, allow: bool, now: datetime,
                 path: Path | str = "research/holdout_log.csv") -> None:
    """Call this before any holdout result is worked out. It succeeds once per strategy, ever."""
    path = Path(path)
    if not allow:
        raise HoldoutError("the holdout is locked. Read Part 4 of QUANT_PLAN.md, then pass --open-holdout")
    if path.exists():
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                if r["what"] == what:
                    raise HoldoutError(f"{what} already used the holdout on {r['time']}. It can't be used twice")
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "commit", "what", "config"])
        w.writerow([now.isoformat(timespec="seconds"), git_commit(), what, cfg.hash()[:12]])


def gate_b1(data: Dataset, cfg: Config, start: date, end: date, cash: float) -> dict:
    """S1 must have both a smaller worst fall and a higher Sharpe than S0."""
    days = data.market.days
    a = max(i for i, d in enumerate(days) if d < start)
    b = max(i for i, d in enumerate(days) if d <= end)
    out = {}
    for which in ("S0", "S1"):
        r = backtest_etf(data, cfg, which, a, cash, b)
        out[which] = {"cagr": metrics.cagr(r.equity), "max_drawdown": metrics.max_drawdown(r.equity),
                      "sharpe": metrics.sharpe(r.equity, cfg.metrics.risk_free_annual), "trades": len(r.trades),
                      "wins": sum(t.pnl > 0 for t in r.trades), "tax": sum(metrics.after_tax(r.fills, cfg).values())}
    out["passed"] = (out["S1"]["max_drawdown"] < out["S0"]["max_drawdown"] and out["S1"]["sharpe"] > out["S0"]["sharpe"])
    return out


def gate_b2(data: Dataset, cfg: Config, index: pd.Series, start: date, end: date, cash: float, n_trials: int,
            sr_var: float) -> dict:
    """The four conditions for S2 in the plan. Also reports the frozen model, for the learning question."""
    days = data.market.days
    begin = max(days[i] for i in data.decision_rows(0, len(days) - 1) if days[i] < start)
    walk, scores = s2_walk(data, cfg, begin, end)
    _, frozen = s2_walk(data, cfg, begin, end, freeze_after=cfg.dev_end)
    double = cfg.with_values({f"costs.{k}": 2 * v for k, v in cfg.to_dict()["costs"].items() if k != "gst"}
                             | {"fills.slippage": 2 * cfg.fills.slippage})
    runs = {"S2": backtest_s2(data, cfg, scores, cash, end),
            "double_costs": backtest_s2(data, double, scores, cash, end),
            "frozen": backtest_s2(data, cfg, frozen, cash, end),
            "momentum": backtest_s2(data, cfg, momentum_scores(data, sorted(scores)), cash, end)}
    got = {k: summary(r, index, cfg) for k, r in runs.items()}
    idx = index.loc[runs["S2"].equity.index[0]:end]
    got["index"] = {"cagr": metrics.cagr(idx), "max_drawdown": metrics.max_drawdown(idx),
                    "sharpe": metrics.sharpe(idx, cfg.metrics.risk_free_annual)}
    active = metrics.active_returns(runs["S2"].equity, idx)
    dsr = metrics.deflated_sharpe(float(active.mean() / active.std()), sr_var, n_trials, len(active),
                                  float(active.skew()), float(active.kurt()) + 3)
    checks = {"beats index and momentum": got["S2"]["cagr"] > max(got["index"]["cagr"], got["momentum"]["cagr"]),
              "beats index with double costs": got["double_costs"]["cagr"] > got["index"]["cagr"],
              "fall within 5 points of the index": got["S2"]["max_drawdown"] <= got["index"]["max_drawdown"] + 0.05,
              "deflated Sharpe over the index at least 0.90": dsr >= 0.90}
    return {"results": got, "mean_ic": float(walk.ic.mean()), "ic_tstat": metrics.tstat(walk.ic),
            "deflated_sharpe": dsr, "checks": checks, "passed": all(checks.values())}
