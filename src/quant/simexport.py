"""Builds the simulator page: one HTML file with the engine, the prices and the scores inside."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import ETF, HORIZONS, __version__, engine
from .bear import Bear
from .config import Config
from .dataset import Dataset, Learner
from .desk import desk_day
from .portfolio import s1, s2
from .research import HoldoutError, backtest_etf, backtest_s2, s2_walk, walk_forward


def check_window(cfg: Config, first: date, last: date) -> None:
    """No day inside the locked holdout may be scored or traded."""
    a, b = cfg.holdout
    if first <= b and last >= a:
        raise HoldoutError(f"{first} to {last} touches the locked holdout ({a} to {b}). Choose days outside it")


def build_data(data: Dataset, first: date, last: date, source: str, bars_before: int = 300) -> dict:
    """Everything the page needs. `first` is the first evening on which a decision may be made."""
    m, cfg = data.market, data.cfg
    rows = [i for i, d in enumerate(m.days) if first <= d <= last]
    if len(rows) < 2:
        raise ValueError(f"fewer than two trading days between {first} and {last}")
    check_window(cfg, m.days[rows[0]], m.days[rows[-1]])
    walks = {}
    for h in HORIZONS:
        p = cfg.model_params(h)
        walk = walk_forward(data, h, p["half_life_years"], p["lambda_rel"], date.min, date.max, rows)
        if len(walk.scores) == len(rows):           # a model that is still learning is left out
            walks[h] = walk
    if "1m" not in walks:
        raise ValueError("the month model has not learned enough batches before this window")
    cids = sorted({c for i in rows for c in data.members.on(i) if c in m.col} | {ETF})
    base = max(rows[0] - bars_before, 0)
    keep = range(base, rows[-1] + 1)
    bear, days = Bear(m), []
    for i in rows:
        s, e = walks["1m"].scores[i], walks["1m"].errors[i]
        d = desk_day(m, i, data.members.on(i), s, e, bear, cfg)
        days.append({
            "row": i - base, "month_end": data.calendar.is_month_end(m.days[i]), "week_end": data.calendar.is_week_end(m.days[i]),
            "scores": {h: {c: _r(v) for c, v in walks[h].scores[i].items()} for h in walks},
            "errors": {h: {c: _r(v) for c, v in walks[h].errors[i].items()} for h in walks},
            "chat": [[x.who, x.text] for x in d.chat],
            "flags": [[f.cid, round(f.move, 4), round(f.volume_ratio, 2)] for f in d.scan.flags],
            "bear": {c: {"serious": sum(o.serious for o in obs), "top": [[int(o.serious), o.text] for o in obs[:3]]}
                     for c, obs in d.bears.items()},
        })
    return {
        "version": __version__, "source": source, "etf": ETF, "horizons": list(walks), "model": cfg.model.tag, "universe": cfg.data.universe,
        "config": cfg.to_dict(), "config_hash": cfg.hash()[:12], "holdout": [d.isoformat() for d in cfg.holdout],
        "days": [m.days[i].isoformat() for i in keep], "first": rows[0] - base, "last": rows[-1] - base,
        "bars": {c: [[_n(t[i, m.col[c]]) for i in keep] for t in (m.O, m.H, m.L, m.C)]
                 + [[None if np.isnan(m.V[i, m.col[c]]) else int(m.V[i, m.col[c]]) for i in keep]] for c in cids},
        "decisions": days, "learned": {h: _learned(w.learner) for h, w in walks.items()},
    }


def _learned(learner: Learner) -> dict:
    """How many lessons a model had by the window's last day, and from which days."""
    rows, days = [row for row, _ in learner.log], learner.data.market.days
    return {"lessons": len(rows), "first": days[rows[0]].isoformat(), "newest": days[rows[-1]].isoformat()}


def add_check(doc: dict, data: Dataset) -> None:
    """The plan's own settings, run in Python. The page runs them again and compares."""
    m, cfg = data.market, data.cfg
    base = m.row[date.fromisoformat(doc["days"][0])]
    a, b = doc["first"] + base, doc["last"] + base
    scores = {d["row"] + base: pd.Series(d["scores"]["1m"]) for d in doc["decisions"]}
    run_s2 = engine.run(m, cfg, s2(m, cfg, scores), data.decision_rows(a, b), a, b, cfg.account.paper_s2_cash, safety=True)
    run_s1 = engine.run(m, cfg, s1(m, cfg), range(a, b + 1), a, b, cfg.account.paper_s1_cash)
    doc["check"] = [{"settings": {}, "end": float(run_s2.equity.iloc[-1]), "fills": len(run_s2.fills)},
                    {"settings": {"strategy": "S1", "cash": cfg.account.paper_s1_cash},
                     "end": float(run_s1.equity.iloc[-1]), "fills": len(run_s1.fills)}]


def development_curves(dev: Dataset, cash: float) -> dict:
    """Month-end values of S0, S1, S2 and the index over the development years, for scale."""
    cfg = dev.cfg
    if dev.market.days[-1] > cfg.dev_end:
        raise HoldoutError(f"the long comparison may only use data up to {cfg.dev_end}")
    _, scores = s2_walk(dev, cfg, date.min, cfg.dev_end)
    start = min(scores)
    runs = {"S2": backtest_s2(dev, cfg, scores, cash).equity, "S0": backtest_etf(dev, cfg, "S0", start, cash).equity,
            "S1": backtest_etf(dev, cfg, "S1", start, cash).equity}
    marks = [dev.market.days[i] for i in dev.month_ends if i >= start]
    worst = lambda e: float((1 - e / e.cummax()).max())
    out = {k: {"values": [round(float(v)) for v in e.loc[marks]], "worst_fall": round(worst(e), 4)} for k, e in runs.items()}
    return {"days": [d.isoformat() for d in marks], "cash": cash, "runs": out}


def _n(x: float) -> float | None:
    # Not rounded to paise: adjusted prices have more decimals, and both engines must see the same ones.
    return None if np.isnan(x) else float(f"{x:.12g}")


def _r(x: float) -> float:
    return float(f"{x:.8g}")


def build_page(doc: dict, sim: Path, chart_library: Path, out: Path) -> Path:
    """Put the data and the scripts into sim/template.html."""
    page = (sim / "template.html").read_text()
    parts = {"/*STYLE*/": (sim / "style.css").read_text(), "/*CHARTS*/": chart_library.read_text(),
             "/*ENGINE*/": (sim / "engine.js").read_text(), "/*APP*/": (sim / "app.js").read_text(),
             "/*DATA*/null": json.dumps(doc, separators=(",", ":"), ensure_ascii=False)}
    for mark, text in parts.items():
        if page.count(mark) != 1:
            raise ValueError(f"template.html must contain {mark} exactly once")
        page = page.replace(mark, text.replace("</script", "<\\/script"))
    out.write_text(page)
    return out
