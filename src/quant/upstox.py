"""Upstox daily candles. Needs an Analytics Token in the UPSTOX_TOKEN environment variable.

Checked against the real service on 22 December 2026. Upstox has no prices for companies that
no longer exist (HDFC Ltd, CAIRN, IDFC) and doesn't correct for demergers. So the past comes from
the free files, and `top_up` adds only the newest days from here. `sync` takes everything from Upstox.
"""
from __future__ import annotations

import gzip
import json
import os
import time
from collections.abc import Callable, Collection, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

from . import ETF
from .actions import log_action
from .ids import CompanyIds
from .quality import clean_opens
from .store import COLUMNS, Store, rewritten

API = "https://api.upstox.com/v3/historical-candle"
INSTRUMENTS = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"


class UpstoxError(RuntimeError):
    pass


class UnknownIsin(UpstoxError):
    """Upstox refused the ISIN: a split has replaced it, or the company no longer exists."""


def parse_candles(payload: dict) -> pd.DataFrame:
    if payload.get("status") != "success":
        e = (payload.get("errors") or [{}])[0]
        kind = UnknownIsin if e.get("errorCode") == "UDAPI100011" else UpstoxError
        raise kind(e.get("message") or "Upstox returned an error without a message")
    rows = [(datetime.fromisoformat(c[0]).date(), *map(float, c[1:6])) for c in payload["data"]["candles"]]
    frame = pd.DataFrame(rows, columns=COLUMNS)                    # the service sends some days twice
    return frame.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)


class Upstox:
    def __init__(self, token: str | None = None, get: Callable | None = None, pause: float = 1.0):
        self._token = token or os.environ.get("UPSTOX_TOKEN", "")
        self._get = get or requests.get
        self._pause = pause

    def _call(self, url: str) -> dict:
        if not self._token:
            raise UpstoxError("UPSTOX_TOKEN is not set")
        time.sleep(self._pause)
        try:
            r = self._get(url, headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"}, timeout=30)
        except requests.RequestException:
            raise UpstoxError("no answer from Upstox. Check the internet connection") from None
        try:
            return r.json()
        except ValueError as e:
            raise UpstoxError(f"HTTP {r.status_code}, and the reply was not JSON") from e

    def history(self, key: str, start: date, end: date) -> pd.DataFrame:
        """The days from start to end. At most ten years per request, so long ranges are split.

        Just after midnight the service leaves out yesterday if it is the last day asked for. So one
        day more is asked for, and anything after `end` is dropped, because it may not be finished."""
        parts, ask = [], end + timedelta(days=1)
        while start <= min(end, ask):
            stop = min(ask, start + timedelta(days=3650))
            url = f"{API}/{quote(key, safe='')}/days/1/{stop.isoformat()}/{start.isoformat()}"
            parts.append(parse_candles(self._call(url)))
            start = stop + timedelta(days=1)
        got = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)
        return got[got["date"] <= end].reset_index(drop=True)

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
    full = [p[COLUMNS] for p in parts if len(p)]
    if not full:
        return pd.DataFrame(columns=COLUMNS)
    return pd.concat(full, ignore_index=True).drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)


def whole_past(api: Upstox, keys: Sequence[str], start: date, end: date) -> pd.DataFrame:
    """Every ISIN a company has had, joined. After a split Upstox refuses the old ISIN and gives the
    whole past under the new one, so refused ISINs are passed over, unless all of them are."""
    parts, refused = [], None
    for k in keys:
        try:
            parts.append(api.history(k, start, end))
        except UnknownIsin as e:
            refused = e
    if not parts and refused:
        raise refused
    return stitch(parts)


def sync(api: Upstox, store: Store, ids: CompanyIds, cids: Sequence[str], start: date, end: date,
         actions_csv: Path | str = "state/corporate_actions.csv", etf: str | None = None) -> list[str]:
    """Bring every company up to `end`. Returns messages for the user."""
    notes = []
    for cid in dict.fromkeys([ETF, *cids]):
        keys = [etf or etf_key()] if cid == ETF else [f"NSE_EQ|{i}" for i in ids.isins(cid)]
        have = store.bars(cid) if store.has(cid) else None
        begin = start if have is None or have.empty else max(start, have["date"].iloc[-1] - timedelta(days=30))
        try:
            fresh = whole_past(api, keys if have is None else keys[-1:], begin, end)
            ratio = None if have is None else rewritten(have, fresh)
            past = whole_past(api, keys, start, end) if ratio is not None else None
        except UnknownIsin:
            if cid == ETF:
                raise
            notes.append(f"{cid}: Upstox has no prices under {', '.join(keys)}")
            continue
        if ratio is not None:
            store.replace(cid, past)
            if not 0.95 <= ratio <= 1.05:
                log_action(actions_csv, cid, end, ratio)
                notes.append(f"{cid}: old prices were divided by {ratio:.4g}. Check the company's notice, then "
                             f"run `quant data confirm {cid}`.")
        elif len(fresh):
            store.upsert(cid, fresh)
        else:
            notes.append(f"{cid}: no bars returned")
    return notes


# --- the free history, plus the newest days from here --------------------------------------------
def follow(have: pd.DataFrame, got: pd.DataFrame, known: Collection[date] = (), shared: bool = True) -> tuple[pd.DataFrame, str | None]:
    """The days in `got` that come after `have`, cleaned, or the reason they don't fit.

    `known` holds days on which a big jump has already been checked. `shared` = False skips the
    comparison of the last common day, for a single bar such as today's."""
    none, last = got.iloc[:0], have["date"].iloc[-1]
    if shared:
        both = have.merge(got, on="date", suffixes=("", "_new"))
        if both.empty:
            return none, "Upstox and the free files share no day, so they can't be compared"
        ours, theirs = both["close"].iloc[-1], both["close_new"].iloc[-1]
        if abs(theirs / ours - 1) > 0.02:
            return none, (f"on {both['date'].iloc[-1]} Upstox's close is {theirs:,.2f} and the free files' is {ours:,.2f}. Probably a "
                          "split or bonus that one of them has not corrected for yet. Its new days wait until they agree")
    new = clean_opens(pd.concat([have.tail(1), got[got["date"] > last]], ignore_index=True)[COLUMNS])
    gap = new["open"] / new["close"].shift(1) - 1
    for day, g in zip(new["date"], gap):
        if abs(g) > 0.15 and day not in known:
            return none, (f"it opened {g:+.0%} from the last close on {day}. Probably a split, bonus or demerger that nobody has corrected "
                          "for yet. Its new days wait. If the move is real, add a `real_move` row to config/corporate_events.csv")
    return new.iloc[1:], None


def volume_note(have: pd.DataFrame, got: pd.DataFrame, known: Collection[date] = ()) -> str | None:
    """The free files correct old prices for a bonus or split, but not old volumes, and two features use volume."""
    both = have.merge(got, on="date", suffixes=("", "_new"))
    ratio = both["volume_new"] / both["volume"]
    off = ((ratio - 1).abs() > 0.02).to_numpy()
    if off.sum() < 3:
        return None
    after = [d for d in got["date"] if d > both["date"][off].iloc[-1]]
    day = after[0] if after else both["date"].iloc[-1]
    if any(abs((day - k).days) <= 3 for k in known):
        return None
    return (f"before {day} Upstox shows {ratio[off].median():.3g} times the free files' volume, usually because of a bonus or split. "
            "Check the company's notice, then add a row to config/corporate_events.csv")


def top_up(api: Upstox, store: Store, ids: CompanyIds, cids: Sequence[str], end: date,
           known: Collection[tuple[str, date]] = frozenset(), etf: str | None = None) -> list[str]:
    """Add the newest finished days to the free history. Returns messages for the user.

    Days already stored never change. A company whose new days don't fit its stored ones waits. It
    then has no bar for the day, so the ranking leaves it out until the two sources agree."""
    notes = []
    for cid in dict.fromkeys([ETF, *cids]):
        if not store.has(cid):
            notes.append(f"{cid}: the free files have no history for it, so it can't be ranked")
            continue
        have = store.bars(cid)
        if have["date"].iloc[-1] >= end:
            continue
        key = (etf or etf_key()) if cid == ETF else f"NSE_EQ|{ids.isins(cid)[-1]}"
        checked = {d for c, d in known if c == cid}
        try:
            got = api.history(key, have["date"].iloc[-1] - timedelta(days=30), end)
        except UnknownIsin:
            if cid == ETF:
                raise
            notes.append(f"{cid}: Upstox doesn't know {key}. It may have a new ISIN. Run `quant universe update`")
            continue
        new, why = follow(have, got, checked)
        if why and cid == ETF:                      # its days are the trading calendar, so nothing can go on without it
            raise UpstoxError(f"{ETF}: {why}")
        if why:
            notes.append(f"{cid}: {why}")
            continue
        store.upsert(cid, new)
        if note := volume_note(have, got, checked):
            notes.append(f"{cid}: {note}")
    return notes
