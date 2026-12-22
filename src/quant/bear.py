"""The bear: three reasons not to buy, for every candidate, every time.

From the "Grok bots" post. There, a chat bot had to invent three reasons. Here each reason
is a number worked out from prices, so it can be tested. Objections that cross their line
are `serious`; the rest are the nearest ones, marked as things to watch.
"""
from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import ETF
from .config import Config
from .store import Market

CODES = ("trend", "heat", "rough", "falling", "heavy_selling", "far_from_high", "unsure", "market", "jumpy")


@dataclass(frozen=True)
class Objection:
    code: str
    text: str
    nearness: float      # 0 is normal, 1 or more means the line is crossed

    @property
    def serious(self) -> bool:
        return bool(self.nearness >= 1)


def rsi(close: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    """Wilder's RSI, the one TradingView shows."""
    diff = close.diff()
    up = diff.clip(lower=0).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    down = (-diff.clip(upper=0)).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


class Bear:
    def __init__(self, m: Market):
        self.m = m
        close = pd.DataFrame(m.last_close)
        ret = close.pct_change()
        self.sma50 = close.rolling(50).mean().to_numpy()
        self.sma200 = close.rolling(200).mean().to_numpy()
        self.rsi = rsi(close).to_numpy()
        self.vol = np.log1p(ret).rolling(126).std().to_numpy()
        self.ret5 = close.pct_change(5).to_numpy()
        self.high = close.rolling(252, min_periods=126).max().to_numpy()
        self.worst_day = (-ret.rolling(252, min_periods=126).min()).to_numpy()
        volume = pd.DataFrame(m.V)
        ratio = volume / volume.rolling(20, min_periods=10).median().shift(1)
        self.selling = ratio.where(ret < 0).rolling(5, min_periods=1).max().to_numpy()

    def objections(self, i: int, cid: str, members: Sequence[str], score: float | None = None,
                   error: float | None = None) -> list[Objection]:
        """Every objection, the strongest first."""
        m, j, e = self.m, self.m.col[cid], self.m.col[ETF]
        c = m.last_close[i, j]
        above = c / self.sma200[i, j] - 1
        stretch = c / self.sma50[i, j] - 1
        vols = np.array([self.vol[i, m.col[x]] for x in members if x in m.col])
        place = float(np.nanmean(vols <= self.vol[i, j]))
        fall5, below_high = -self.ret5[i, j], 1 - c / self.high[i, j]
        market = m.last_close[i, e] / self.sma200[i, e] - 1
        side = lambda x: f"{abs(x):.1%} {'above' if x >= 0 else 'below'}"
        only = lambda x: ("only " if x >= 0 else "") + side(x)
        hot = max((self.rsi[i, j] - 50) / 25, stretch / 0.15)
        found = [
            Objection("trend", f"It closed {only(above)} its 200-day average", 1 - above / 0.10),
            Objection("heat", f"RSI is {self.rsi[i, j]:.0f}, and it is {side(stretch)} its 50-day average", hot),
            Objection("rough", f"It moves more than {place:.0%} of the index's members", (place - 0.5) / 0.3),
            Objection("falling", f"It {'fell' if fall5 >= 0 else 'rose'} {abs(fall5):.1%} in five days", fall5 / 0.08),
            Objection("heavy_selling", f"Its busiest down day this week had {self.selling[i, j]:.1f}x normal volume",
                      (self.selling[i, j] - 1) / 2),
            Objection("far_from_high", f"It is {below_high:.0%} below its one-year high", below_high / 0.25),
            Objection("market", f"NIFTYBEES is {only(market)} its 200-day average", 1 - market / 0.10),
            Objection("jumpy", f"It fell {self.worst_day[i, j]:.0%} in a single day in the past year",
                      self.worst_day[i, j] / 0.10),
        ]
        if score is not None and error is not None and score != 0:
            size = abs(score) / error
            found.append(Objection("unsure", f"The model's score is only {size:.1f} times its own error", min(1 / size, 2)))
        found = [o for o in found if not np.isnan(o.nearness)]
        return sorted(found, key=lambda o: (-o.nearness, CODES.index(o.code)))

    def three(self, *args, **kwargs) -> list[Objection]:
        return self.objections(*args, **kwargs)[:3]


def load_blocklist(path: Path | str = "config/blocklist.csv") -> list[tuple[str, date, date, str]]:
    """Shares never to buy: companies under NSE surveillance, or any you have ruled out."""
    if not Path(path).exists():
        return []
    with open(path, newline="") as f:
        rows = csv.DictReader(line for line in f if not line.startswith("#"))
        return [(r["cid"], date.fromisoformat(r["from"]), date.fromisoformat(r["until"]) if r["until"] else date.max,
                 r["reason"]) for r in rows]


class Veto:
    """Says which buys to skip: blocked shares, and shares with too many serious objections."""

    def __init__(self, bear: Bear, cfg: Config, members, scores: dict, errors: dict, blocklist=()):
        self.bear, self.limit, self.members = bear, cfg.desk.bear_veto, members
        self.scores, self.errors, self.blocklist = scores, errors, blocklist

    def count(self, i: int, cid: str) -> int:
        s, e = self.scores.get(i), self.errors.get(i)
        found = self.bear.objections(i, cid, self.members(i), None if s is None else s.get(cid),
                                     None if e is None else e.get(cid))
        return sum(o.serious for o in found)

    def blocked(self, i: int, cid: str) -> bool:
        day = self.bear.m.days[i]
        return any(c == cid and a <= day <= b for c, a, b, _ in self.blocklist)

    def __call__(self, i: int, cid: str) -> bool:
        return self.blocked(i, cid) or (self.limit > 0 and self.count(i, cid) >= self.limit)
