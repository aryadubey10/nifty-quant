"""A small made-up market. Invented prices are allowed here and nowhere else."""
from __future__ import annotations

import shutil
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

from made_up import COMPANIES, LAST, PROJECT, build_world, made_up_config, weekdays  # noqa: F401  (other tests import some of these from here)
from quant import dataset
from quant.config import Config
from quant.dataset import open_dataset
from quant.store import Market


@pytest.fixture(scope="session")
def cfg() -> Config:
    return made_up_config()


@pytest.fixture(scope="session")
def world(tmp_path_factory) -> Path:
    """A project folder holding 16 made-up companies and NIFTYBEES."""
    return build_world(tmp_path_factory.mktemp("world"))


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
