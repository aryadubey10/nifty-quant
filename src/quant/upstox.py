"""Upstox daily candles. Needs an Analytics Token in the UPSTOX_TOKEN environment variable.

Not yet run against the real service: the tests use recorded-style replies. Task 2 in the
plan is where Claude Code checks it with your token.
"""
from __future__ import annotations

import gzip
import json
import os
import time
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

from . import ETF
from .actions import log_action
from .ids import CompanyIds
from .store import COLUMNS, Store, rewritten

API = "https://api.upstox.com/v3/historical-candle"
INSTRUMENTS = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"


class UpstoxError(RuntimeError):
    pass


def parse_candles(payload: dict) -> pd.DataFrame:
    if payload.get("status") != "success":
        errors = payload.get("errors") or [{}]
        raise UpstoxError(errors[0].get("message") or "Upstox returned an error without a message")
    rows = [(datetime.fromisoformat(c[0]).date(), *map(float, c[1:6])) for c in payload["data"]["candles"]]
    return pd.DataFrame(rows, columns=COLUMNS).sort_values("date").reset_index(drop=True)


class Upstox:
    def __init__(self, token: str | None = None, get: Callable | None = None, pause: float = 1.0):
        self._token = token or os.environ.get("UPSTOX_TOKEN", "")
        self._get = get or requests.get
        self._pause = pause

    def _call(self, url: str) -> dict:
        if not self._token:
            raise UpstoxError("UPSTOX_TOKEN is not set")
        time.sleep(self._pause)
        r = self._get(url, headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"}, timeout=30)
        try:
            return r.json()
        except ValueError as e:
            raise UpstoxError(f"HTTP {r.status_code}, and the reply was not JSON") from e

    def history(self, key: str, start: date, end: date) -> pd.DataFrame:
        """Finished days. At most ten years per request, so long ranges are split."""
        parts = []
        while start <= end:
            stop = min(end, start + timedelta(days=3650))
            url = f"{API}/{quote(key, safe='')}/days/1/{stop.isoformat()}/{start.isoformat()}"
            parts.append(parse_candles(self._call(url)))
            start = stop + timedelta(days=1)
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)

    def today(self, key: str) -> pd.DataFrame:
        """Today's bar, for the evening preview only."""
        return parse_candles(self._call(f"{API}/intraday/{quote(key, safe='')}/days/1"))


def etf_key(get: Callable | None = None) -> str:
    raw = (get or requests.get)(INSTRUMENTS, timeout=60).content
    for row in json.loads(gzip.decompress(raw)):
        if row.get("trading_symbol") == ETF and row.get("segment") == "NSE_EQ":
            return row["instrument_key"]
    raise UpstoxError(f"{ETF} is not in Upstox's instrument file")


def stitch(parts: Sequence[pd.DataFrame]) -> pd.DataFrame:
    """One company's ISINs, oldest first. The newest ISIN wins where both have a bar."""
    joined = pd.concat([p[COLUMNS] for p in parts if len(p)], ignore_index=True)
    return joined.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)


def sync(api: Upstox, store: Store, ids: CompanyIds, cids: Sequence[str], start: date, end: date,
         actions_csv: Path | str = "state/corporate_actions.csv", etf: str | None = None) -> list[str]:
    """Bring every company up to `end`. Returns messages for the user."""
    notes = []
    for cid in dict.fromkeys([ETF, *cids]):
        keys = [etf or etf_key()] if cid == ETF else [f"NSE_EQ|{i}" for i in ids.isins(cid)]
        have = store.bars(cid) if store.has(cid) else None
        begin = start if have is None or have.empty else max(start, have["date"].iloc[-1] - timedelta(days=30))
        fresh = stitch([api.history(k, begin, end) for k in (keys if have is None else keys[-1:])])
        if have is not None and (ratio := rewritten(have, fresh)) is not None:
            store.replace(cid, stitch([api.history(k, start, end) for k in keys]))
            if not 0.95 <= ratio <= 1.05:
                log_action(actions_csv, cid, end, ratio)
                notes.append(f"{cid}: old prices were divided by {ratio:.4g}. Check the company's notice, then "
                             f"run `quant data confirm {cid}`.")
        elif len(fresh):
            store.upsert(cid, fresh)
        else:
            notes.append(f"{cid}: no bars returned")
    return notes

