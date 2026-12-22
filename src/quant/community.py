"""Free daily prices from a public GitHub repository, for learning and for the simulator.

https://github.com/BennyThadikaran/eod2_data holds NSE daily files, refreshed about weekly.
It is a volunteer's copy, not an official feed. Prices are adjusted for splits and bonuses,
volumes are not, and demergers are not. `corporate_events.csv` fixes the events we know of.
Do not publish the price data. For daily use, switch to Upstox.
"""
from __future__ import annotations

import csv
import io
import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

from . import ETF, INDEX
from .actions import log_action
from .quality import clean_opens
from .store import COLUMNS, Store, rewritten

BASE = "https://raw.githubusercontent.com/BennyThadikaran/eod2_data"


def load_events(path: Path | str = "config/corporate_events.csv") -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(line for line in f if not line.startswith("#")):
            out.setdefault(r["cid"], []).append(
                {"date": pd.Timestamp(r["date"]).date(), "volume": float(r["volume_factor"]),
                 "price": float(r["price_factor"]), "kind": r["kind"]})
    return out


def parse(text: str) -> pd.DataFrame:
    frame = pd.read_csv(io.StringIO(text), usecols=["Date", "Open", "High", "Low", "Close", "Volume"])
    frame.columns = COLUMNS
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    return frame.dropna(subset=["open", "high", "low", "close"]).drop_duplicates("date", keep="last")


def adjust(frame: pd.DataFrame, events: Sequence[dict]) -> pd.DataFrame:
    frame = frame.sort_values("date").reset_index(drop=True)
    frame[["open", "high", "low", "close", "volume"]] = frame[["open", "high", "low", "close", "volume"]].astype(float)
    prices = ["open", "high", "low", "close"]
    for e in events:
        before = frame["date"] < e["date"]
        # Dividing volume by the price factor keeps the rupees traded the same.
        frame.loc[before, "volume"] *= e["volume"] / e["price"]
        frame.loc[before, prices] *= e["price"]
        on = frame["date"] == e["date"]
        if e["price"] != 1 and before.any() and on.any():
            last = frame.loc[before, "close"].iloc[-1]
            if float(frame.loc[on, "open"].iloc[0]) > last * 1.25:      # that day's open was left unadjusted
                frame.loc[on, "open"] = frame.loc[on, "close"]
                frame.loc[on, "high"] = frame.loc[on, "close"]
    return clean_opens(frame)


def patient_get(tries: int = 4) -> Callable[[str], requests.Response]:
    """One dropped connection should not end a download of hundreds of files."""
    session = requests.Session()

    def get(url: str) -> requests.Response:
        for attempt in range(1, tries + 1):
            try:
                reply = session.get(url, timeout=60)
                if reply.status_code < 500 or attempt == tries:
                    return reply
            except requests.ConnectionError:
                if attempt == tries:
                    raise
            time.sleep(2 ** attempt)
        raise AssertionError("unreachable")

    return get


def fetch(cid: str, removed: dict[str, str], get: Callable[[str], requests.Response]) -> pd.DataFrame | None:
    ref = removed.get(cid, "main")
    r = get(f"{BASE}/{ref}/daily/{quote(cid.lower())}.csv")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return parse(r.text)


def import_community(store: Store, cids: Sequence[str], start: str, events_path: str = "config/corporate_events.csv",
                     removed_path: str = "vendor/community_removed.json",
                     actions_path: str = "state/corporate_actions.csv",
                     get: Callable[[str], requests.Response] | None = None, pause: float = 0.05) -> list[str]:
    """Download every company. Returns the ones the repository does not have."""
    get = get or patient_get()
    events, removed = load_events(events_path), json.loads(Path(removed_path).read_text())
    first = pd.Timestamp(start).date()
    missing = []
    for cid in dict.fromkeys([ETF, INDEX, *cids]):
        frame = fetch(cid, removed, get)
        if frame is None:
            missing.append(cid)
            continue
        frame = adjust(frame, events.get(cid, []))
        frame = frame[frame["date"] >= first]
        if store.has(cid) and (ratio := rewritten(store.bars(cid), frame)) and not 0.95 <= ratio <= 1.05:
            log_action(actions_path, cid, frame["date"].iloc[-1], ratio)
        store.replace(cid, frame)
        time.sleep(pause)
    return missing
