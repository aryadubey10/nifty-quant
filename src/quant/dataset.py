"""Features, member lists and labels joined up, and `Learner`, which trains on them in date order."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from . import HORIZONS
from .calendar import Calendar
from .config import Config, parse_date
from .features import Members, Panel, month_end_rows
from .labels import LESSON_DAYS, label_end, labels, step_rows
from .model import OnlineRidge, decay_for
from .store import Market, Store
from .universe import Universe

BATCHES_PER_YEAR = {"1d": 252, "1w": 52, "1m": 12, "1y": 12}
WARM_UP = {"1d": 250, "1w": 104, "1m": 24, "1y": 24}       # step dates learned before the first score counts


class Dataset:
    def __init__(self, market: Market, calendar: Calendar, universe: Universe, cfg: Config):
        self.market, self.calendar, self.universe, self.cfg = market, calendar, universe, cfg
        self.month_ends = month_end_rows(market, calendar.is_month_end)
        self.steps = {h: step_rows(h, market, calendar.is_week_end, calendar.is_month_end) for h in HORIZONS}
        self.panel = Panel(market, cfg.model.features)
        self.members = Members(market, universe, self.month_ends, cfg.data.min_closes)
        self._x: dict[int, pd.DataFrame] = {}
        self._y: dict[tuple, pd.Series | None] = {}

    def with_settings(self, cfg: Config) -> "Dataset":
        """The same days and companies under other settings."""
        return self if cfg.to_dict() == self.cfg.to_dict() else Dataset(self.market, self.calendar, self.universe, cfg)

    def decision_rows(self, start: int, end: int) -> list[int]:
        """The rows from start to end after whose close S2 chooses again."""
        every = self.cfg.portfolio.decide
        days = {"month": self.month_ends, "week": self.steps["1w"], "day": range(len(self.market.days))}
        if every not in days:
            raise ValueError(f'portfolio.decide must be month, week or day, not "{every}"')
        return [i for i in days[every] if start <= i <= end]

    def x(self, i: int) -> pd.DataFrame:
        """Rank-scaled features of the member companies at the close of row i."""
        if i not in self._x:
            self._x[i] = self.panel.on(i, self.members.on(i))
        return self._x[i]

    def y(self, horizon: str, i: int, daily: bool = False) -> pd.Series | None:
        """What happened after row i, or None if that is not known inside this data."""
        key = (horizon, i, daily) if daily else (horizon, i)
        if key not in self._y:
            end = self._end(horizon, i, daily)
            known = end is not None and len(self.x(i)) > 1
            self._y[key] = labels(self.market, list(self.x(i).index), i, end) if known else None
        return self._y[key]

    def known_at(self, horizon: str, i: int, daily: bool = False) -> int | None:
        """The row at whose close the label for row i may first be used."""
        end = self._end(horizon, i, daily)
        return end[0] if end else None

    def _end(self, horizon: str, i: int, daily: bool) -> tuple[int, str] | None:
        return label_end(horizon, i, self.steps[horizon], len(self.market.days), daily)


class Learner:
    """One horizon's model. `learn_upto(i)` adds every batch whose result is known by the close of row i.

    With learn = "steps" there is one batch for each week-end or month-end. With "daily" there is
    one for every trading day, so the only days left out are those whose result does not exist yet."""

    def __init__(self, data: Dataset, horizon: str, half_life_years: float, lambda_rel: float,
                 model: OnlineRidge | None = None, freeze_after: date | None = None, learn: str | None = None):
        learn = learn or data.cfg.model_params(horizon)["learn"]
        if learn not in ("steps", "daily"):
            raise ValueError(f'learn must be "steps" or "daily", not "{learn}"')
        self.data, self.horizon, self.freeze_after = data, horizon, freeze_after
        self.daily = learn == "daily" and horizon in LESSON_DAYS          # the day model's step dates are every day
        decay = decay_for(half_life_years, 252 if self.daily else BATCHES_PER_YEAR[horizon])
        self.model = model or OnlineRidge(len(data.panel.names), lambda_rel, decay)
        last, rows = self.model.last_batch(), range(len(data.market.days)) if self.daily else data.steps[horizon]
        self._queue = [s for s in rows if last is None or data.market.days[s] > last]
        self._steps, self._steps_done = list(data.steps[horizon]) if self.daily else [], 0
        self.log: list[tuple[int, int]] = []        # (batch row, row at which it was learned)

    def learn_upto(self, i: int) -> None:
        while self._steps and (known := self.data.known_at(self.horizon, self._steps[0])) is not None and known <= i:
            self._steps_done += len(self.data.x(self._steps.pop(0))) > 1
        while self._queue:
            s = self._queue[0]
            known = self.data.known_at(self.horizon, s, self.daily)
            if known is None or known > i:
                return
            if self.freeze_after and self.data.market.days[known] > self.freeze_after:
                return
            self._queue.pop(0)
            y = self.data.y(self.horizon, s, self.daily)
            if y is None:
                continue
            self.model.update(self.data.x(s).loc[y.index].to_numpy(), y.to_numpy(), self.data.market.days[s])
            self.log.append((s, i))

    @property
    def ready(self) -> bool:
        """Learning every day gives more lessons, not more months of evidence, so step dates are what count."""
        return (self._steps_done if self.daily else self.model.batches) >= WARM_UP[self.horizon]

    def scores(self, i: int) -> pd.Series:
        x = self.data.x(i)
        return pd.Series(x.to_numpy() @ self.model.weights(), index=x.index)

    def errors(self, i: int) -> pd.Series:
        x = self.data.x(i)
        # Month-long lessons that start a day apart share 20 of their 21 days. They are nearly one
        # piece of evidence, not 21, so the error is widened to match.
        shared = LESSON_DAYS[self.horizon] ** 0.5 if self.daily else 1.0
        return pd.Series(self.model.score_error(x.to_numpy()) * shared, index=x.index)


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

