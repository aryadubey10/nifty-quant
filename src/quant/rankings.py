"""The daily ranking: every member, on four horizons, from complete past days only."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from . import HORIZONS
from .config import Config
from .dataset import Dataset, Learner
from .files import write_json, write_text
from .gates import load_gates
from .ids import CompanyIds
from .model import OnlineRidge


class StaleData(RuntimeError):
    """The newest prices are not good enough to rank on. The command exits with code 2."""


@dataclass
class Ranking:
    day: date
    table: pd.DataFrame                     # one row per company, sorted by rank_1m
    doc: dict
    scores: dict[str, pd.Series]
    errors: dict[str, pd.Series]


def learners(data: Dataset, i: int, folder: Path | None) -> dict[str, Learner]:
    """Every horizon's model as it stood at the close of row i.

    A saved model is used only if it is not newer than row i, so an old date can be ranked
    again without the model knowing what happened next."""
    out = {}
    for h in HORIZONS:
        p, saved = data.cfg.model_params(h), None
        path = folder / f"{h}.json" if folder else None
        if path and path.exists():
            state = json.loads(path.read_text())
            same = state["params"] == p and state["features"] == list(data.panel.names)
            if same and date.fromisoformat(state["asof"]) <= data.market.days[i]:
                saved = OnlineRidge.from_json(json.dumps(state["model"]))
        out[h] = Learner(data, h, p["half_life_years"], p["lambda_rel"], saved)
        out[h].learn_upto(i)
    return out


def save_learners(models: dict[str, Learner], day: date, folder: Path) -> None:
    for h, m in models.items():
        write_json(folder / f"{h}.json", {"asof": day.isoformat(), "params": m.data.cfg.model_params(h),
                                          "features": list(m.data.panel.names), "model": json.loads(m.model.to_json())})


def check_fresh(data: Dataset, expected: date) -> list[str]:
    """Raise StaleData unless `expected` is stored and nearly complete. Returns the members with no bar."""
    m = data.market
    if m.days[-1] != expected:
        raise StaleData(f"prices end on {m.days[-1]}, but the last completed trading day is {expected}")
    i = len(m.days) - 1
    members = data.members.on(i)
    if not members:
        raise StaleData(f"there is no member list for {expected}")
    missing = [c for c in members if pd.isna(m.C[i, m.col[c]])]
    if len(missing) / len(members) > data.cfg.data.max_missing_share:
        raise StaleData(f"{len(missing)} of {len(members)} companies have no bar for {expected}")
    return missing


def make_ranking(data: Dataset, i: int, mode: str, models: dict[str, Learner], ids: CompanyIds, gates: dict,
                 missing: list[str], age: int = 0) -> Ranking:
    m, x = data.market, data.x(i)
    scores = {h: models[h].scores(i) for h in HORIZONS}
    errors = {h: models[h].errors(i) for h in HORIZONS}
    ranks = {h: _rank(scores[h]) for h in HORIZONS}
    table = pd.DataFrame({"symbol": x.index, "isin": [ids.isins(c)[-1] for c in x.index],
                          "close": [round(float(m.C[i, m.col[c]]), 2) for c in x.index],
                          **{f"rank_{h}": ranks[h].to_numpy() for h in HORIZONS},
                          **{f"score_{h}": scores[h].to_numpy() for h in HORIZONS}}).sort_values("rank_1m")
    weights = {h: dict(zip(data.panel.names, models[h].model.weights())) for h in HORIZONS}
    warnings = [f"{c} has no bar for this day and is left out" for c in missing]
    warnings += [f"the {h} model is still learning: {models[h].model.batches} batches so far"
                 for h in HORIZONS if not models[h].ready]
    doc = {
        "schema": 1, "mode": mode, "data_date": m.days[i].isoformat(), "data_age_days": age,
        "model": data.cfg.model.tag, "config": data.cfg.hash()[:12],
        "horizons": {h: {"status": gates["horizons"][h],
                         "weights_as_of": str(models[h].model.last_batch())} for h in HORIZONS},
        "stocks": [{"symbol": c, "isin": ids.isins(c)[-1], "ranks": {h: int(ranks[h][c]) for h in HORIZONS},
                    # score divided by its own error: below 1 the model is close to guessing
                    "sureness": {h: round(abs(float(scores[h][c])) / float(errors[h][c]), 2) for h in HORIZONS},
                    "why": {h: {f: float(x.loc[c, f] * w) for f, w in weights[h].items()} for h in HORIZONS}}
                   for c in table["symbol"]],
        "warnings": warnings,
    }
    return Ranking(m.days[i], table, doc, scores, errors)


def _rank(s: pd.Series) -> pd.Series:
    order = sorted(s.index, key=lambda c: (-s[c], c))
    return pd.Series(range(1, len(s) + 1), index=order).loc[s.index]


def write_ranking(r: Ranking, folder: Path) -> Path:
    write_text(folder / f"{r.day}.csv", r.table.to_csv(index=False, float_format="%.6g"))
    return write_json(folder / f"{r.day}.json", r.doc)


def rank_final(data: Dataset, root: Path, expected: date, ids: CompanyIds) -> Ranking:
    """The morning run. Models learn, then the files are written. Running it twice changes nothing."""
    latest = root / "rankings/latest.json"
    a, b = data.cfg.holdout
    if a <= expected <= b:
        raise PermissionError(f"{expected} is inside the locked holdout. Rankings for {a} to {b} stay hidden")
    try:
        missing = check_fresh(data, expected)
    except StaleData as e:
        _mark_stale(latest, data, expected, str(e))
        raise
    i, folder = len(data.market.days) - 1, root / "state/models" / data.cfg.model.tag
    models = learners(data, i, folder)
    r = make_ranking(data, i, "final", models, ids, load_gates(root / "research/gates.json"), missing)
    path = write_ranking(r, root / "rankings")
    save_learners(models, expected, folder)
    write_json(latest, {"file": path.name, "data_date": expected.isoformat(), "data_age_days": 0, "status": "current"})
    return r


def rank_preview(data: Dataset, root: Path, ids: CompanyIds) -> Ranking:
    """The evening look. Nothing learns, no order is written, and the bars are not stored."""
    i = len(data.market.days) - 1
    missing = check_fresh(data, data.market.days[i])
    models = learners(data, i, root / "state/models" / data.cfg.model.tag)
    r = make_ranking(data, i, "preview", models, ids, load_gates(root / "research/gates.json"), missing)
    write_ranking(r, root / "rankings/preview")
    return r


def _mark_stale(latest: Path, data: Dataset, expected: date, why: str) -> None:
    doc = json.loads(latest.read_text()) if latest.exists() else {"file": None, "data_date": None}
    since = date.fromisoformat(doc["data_date"]) if doc["data_date"] else data.market.days[-1]
    age = max(len(data.calendar.days(since, expected)) - 1, 1)
    write_json(latest, {**doc, "data_age_days": age, "status": "stale: information only", "reason": why})


