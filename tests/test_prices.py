"""Storing, checking and downloading prices."""
import json
from datetime import date

import pandas as pd
import pytest

from conftest import PROJECT, flat_market
from quant.actions import confirm, load_actions
from quant.community import adjust, import_community, load_events, parse
from quant.quality import check, clean_opens
from quant.store import Store, rewritten
from quant.upstox import Upstox, UpstoxError, parse_candles, stitch, sync, top_up


def frame(rows, start="2024-01-01"):
    days = pd.bdate_range(start, periods=len(rows)).date
    return pd.DataFrame([(d, *r) for d, r in zip(days, rows)], columns=["date", "open", "high", "low", "close", "volume"])


def test_store_keeps_one_row_per_day_and_the_newest_wins(tmp_path):
    s, a = Store(tmp_path), frame([(1, 2, 1, 2, 10), (2, 3, 2, 3, 10)])
    s.upsert("X", a)
    b = a.assign(close=[2, 9.0])
    s.upsert("X", b)
    assert s.bars("X")["close"].tolist() == [2, 9.0]


def test_a_missing_bar_stays_empty_and_is_never_copied_forward():
    m = flat_market({"NIFTYBEES": [(1, 1, 1, 1)] * 4, "X": [(5, 6, 4, 5), None, (5, 6, 4, 6), None]})
    assert pd.isna(m.C[1, m.col["X"]]) and pd.isna(m.O[3, m.col["X"]])
    assert m.last_close[:, m.col["X"]].tolist() == [5, 5, 6, 6]     # for valuing holdings only


def test_quality_finds_an_unadjusted_split_and_a_real_crash():
    b = frame([(100, 101, 99, 100, 9)] * 3 + [(50, 51, 49, 50, 9)] * 2 + [(50, 50, 34, 35, 9)])
    assert [(q.kind, round(q.value, 2)) for q in check("X", b)] == [("gap", -0.5), ("big_move", -0.3)]


def test_a_freak_first_trade_is_cleaned():
    # NIFTYBEES on 29 November 2016 opened at 67.00 between closes of 83.25 and 83.40.
    b = frame([(83, 83.4, 82.9, 83.25, 9), (67, 83.9, 67, 83.4, 9), (83.4, 84, 83, 83.8, 9)])
    out = clean_opens(b)
    assert out["open"].tolist() == [83, 83.4, 83.4] and out["low"].tolist()[1] == 83.4
    assert [q.kind for q in check("X", b)] == ["freak_open"]


def test_a_real_gap_is_left_alone():
    b = frame([(100, 101, 99, 100, 9), (90, 91, 88, 89, 9)])
    assert clean_opens(b)["open"].tolist() == [100, 90]


# --- the community files
CSV = "Date,Open,High,Low,Close,Volume,Extra\n2024-01-01,10,11,9,10,100,x\n2024-01-02,10,11,9,10.5,200,x\n"


def test_volumes_and_prices_before_an_event_are_adjusted():
    events = [{"date": date(2024, 1, 2), "volume": 2.0, "price": 1.0, "kind": "split_or_bonus"}]
    assert adjust(parse(CSV), events)["volume"].tolist() == [200, 200]
    events = [{"date": date(2024, 1, 2), "volume": 1.0, "price": 0.8, "kind": "demerger"}]
    out = adjust(parse(CSV), events)
    assert out["close"].tolist() == [8.0, 10.5]
    assert out["close"][0] * out["volume"][0] == pytest.approx(10 * 100)       # rupees traded are unchanged


class Reply:
    def __init__(self, text="", code=200, content=b""):
        self.text, self.status_code, self.content = text, code, content

    def raise_for_status(self):
        assert self.status_code < 400

    def json(self):
        return json.loads(self.text)


def test_import_reports_missing_companies_and_logs_a_rewritten_history(tmp_path):
    files = {"niftybees": CSV, "nifty%2050": CSV, "aaa": CSV}
    halved = "Date,Open,High,Low,Close,Volume\n2024-01-01,5,5.5,4.5,5,200\n2024-01-02,5,5.5,4.5,5.25,400\n"

    def get(url):
        name = url.rsplit("/", 1)[1].removesuffix(".csv")
        return Reply(files[name]) if name in files else Reply(code=404)

    args = dict(start="2024-01-01", events_path=PROJECT / "config/corporate_events.csv",
                removed_path=PROJECT / "vendor/community_removed.json", actions_path=tmp_path / "a.csv", get=get, pause=0)
    s = Store(tmp_path / "bars")
    assert import_community(s, ["AAA", "BBB"], **args) == ["BBB"]
    assert load_actions(tmp_path / "a.csv") == []
    files["aaa"] = halved                                   # the source adjusted for a 1:1 bonus
    import_community(s, ["AAA"], **args)
    (action,) = load_actions(tmp_path / "a.csv")
    assert (action.cid, action.ratio, action.confirmed) == ("AAA", 2.0, False)
    assert confirm(tmp_path / "a.csv", "AAA") == 1 and load_actions(tmp_path / "a.csv")[0].confirmed


def test_a_dropped_connection_is_tried_again(monkeypatch):
    import requests

    from quant import community
    calls = []

    def flaky(self, url, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise requests.ConnectionError("dropped")
        return Reply("ok")

    monkeypatch.setattr(requests.Session, "get", flaky)
    monkeypatch.setattr(community.time, "sleep", lambda s: None)
    assert community.patient_get()("u").text == "ok" and len(calls) == 3


def test_every_event_row_is_usable():
    events = load_events(PROJECT / "config/corporate_events.csv")
    assert len(events) > 30
    assert all(0 < e["price"] <= 1 and e["volume"] >= 1 for rows in events.values() for e in rows)


# --- Upstox, with replies shaped like its documentation
def candles(*rows):
    return {"status": "success", "data": {"candles": [[f"{d}T00:00:00+05:30", *r, 0] for d, *r in rows]}}


def test_upstox_reply_is_read_oldest_first():
    got = parse_candles(candles(("2024-01-02", 2, 3, 1, 2, 10), ("2024-01-01", 1, 2, 1, 2, 10)))
    assert got["date"].tolist() == [date(2024, 1, 1), date(2024, 1, 2)]


def test_an_upstox_error_shows_its_message_and_never_the_token():
    api = Upstox("secret-token", get=lambda *a, **k: Reply('{"status":"error","errors":[{"message":"Invalid token"}]}', 401), pause=0)
    with pytest.raises(UpstoxError, match="Invalid token") as e:
        api.history("NSE_EQ|X", date(2024, 1, 1), date(2024, 1, 5))
    assert "secret-token" not in str(e.value)


def test_no_token_means_no_request():
    api = Upstox("", get=lambda *a, **k: pytest.fail("asked the network"), pause=0)
    api._token = ""
    with pytest.raises(UpstoxError, match="UPSTOX_TOKEN"):
        api.today("X")


def test_two_isins_join_into_one_series_without_overlap():
    a, b = frame([(1, 1, 1, 1, 1)] * 3), frame([(2, 2, 2, 2, 2)] * 3, "2024-01-03")
    assert stitch([a, b])["close"].tolist() == [1, 1, 2, 2, 2]


def test_a_changed_past_is_noticed():
    a = frame([(100, 100, 100, 100, 1)] * 5)
    assert rewritten(a, a) is None
    assert rewritten(a, a.assign(close=50.0)) == 2.0


def test_sync_downloads_the_full_history_again_after_a_split(tmp_path):
    split = {"on": False}

    def get(url, **_):
        price = 50 if split["on"] and "INE" in url else 100
        end = url.split("/")[-2]
        days = [d.date().isoformat() for d in pd.bdate_range("2024-01-01", min(end, "2024-02-28"))]
        return Reply(json.dumps(candles(*[(d, price, price, price, price, 5) for d in days])))

    class Ids:
        def isins(self, cid):
            return ["INE1"]

    s, api, args = Store(tmp_path / "b"), Upstox("t", get=get, pause=0), dict(actions_csv=tmp_path / "a.csv", etf="ETF")
    assert sync(api, s, Ids(), ["X"], date(2024, 1, 1), date(2024, 2, 1), **args) == []
    split["on"] = True
    notes = sync(api, s, Ids(), ["X"], date(2024, 1, 1), date(2024, 2, 5), **args)
    assert "divided by 2" in notes[0] and set(s.bars("X")["close"]) == {50.0}
    assert load_actions(tmp_path / "a.csv")[0].ratio == 2.0


def test_a_day_sent_twice_is_kept_once():
    """The real service sends 31 December 2015 twice for every company."""
    twice = candles(("2015-12-31", 1, 2, 1, 2, 10), ("2015-12-31", 1, 2, 1, 2, 10), ("2015-12-30", 1, 2, 1, 2, 10))
    api = Upstox("t", get=lambda *a, **k: Reply(json.dumps(twice)), pause=0)
    assert api.history("NSE_EQ|X", date(2015, 12, 1), date(2015, 12, 31))["date"].tolist() == [date(2015, 12, 30), date(2015, 12, 31)]


REFUSED = '{"status":"error","errors":[{"errorCode":"UDAPI100011","message":"Invalid Instrument key"}]}'


class Market:
    """A pretend Upstox: one table of bars for each ISIN. An ISIN it doesn't know is refused, like the real one.

    Just after midnight in India the real one leaves out yesterday if yesterday is the last day asked for."""

    def __init__(self, **bars):
        self.bars, self.asked, self.yesterday = bars, [], None

    def __call__(self, url, **_):
        key, end, start = url.split("/")[-5].split("%7C")[-1], url.split("/")[-2], url.split("/")[-1]
        self.asked.append((key, start, end))
        if key not in self.bars:
            return Reply(REFUSED, 400)
        b = self.bars[key]
        b = b[(b["date"] >= date.fromisoformat(start)) & (b["date"] <= date.fromisoformat(end))]
        if end == str(self.yesterday):
            b = b[b["date"] < self.yesterday]
        return Reply(json.dumps(candles(*[tuple(map(str, r[:1])) + tuple(map(float, r[1:])) for r in b.itertuples(index=False)])))


class Ids:
    def __init__(self, **isins):
        self._isins = isins

    def isins(self, cid):
        return self._isins[cid]


def test_sync_passes_over_isins_upstox_has_forgotten(tmp_path):
    """After a split Upstox drops the old ISIN and gives the whole past under the new one. A company
    that no longer exists, such as HDFC Ltd, is refused altogether and must not stop the others."""
    b = frame([(10, 10, 10, 10, 5)] * 20)
    api, store = Upstox("t", get=Market(ETF=b, NEW=b), pause=0), Store(tmp_path / "b")
    notes = sync(api, store, Ids(AAA=["OLD", "NEW"], GONE=["DEAD"]), ["AAA", "GONE"], date(2024, 1, 1), date(2024, 1, 26),
                 actions_csv=tmp_path / "a.csv", etf="NSE_EQ|ETF")
    assert len(store.bars("AAA")) == 20 and not store.has("GONE")
    assert len(notes) == 1 and "GONE" in notes[0]


# --- the free history, plus the newest days from Upstox
START, FREE, ALL = "2024-01-01", 15, 18                     # the free files hold 15 days, Upstox 18


@pytest.fixture
def add(tmp_path):
    """Store 15 days for NIFTYBEES and AAA, then add what Upstox has of 18. Returns the store, the notes and what was asked."""
    def run(upstox, free=None, known=frozenset(), cids=("AAA",)):
        store = Store(tmp_path / "bars")
        flat = frame([(100, 101, 99, 100, 1000)] * ALL, START)
        store.replace("NIFTYBEES", flat.head(FREE))
        store.replace("AAA", (flat if free is None else free).head(FREE))
        service = Market(ETF=flat, **({} if upstox is None else {"INE1": upstox}))
        notes = top_up(Upstox("t", get=service, pause=0), store, Ids(AAA=["INE0", "INE1"], BBB=["INE9"]), cids, flat["date"].iloc[-1], known, etf="NSE_EQ|ETF")
        return store, notes, service.asked
    return run


def test_new_days_are_added_and_stored_days_never_change(add):
    rows = [(100, 101, 99, 100, 1000)] * FREE + [(100, 103, 100, 102, 1100), (102, 104, 101, 103, 1200), (103, 105, 102, 104, 1300)]
    upstox = frame(rows, START).astype({"close": float})
    upstox.loc[3, "close"] = 100.4                          # a tiny disagreement about an old day changes nothing
    store, notes, asked = add(upstox)
    got = store.bars("AAA")
    assert notes == [] and len(got) == ALL and got["close"].tolist()[-3:] == [102, 103, 104]
    assert got["close"].tolist()[:FREE] == [100.0] * FREE
    assert store.bars("NIFTYBEES")["date"].iloc[-1] == got["date"].iloc[-1]
    assert {k for k, _, _ in asked} == {"ETF", "INE1"}      # only the present ISIN is asked for


def test_a_false_opening_price_from_upstox_is_cleaned_too(add):
    rows = [(100, 101, 99, 100, 1000)] * FREE + [(80, 101, 80, 100, 1000)] + [(100, 101, 99, 100, 1000)] * 2
    store, _, _ = add(frame(rows, START))
    assert store.bars("AAA")["open"].tolist()[FREE] == 100


@pytest.mark.parametrize("new_shares", [2, 1.1])         # a 1:1 bonus, and a 1:10 one, which looks like an ordinary bad day
def test_a_company_waits_when_the_two_sources_are_on_different_scales(add, new_shares):
    """Upstox has already corrected the past for a bonus, and the weekly files have not."""
    price = round(100 / new_shares, 2)
    store, notes, _ = add(frame([(price, price * 1.01, price * 0.99, price, 1000 * new_shares)] * ALL, START))
    assert len(store.bars("AAA")) == FREE and len(store.bars("NIFTYBEES")) == ALL
    assert len(notes) == 1 and "AAA" in notes[0] and "split" in notes[0]


def test_a_split_that_nobody_has_corrected_yet_is_not_joined_on(add):
    """On the day itself both sources may still show the old scale, and the new bar is at half the price."""
    rows = [(100, 101, 99, 100, 1000)] * FREE + [(50, 50.5, 49.5, 50, 2000)] * 3
    store, notes, _ = add(frame(rows, START))
    assert len(store.bars("AAA")) == FREE and "AAA" in notes[0] and "-50%" in notes[0]
    day = frame(rows, START)["date"].iloc[FREE]
    store, notes, _ = add(frame(rows, START), known={("AAA", day)})        # you have checked it: a real move
    assert len(store.bars("AAA")) == ALL and notes == []


def test_volume_left_uncorrected_after_a_bonus_is_pointed_out(add):
    """What happened to TECHM on 30 November 2026: the free file halved old prices and not old volumes."""
    upstox = frame([(100, 101, 99, 100, 2000)] * 10 + [(100, 101, 99, 100, 1000)] * 8, START)
    store, (note,), _ = add(upstox)
    assert len(store.bars("AAA")) == ALL                    # the prices are fine, so the days are added
    assert "AAA" in note and "2 times" in note and str(upstox["date"].iloc[10]) in note and "corporate_events.csv" in note


def test_a_new_isin_or_a_missing_company_stops_nobody_else(add):
    store, notes, _ = add(None, cids=("AAA", "BBB"))        # INE1 is unknown to Upstox, and BBB was never stored
    assert len(store.bars("NIFTYBEES")) == ALL and len(store.bars("AAA")) == FREE
    assert len(notes) == 2 and "universe update" in notes[0] and "BBB" in notes[1]


def test_nothing_is_asked_when_every_day_is_already_there(tmp_path):
    store, b = Store(tmp_path), frame([(1, 1, 1, 1, 1)] * 5)
    store.replace("NIFTYBEES", b)
    api = Upstox("t", get=lambda *a, **k: pytest.fail("asked the network"), pause=0)
    assert top_up(api, store, Ids(), [], b["date"].iloc[-1], etf="NSE_EQ|ETF") == []


def test_yesterday_is_there_just_after_midnight_and_an_unfinished_day_is_not(tmp_path):
    b = frame([(100, 101, 99, 100, 1000)] * 20, START)       # the last of them is still going on
    service, yesterday, store = Market(ETF=b), b["date"].iloc[-2], Store(tmp_path)
    service.yesterday = yesterday
    store.replace("NIFTYBEES", b.head(15))
    assert top_up(Upstox("t", get=service, pause=0), store, Ids(), [], yesterday, etf="NSE_EQ|ETF") == []
    assert store.bars("NIFTYBEES")["date"].iloc[-1] == yesterday


def test_no_internet_is_said_plainly_and_without_the_token():
    import requests

    def dead(*a, **k):
        raise requests.ConnectionError("Bearer secret-token")
    with pytest.raises(UpstoxError, match="internet") as e:
        Upstox("secret-token", get=dead, pause=0).today("X")
    assert "secret-token" not in str(e.value) and e.value.__cause__ is None
