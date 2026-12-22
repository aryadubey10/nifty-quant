"""Kronos as a challenger: https://github.com/shiyu-coder/Kronos (MIT licence).

Kronos is a pretrained model that writes possible future candles. Here it forecasts each
member's next five days, and the forecasts are saved with a date so they can be marked
later. They never reach an order file. Its training data may overlap 2022 to mid-2024, so
only forecasts made from now on count as evidence.

Setup: clone the repository into third_party/Kronos at the commit below, then
`uv sync --extra kronos`. The first run downloads the weights from huggingface.co.
"""
from __future__ import annotations

import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .calendar import Calendar
from .files import write_text
from .metrics import rank_ic, tstat
from .store import Market

COMMIT = "67b630e67f6a18c9e9be918d9b4337c960db1e9a"
SIZES = {"mini": ("NeoQuasar/Kronos-mini", "NeoQuasar/Kronos-Tokenizer-2k", 2048),
         "small": ("NeoQuasar/Kronos-small", "NeoQuasar/Kronos-Tokenizer-base", 512),
         "base": ("NeoQuasar/Kronos-base", "NeoQuasar/Kronos-Tokenizer-base", 512)}


def load_predictor(size: str = "small", repo: Path | str = "third_party/Kronos"):
    if not (Path(repo) / "model/kronos.py").exists():
        raise FileNotFoundError(f"clone https://github.com/shiyu-coder/Kronos into {repo} at commit {COMMIT}")
    sys.path.insert(0, str(repo))
    from model import Kronos, KronosPredictor, KronosTokenizer
    weights, tokenizer, context = SIZES[size]
    return KronosPredictor(Kronos.from_pretrained(weights), KronosTokenizer.from_pretrained(tokenizer), max_context=context)


def forecast(predictor, m: Market, i: int, cids: Sequence[str], calendar: Calendar, lookback: int = 250, days: int = 5,
             paths: int = 20, seed: int = 7, batch: int = 64) -> pd.DataFrame:
    """For each company: `score`, the average forecast change over `days`; `spread`, how much
    the paths disagree; and `up_share`, the share of paths that end higher.

    Kronos averages its paths before returning them. Asking for each path as a separate
    series keeps them apart, so the disagreement can be seen."""
    import torch
    torch.manual_seed(seed)
    ahead = pd.Series(pd.to_datetime(calendar_days(calendar, m.days[i], days)))
    jobs = []
    for c in cids:
        j = m.col[c]
        rows = np.flatnonzero(~np.isnan(m.C[:i + 1, j]))[-lookback:]
        if len(rows) < lookback or rows[-1] != i:
            continue
        bars = pd.DataFrame({"open": m.O[rows, j], "high": m.H[rows, j], "low": m.L[rows, j], "close": m.C[rows, j],
                             "volume": m.V[rows, j], "amount": m.C[rows, j] * m.V[rows, j]})
        jobs += [(c, bars, pd.Series(pd.to_datetime([m.days[r] for r in rows])))] * paths
    ends: dict[str, list[float]] = {}
    for a in range(0, len(jobs), batch):
        part = jobs[a:a + batch]
        got = predictor.predict_batch([b for _, b, _ in part], [t for _, _, t in part], [ahead] * len(part), pred_len=days,
                                      T=1.0, top_p=0.9, sample_count=1, verbose=False)
        for (c, bars, _), p in zip(part, got):
            ends.setdefault(c, []).append(float(p["close"].iloc[-1]) / float(bars["close"].iloc[-1]) - 1)
    return pd.DataFrame({c: {"score": np.mean(v), "spread": np.std(v), "up_share": np.mean(np.array(v) > 0)}
                         for c, v in ends.items()}).T


def calendar_days(calendar: Calendar, after: date, n: int) -> list[date]:
    out = [calendar.next_day(after)]
    while len(out) < n:
        out.append(calendar.next_day(out[-1]))
    return out


def save_forecast(f: pd.DataFrame, day: date, root: Path, size: str) -> Path:
    path = root / f"state/shadows/kronos-{size}/{day}.csv"
    if path.exists():
        return path                          # a forecast is written once and never revised
    return write_text(path, f.rename_axis("symbol").to_csv(float_format="%.6g"))


def score_card(m: Market, root: Path, size: str, days: int = 5) -> dict[str, float]:
    """Rank IC of the saved forecasts whose five days have passed. Uses every fifth one, so no two overlap."""
    ics, last = [], None
    for path in sorted((root / f"state/shadows/kronos-{size}").glob("*.csv")):
        i = m.row.get(date.fromisoformat(path.stem))
        if i is None or i + days >= len(m.days) or (last is not None and i < last + days):
            continue
        f = pd.read_csv(path).set_index("symbol")["score"]
        cols = [m.col[c] for c in f.index]
        actual = pd.Series(m.last_close[i + days, cols] / m.O[i + 1, cols] - 1, index=f.index)
        ics.append(rank_ic(f, actual))
        last = i
    return {"periods": len(ics), "mean_ic": float(np.mean(ics)) if ics else float("nan"), "ic_tstat": tstat(ics)}
