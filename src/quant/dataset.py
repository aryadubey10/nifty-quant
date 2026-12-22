"""Features, member lists and labels joined up, and `Learner`, which trains on them in date order."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from . import HORIZONS
from .calendar import Calendar
from .config import Config, parse_date
from .features import Members, Panel, month_end_rows
from .labels import label_end, labels, step_rows
from .model import OnlineRidge, decay_for
from .store import Market, Store
from .universe import Universe

BATCHES_PER_YEAR = {"1d": 252, "1w": 52, "1m": 12, "1y": 12}
WARM_UP = {"1d": 250, "1w": 104, "1m": 24, "1y": 24}       # batches learned before the first score counts


class Dataset:
    def __init__(self, market: Market, calendar: Calendar, universe: Universe, cfg: Config):
        self.market, self.calendar, self.cfg = market, calendar, cfg
        self.month_ends = month_end_rows(market, calendar.is_month_end)
        self.steps = {h: step_rows(h, market, calendar.is_week_end, calendar.is_month_end) for h in HORIZONS}
        self.panel = Panel(market, cfg.model.features)
        self.members = Members(market, universe, self.month_ends, cfg.data.min_closes)
        self._x: dict[int, pd.DataFrame] = {}
        self._y: dict[tuple[str, int], pd.Series] = {}

    def x(self, i: int) -> pd.DataFrame:
        """Rank-scaled features of the member companies at the close of row i."""
        if i not in self._x:
            self._x[i] = self.panel.on(i, self.members.on(i))
        return self._x[i]

    def y(self, horizon: str, i: int) -> pd.Series | None:
        """What happened after row i, or None if that is not known inside this data."""
        if (horizon, i) not in self._y:
            end = label_end(horizon, i, self.steps[horizon], len(self.market.days))
            known = end is not None and len(self.x(i)) > 1
            self._y[horizon, i] = labels(self.market, list(self.x(i).index), i, end) if known else None
        return self._y[horizon, i]

    def known_at(self, horizon: str, i: int) -> int | None:
        """The row at whose close the label for row i may first be used."""
        end = label_end(horizon, i, self.steps[horizon], len(self.market.days))
        return end[0] if end else None


class Learner:
    """One horizon's model. `learn_upto(i)` adds every batch whose result is known by the close of row i."""

    def __init__(self, data: Dataset, horizon: str, half_life_years: float, lambda_rel: float,
                 model: OnlineRidge | None = None, freeze_after: date | None = None):
        self.data, self.horizon, self.freeze_after = data, horizon, freeze_after
        decay = decay_for(half_life_years, BATCHES_PER_YEAR[horizon])
        self.model = model or OnlineRidge(len(data.panel.names), lambda_rel, decay)
        last = self.model.last_batch()
        self._queue = [s for s in data.steps[horizon] if last is None or data.market.days[s] > last]
        self.log: list[tuple[int, int]] = []        # (batch row, row at which it was learned)

    def learn_upto(self, i: int) -> None:
        while self._queue:
            s = self._queue[0]
            known = self.data.known_at(self.horizon, s)
            if known is None or known > i:
                return
            if self.freeze_after and self.data.market.days[known] > self.freeze_after:
                return
            self._queue.pop(0)
            y = self.data.y(self.horizon, s)
            if y is None:
                continue
            self.model.update(self.data.x(s).loc[y.index].to_numpy(), y.to_numpy(), self.data.market.days[s])
            self.log.append((s, i))

    @property
    def ready(self) -> bool:
        return self.model.batches >= WARM_UP[self.horizon]

    def scores(self, i: int) -> pd.Series:
        x = self.data.x(i)
        return pd.Series(x.to_numpy() @ self.model.weights(), index=x.index)

    def errors(self, i: int) -> pd.Series:
        x = self.data.x(i)
        return pd.Series(self.model.score_error(x.to_numpy()), index=x.index)


def open_dataset(cfg: Config, end: date, root: Path | str = ".") -> Dataset:
    """Everything up to and including `end`, read from the files in the project folder."""
    root = Path(root)
    store = Store(root / "data/bars")
    universe = Universe(root / f"vendor/pit-universe/{cfg.data.universe}.csv", cfg.data.snapshot_max_age_days)
    calendar = Calendar.load(list(store.bars("NIFTYBEES")["date"]), root / "config")
    market = Market.load(store, universe.everyone(), parse_date(cfg.data.start), end)
    return Dataset(market, calendar, universe, cfg)


def index_closes(cfg: Config, market: Market, root: Path | str = ".") -> pd.Series:
    """The price index on the market's days, for comparison only."""
    from . import INDEX
    name = INDEX if cfg.data.universe == "NIFTY50" else "NIFTY 500"
    bars = Store(Path(root) / "data/bars").bars(name).set_index("date")["close"]
    return bars.reindex(market.days).ffill()

