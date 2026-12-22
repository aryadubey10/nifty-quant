"""Scout, bear, the brief, and the Kronos adapter (with a stand-in for the model)."""
import json
import sys
from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from conftest import LAST, PROJECT, flat_market
from quant import kronos_adapter as K
from quant.bear import Bear, Veto, load_blocklist, rsi
from quant.desk import desk_day, write_desk
from quant.rankings import learners, rank_final
from quant.scout import scan
from quant.store import Market


def crowd(volumes, last_close=100.0):
    n = len(volumes)
    m = flat_market({"NIFTYBEES": [(100, 101, 99, 100)] * n, "X": [(100, 101, 99, 100)] * (n - 1) + [(100, 110, 99, last_close)]})
    m.V[:, m.col["X"]] = volumes
    return m


def test_scout_flags_only_big_volume_with_a_real_move(cfg):
    quiet, busy = [1e6] * 25, [1e6] * 24 + [3e6]
    assert scan(crowd(busy, 104.0), 24, ["X"], cfg).flags[0].volume_ratio == 3.0
    assert scan(crowd(quiet, 104.0), 24, ["X"], cfg).flags == []
    assert scan(crowd(busy, 101.0), 24, ["X"], cfg).flags == []       # +1% is under the 2% line
    assert [n for _, n in scan(crowd(busy, 104.0), 24, ["X", "GONE"], cfg).funnel] == [2, 1, 1, 1, 1]


def test_scout_does_not_see_tomorrow(data, cfg):
    i = 800
    cut = data.market.upto(data.market.days[i])
    assert scan(data.market, i, data.members.on(i), cfg) == scan(cut, i, data.members.on(i), cfg)


def test_rsi_by_hand():
    up = pd.DataFrame({"a": np.arange(100.0, 130.0)})
    assert rsi(up)["a"].iloc[-1] == 100
    zigzag = pd.DataFrame({"a": [100, 101] * 30})
    assert rsi(zigzag)["a"].iloc[-1] == pytest.approx(50, abs=5)


def test_the_bear_always_finds_three_and_puts_serious_ones_first(data):
    bear, i = Bear(data.market), 900
    members = data.members.on(i)
    for c in members:
        got = bear.objections(i, c, members, 0.001, 0.002)
        assert len(got) >= 3 and [o.serious for o in got] == sorted((o.serious for o in got), reverse=True)
        assert "unsure" in {o.code for o in got if o.serious}          # a score smaller than its own error


def test_the_bear_reads_a_falling_share_correctly():
    n = 260
    rows = [(100, 101, 99, 100)] * n
    fall = [(100, 101, 99, 100)] * (n - 1) + [(100, 100, 84, 85)]
    m = flat_market({"NIFTYBEES": rows, "X": fall})
    codes = {o.code: o for o in Bear(m).objections(n - 1, "X", ["X"])}
    assert codes["trend"].serious and codes["falling"].serious and codes["jumpy"].serious
    assert "15%" in codes["jumpy"].text and not codes["far_from_high"].serious


def test_the_bear_does_not_see_tomorrow(data):
    i, c = 900, "CO05"
    cut = data.market.upto(data.market.days[i])
    members = data.members.on(i)
    assert Bear(data.market).objections(i, c, members) == Bear(cut).objections(i, c, members)


def test_veto_and_blocklist(data, cfg, tmp_path):
    (tmp_path / "b.csv").write_text(f"# note\ncid,from,until,reason\nCO02,{date(2020, 1, 1)},,surveillance\n")
    i, bear = 900, Bear(data.market)
    v = Veto(bear, cfg, data.members.on, {}, {}, load_blocklist(tmp_path / "b.csv"))
    assert v(i, "CO02") and not v(i, "CO03")                 # bear_veto is 0, so only the list counts
    strict = Veto(bear, cfg.with_values({"desk.bear_veto": 1}), data.members.on, {}, {}, [])
    assert {c for c in data.members.on(i) if strict(i, c)} == {c for c in data.members.on(i) if strict.count(i, c) >= 1}


def test_the_brief_holds_only_numbers_from_the_engine(root, cfg, data, short_warm_up):
    from quant.ids import CompanyIds
    r = rank_final(data, root, LAST, CompanyIds.load(root / "vendor/pit-universe"))
    i = len(data.market.days) - 1
    d = desk_day(data.market, i, data.members.on(i), r.scores["1m"], r.errors["1m"], Bear(data.market), cfg)
    path = write_desk(root, LAST, d, r.table, [{"side": "BUY", "qty": 3, "symbol": "CO01", "limit": 101.0, "attempt": 1}], [], "untested")
    text = path.read_text()
    assert text.count("\n| ") >= 12 and "BUY 3 CO01" in text and "nan" not in text.lower()
    chat = [json.loads(x) for x in (path.parent / "chat.jsonl").read_text().splitlines()]
    assert [c["who"] for c in chat] == ["Scout", "Filter", "Model", "Bear", "Risk"]
    ask = json.loads((path.parent / "why_request.json").read_text())
    assert "CO01" in ask["companies"] and any("may not add" in x for x in ask["rules"])


# --- Kronos
class FakePredictor:
    """Says every share will rise by a set amount, plus noise, in the shape Kronos returns."""

    def __init__(self):
        self.seen = []

    def predict_batch(self, frames, past, future, pred_len, T, top_p, sample_count, verbose):
        assert sample_count == 1 and len({len(f) for f in frames}) == 1
        assert all(list(f.columns) == ["open", "high", "low", "close", "volume", "amount"] for f in frames)
        assert all(len(t) == pred_len and t.min() > p.max() for t, p in zip(future, past))
        self.seen += [(p.iloc[-1], len(f)) for f, p in zip(frames, past)]
        out = []
        for k, f in enumerate(frames):
            path = float(f["close"].iloc[-1]) * (1 + 0.01 * (1 + k % 2) * np.arange(1, pred_len + 1))
            out.append(pd.DataFrame({"close": path}))
        return out


def test_kronos_forecasts_are_built_from_the_past_only(data, monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(manual_seed=lambda s: None))
    p, i = FakePredictor(), 900
    f = K.forecast(p, data.market, i, data.members.on(i), data.calendar, lookback=100, days=5, paths=4)
    assert {(t.date(), n) for t, n in p.seen} == {(data.market.days[i], 100)}
    assert f["score"].iloc[0] == pytest.approx(0.075) and f["spread"].iloc[0] == pytest.approx(0.025)
    assert (f["up_share"] == 1).all()


def test_a_forecast_is_never_revised_and_is_marked_later(root, data):
    m, i = data.market, 900
    actual = pd.Series({c: m.last_close[i + 5, m.col[c]] / m.O[i + 1, m.col[c]] - 1 for c in data.members.on(i)})
    good = pd.DataFrame({"score": actual, "spread": 0.0, "up_share": 0.5})
    path = K.save_forecast(good, m.days[i], root, "small")
    K.save_forecast(-good, m.days[i], root, "small")
    K.save_forecast(-good, m.days[i + 2], root, "small")        # overlaps the first, so it is not counted
    assert K.score_card(m, root, "small") == {"periods": 1, "mean_ic": pytest.approx(1.0), "ic_tstat": 0.0}
    assert path.read_text().startswith("symbol,score")


def test_kronos_setup_is_explained_when_missing(tmp_path):
    with pytest.raises(FileNotFoundError, match="clone"):
        K.load_predictor("small", tmp_path)
    assert (PROJECT / "src/quant/kronos_adapter.py").read_text().count(K.COMMIT) == 1 and Market
