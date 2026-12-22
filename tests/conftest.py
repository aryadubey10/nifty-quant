"""A small made-up market. Invented prices are allowed here and nowhere else."""
from __future__ import annotations

import csv
import shutil
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quant import ETF, INDEX, dataset
from quant.config import Config
from quant.dataset import open_dataset
from quant.store import Market, Store

HERE = Path(__file__).parent
PROJECT = HERE.parent
COMPANIES = [f"CO{k:02d}" for k in range(16)]
FIRST, LAST = date(2018, 1, 1), date(2022, 3, 16)
HOLIDAYS = {date(y, m, d) for y in range(2018, 2023) for m, d in ((1, 26), (8, 15), (10, 2), (12, 25))}


def weekdays(start: date, end: date) -> list[date]:
    n = (end - start).days + 1
    return [d for d in (start + timedelta(days=k) for k in range(n)) if d.weekday() < 5 and d not in HOLIDAYS]


def bars_from_closes(days: list[date], close: np.ndarray, rng: np.random.Generator) -> pd.DataFrame:
    prev = np.r_[close[0], close[:-1]]
    opening = prev * (1 + rng.normal(0, 0.004, len(close)))
    high = np.maximum(opening, close) * (1 + np.abs(rng.normal(0, 0.004, len(close))))
    low = np.minimum(opening, close) * (1 - np.abs(rng.normal(0, 0.004, len(close))))
    volume = np.round(np.exp(rng.normal(14, 0.5, len(close))))
    return pd.DataFrame({"date": days, "open": opening.round(2), "high": high.round(2), "low": low.round(2),
                         "close": close.round(2), "volume": volume})


@pytest.fixture(scope="session")
def cfg() -> Config:
    """The real settings, with the locked years moved out of the made-up market's way."""
    return Config.load(PROJECT / "config/default.toml").with_values({
        "data.start": FIRST.isoformat(), "data.dev_end": "2021-12-31", "data.holdout_start": "2030-01-01",
        "data.holdout_end": "2030-12-31", "portfolio.n_hold": 4, "portfolio.keep_rank": 6, "portfolio.max_swaps": 4})


@pytest.fixture(scope="session")
def world(tmp_path_factory) -> Path:
    """A project folder holding 16 made-up companies and NIFTYBEES."""
    root = tmp_path_factory.mktemp("world")
    rng = np.random.default_rng(11)
    days = weekdays(FIRST, LAST)
    store = Store(root / "data/bars")
    common = rng.normal(0.0004, 0.009, len(days))
    slump = (np.arange(len(days)) % 500) > 420
    common[slump] -= 0.006
    for k, cid in enumerate(COMPANIES):
        own = rng.normal(0.0002 * (k % 4 - 1.5), 0.014, len(days))
        frame = bars_from_closes(days, 100 * (1 + k) * np.exp(np.cumsum(common + own)), rng)
        if cid in ("CO04", "CO11"):                       # adjusted for a demerger, so prices are not whole paise
            frame[["open", "high", "low", "close"]] *= 0.71107
        if cid == "CO07":                                 # stops trading for good
            frame = frame[frame["date"] < date(2021, 9, 14)]
        if cid == "CO03":                                 # a few days with no bar
            frame = frame[~frame["date"].isin(days[700:704])]
        store.replace(cid, frame)
    store.replace(ETF, bars_from_closes(days, 100 * np.exp(np.cumsum(common)), rng))
    store.replace(INDEX, bars_from_closes(days, 10000 * np.exp(np.cumsum(common)), rng))
    (root / "config").mkdir()
    (root / "config/holidays.csv").write_text("date,name\n" + "".join(f"{d},holiday\n" for d in sorted(HOLIDAYS)))
    (root / "config/special_sessions.csv").write_text("date,name\n")
    (root / "config/corporate_events.csv").write_text("cid,date,kind,volume_factor,price_factor,basis\n")
    folder = root / "vendor/pit-universe"
    folder.mkdir(parents=True)
    months = pd.date_range("2018-12-01", "2022-03-01", freq="MS")
    rows = []
    for m in months:
        made = [d for d in days if (d.year, d.month) == (m.year, m.month)][-1]
        members = [c for c in COMPANIES if not (c == "CO15" and made < date(2020, 6, 1))
                   and not (c == "CO07" and made > date(2021, 10, 1))]
        rows += [[made, c, f"INE{COMPANIES.index(c):03d}A01012", c, "False"] for c in members]
    for name in ("NIFTY50", "NIFTY100", "NIFTY500"):
        with open(folder / f"{name}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["date", "symbol", "isin", "current_symbol", "is_extra"])
            w.writerows(rows)
    return root


@pytest.fixture
def root(world, tmp_path) -> Path:
    """A private copy, for tests that write files."""
    shutil.copytree(world, tmp_path / "p")
    return tmp_path / "p"


@pytest.fixture(scope="session")
def data(world, cfg):
    return open_dataset(cfg, LAST, world)


@pytest.fixture(scope="session")
def dev(world, cfg):
    return open_dataset(cfg, cfg.dev_end, world)


@pytest.fixture
def short_warm_up(monkeypatch):
    """The made-up market is short, so the month model may score after 6 batches instead of 24."""
    monkeypatch.setitem(dataset.WARM_UP, "1m", 6)


def flat_market(prices: dict[str, list[tuple]], start: date = date(2024, 1, 1)) -> Market:
    """A tiny market from hand-written (open, high, low, close) rows. None means no bar."""
    n = max(len(v) for v in prices.values())
    days = [d for d in weekdays(start, start + timedelta(days=3 * n + 10))][:n]
    frames = {}
    for cid, rows in prices.items():
        got = [(days[k], *r, 1e6) for k, r in enumerate(rows) if r is not None]
        frames[cid] = pd.DataFrame(got, columns=["date", "open", "high", "low", "close", "volume"])
    return Market(days, frames)
