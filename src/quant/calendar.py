"""The exchange calendar.

Up to the last stored bar, trading days are the days that have a bar. After it they come
from the typed-in holiday list, so a failed download can never look like a holiday, and
today is never mistaken for the end of a month just because it is the newest day we have.
"""
from __future__ import annotations

import csv
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from pathlib import Path

ONE = timedelta(days=1)


class Calendar:
    def __init__(self, past_days: Sequence[date], holidays: Iterable[date], special: Iterable[date],
                 covered_until: date, source: str = "config/holidays.csv"):
        self._past = sorted(set(past_days))
        self._known = set(self._past)
        self._last = self._past[-1] if self._past else date.min
        self._holidays = set(holidays)
        self._special = set(special)
        self.covered_until = covered_until
        self._source = source

    @staticmethod
    def load(past_days: Sequence[date], config_dir: Path | str = "config") -> "Calendar":
        folder = Path(config_dir)
        holidays = [r for r in _rows(folder / "holidays.csv")]
        special = [date.fromisoformat(r["date"]) for r in _rows(folder / "special_sessions.csv")]
        days = [date.fromisoformat(r["date"]) for r in holidays]
        # The list covers whole years: it is good up to 31 December of its last complete year.
        years = {d.year for d in days}
        covered = date(max(years), 12, 31) if years else date.min
        return Calendar(past_days, days, special, covered, str(folder / "holidays.csv"))

    def is_trading_day(self, d: date) -> bool:
        if d <= self._last:
            return d in self._known
        if d > self.covered_until:
            raise ValueError(f"{d} is after the holiday list ends ({self.covered_until}). "
                             f"Add NSE's official holidays to {self._source}.")
        return d in self._special or (d.weekday() < 5 and d not in self._holidays)

    def next_day(self, d: date, n: int = 1) -> date:
        for _ in range(n):
            d += ONE
            while not self.is_trading_day(d):
                d += ONE
        return d

    def prev_day(self, d: date) -> date:
        d -= ONE
        while not self.is_trading_day(d):
            d -= ONE
            if self._past and d < self._past[0]:
                raise ValueError("no earlier trading day is known")
        return d

    def is_month_end(self, d: date) -> bool:
        after = self.next_day(d)
        return (after.year, after.month) != (d.year, d.month)

    def is_week_end(self, d: date) -> bool:
        return self.next_day(d).isocalendar()[:2] != d.isocalendar()[:2]

    def days(self, start: date, end: date) -> list[date]:
        out = self._past[bisect_left(self._past, start):bisect_right(self._past, end)]
        d = max(start, self._last + ONE) if self._past else start
        while d <= end:
            if self.is_trading_day(d):
                out.append(d)
            d += ONE
        return out

    def last_completed(self, now_date: date, session_over: bool) -> date:
        """The newest day whose session has finished."""
        if session_over and self.is_trading_day(now_date):
            return now_date
        return self.prev_day(now_date)


def _rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))
