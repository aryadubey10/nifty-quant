"""Features, labels, the model and the walk through time. Mostly: does anything see the future?"""
import copy
from datetime import date

import numpy as np
import pandas as pd
import pytest

from quant.dataset import Learner, open_dataset
from quant.features import CORE, names, rank_scale, raw_features
from quant.labels import label_end
from quant.model import OnlineRidge, decay_for
from quant.research import walk_forward


def test_momentum_uses_the_days_the_plan_says():
    p = pd.Series(np.arange(1, 301, dtype=float))
    b = pd.DataFrame({"open": p, "high": p + 1, "low": p - 0.5, "close": p, "volume": 10.0})
    f = raw_features(b).iloc[299]                          # price 300 on the last row
    assert f["mom_12_1"] == pytest.approx(279 / 48 - 1)
    assert f["mom_6_1"] == pytest.approx(279 / 174 - 1)
    assert f["rev_5"] == pytest.approx(300 / 295 - 1) and f["high_52w"] == 1.0
    assert raw_features(b).iloc[251].isna()["mom_12_1"] and not raw_features(b).iloc[252].isna()["mom_12_1"]


@pytest.mark.parametrize("features", ["core9", "candle13"])
def test_features_do_not_change_when_the_future_is_removed(world, cfg, features):
    c = cfg.with_values({"model.features": features})
    full, cut = open_dataset(c, date(2022, 3, 16), world), open_dataset(c, date(2021, 5, 14), world)
    i = len(cut.market.days) - 1
    pd.testing.assert_frame_equal(full.x(i), cut.x(i))
    assert list(cut.x(i).columns) == list(names(features))


def test_ranks_run_from_minus_half_to_half(data):
    x = data.x(900)
    assert list(x.columns) == list(CORE)
    assert (x["rev_21"].min(), x["rev_21"].max()) == (-0.5, 0.5)
    tied = rank_scale(pd.DataFrame({"a": [1.0, 2.0, 2.0, 3.0]}))["a"]
    assert tied.tolist() == [-0.5, 0.0, 0.0, 0.5]
    assert rank_scale(pd.DataFrame({"a": [7.0]}))["a"].tolist() == [0.0]


def test_a_company_joins_the_ranking_only_after_the_list_that_adds_it(data):
    m = data.market
    before, after = m.row[date(2020, 6, 29)], m.row[date(2020, 7, 1)]
    assert "CO15" not in data.members.on(before) and "CO15" in data.members.on(after)


def test_a_day_label_runs_from_one_open_to_the_next(data):
    m, i = data.market, 900
    y = data.y("1d", i)
    raw = pd.Series({c: m.O[i + 2, m.col[c]] / m.O[i + 1, m.col[c]] - 1 for c in y.index})
    pd.testing.assert_series_equal(y, raw - raw.mean())


def test_a_month_label_ends_at_the_next_month_end(data):
    m, i = data.market, data.month_ends[-3]
    end = data.month_ends[-2]
    y = data.y("1m", i)
    c = y.index[0]
    raw = pd.Series({k: m.C[end, m.col[k]] / m.O[i + 1, m.col[k]] - 1 for k in y.index})
    assert y[c] == pytest.approx(raw[c] - raw.mean())
    assert label_end("1y", data.month_ends[0], data.month_ends, 9999) == (data.month_ends[12], "close")


def test_a_label_that_is_not_finished_does_not_exist(data):
    assert data.y("1m", data.month_ends[-1]) is None and data.y("1d", len(data.market.days) - 2) is None


# --- the model
def batches(n, seed=1, k=4):
    rng = np.random.default_rng(seed)
    w = np.array([1.0, -0.5, 0.2, 0.0])
    for t in range(n):
        X = rng.normal(size=(30, k))
        yield X, X @ w + rng.normal(size=30) * 0.5, date(2020, 1, 1) + pd.Timedelta(days=t)


@pytest.mark.parametrize("half_life", [0.0, 2.0])
def test_learning_in_batches_equals_one_big_weighted_fit(half_life):
    d, k = decay_for(half_life, 12), 4
    m, got = OnlineRidge(k, 0.1, d), list(batches(20))
    for X, y, t in got:
        m.update(X, y, t)
    w = [d ** (len(got) - 1 - t) for t in range(len(got))]
    A = sum(wt * X.T @ X for wt, (X, _, _) in zip(w, got))
    b = sum(wt * X.T @ y for wt, (X, y, _) in zip(w, got))
    np.testing.assert_allclose(m.weights(), np.linalg.solve(A + 0.1 * np.trace(A) / k * np.eye(k), b))


def test_the_same_batch_is_never_learned_twice_and_saving_changes_nothing():
    m = OnlineRidge(4, 0.1, 0.9)
    for X, y, t in batches(5):
        m.update(X, y, t)
        m.update(X, y, t)
    assert m.batches == 5
    np.testing.assert_array_equal(OnlineRidge.from_json(m.to_json()).weights(), m.weights())


def test_the_error_of_a_score_shrinks_as_evidence_grows():
    m, x, seen = OnlineRidge(4, 0.01, 1.0), np.ones((1, 4)), []
    for X, y, t in batches(40):
        m.update(X, y, t)
        seen.append(m.score_error(x)[0])
    assert seen[-1] < seen[4] / 2
    assert abs(m.weights() @ x[0] - 0.7) < 4 * seen[-1]


# --- walking through time
def with_setting(data, name, value):
    """The same made-up market, with one setting changed."""
    other = copy.copy(data)
    other.cfg = data.cfg.with_values({name: value})
    return other


def with_learning(data, learn):
    return with_setting(data, "model.1m.learn", learn)


def test_how_often_s2_decides_is_a_setting(data):
    a, b = data.month_ends[-4], data.month_ends[-1]
    rows = lambda decide: with_setting(data, "portfolio.decide", decide).decision_rows(a, b)
    assert rows("month") == data.month_ends[-4:]
    assert rows("week") == [i for i in data.steps["1w"] if a <= i <= b] and len(rows("week")) > 10
    assert rows("day") == list(range(a, b + 1))
    with pytest.raises(ValueError, match="month, week or day"):
        rows("fortnight")


@pytest.mark.parametrize("learn", ["steps", "daily"])
@pytest.mark.parametrize("horizon", ["1d", "1w", "1m", "1y"])
def test_no_batch_is_learned_before_its_result_is_known(data, horizon, learn):
    learner = Learner(data, horizon, 0.0, 0.1, learn=learn)
    for i in range(len(data.market.days)):
        learner.learn_upto(i)
    assert len(learner.log) > 3
    for batch, when in learner.log:
        assert data.known_at(horizon, batch, learner.daily) <= when and when > batch


@pytest.mark.parametrize("learn", ["steps", "daily"])
def test_scores_do_not_change_when_the_future_is_removed(world, cfg, learn):
    c = cfg.with_values({"model.1m.learn": learn})
    data, cut = open_dataset(c, date(2022, 3, 16), world), open_dataset(c, date(2021, 5, 14), world)
    for h in ("1d", "1m"):
        rows = [i for i in cut.steps[h] if cut.market.days[i] >= date(2021, 3, 1)]
        a = walk_forward(data, h, 0.0, 0.1, date.min, date.max, rows).scores
        b = walk_forward(cut, h, 0.0, 0.1, date.min, date.max, rows).scores
        assert a.keys() == b.keys() and a
        for i in a:
            pd.testing.assert_series_equal(a[i], b[i])


@pytest.mark.parametrize("learn", ["steps", "daily"])
def test_a_frozen_model_stops_changing(data, learn):
    stop = date(2021, 6, 30)
    learner = Learner(data, "1m", 0.0, 0.1, freeze_after=stop, learn=learn)
    learner.learn_upto(data.market.row[date(2021, 7, 30)])
    then = learner.model.weights()
    learner.learn_upto(len(data.market.days) - 1)
    np.testing.assert_array_equal(then, learner.model.weights())
    assert data.known_at("1m", learner.log[-1][0], learner.daily) <= data.market.row[stop]


# --- learning from every day, not only from week-ends and month-ends
@pytest.mark.parametrize("horizon,wait", [("1d", 2), ("1w", 5), ("1m", 21), ("1y", 252)])
def test_learning_every_day_leaves_out_only_results_that_do_not_exist_yet(data, horizon, wait):
    last = len(data.market.days) - 1
    learner = Learner(data, horizon, 0.0, 0.1, learn="daily")
    learner.learn_upto(last)
    learned = [row for row, _ in learner.log]
    assert learned == list(range(learned[0], last - wait + 1))          # no day skipped, up to the newest complete result
    assert learned[0] == min(i for i in range(last) if len(data.x(i)) > 1)


def test_an_every_day_month_lesson_runs_21_trading_days(data):
    m, i = data.market, 900
    y = data.y("1m", i, daily=True)
    raw = pd.Series({c: m.last_close[i + 21, m.col[c]] / m.O[i + 1, m.col[c]] - 1 for c in y.index})
    pd.testing.assert_series_equal(y, raw - raw.mean())
    assert len(y) > 10 and data.y("1m", len(m.days) - 21, daily=True) is None


def test_learning_every_day_scores_the_same_days(data, short_warm_up):
    """More lessons are not more months of evidence, so the first score comes no sooner. This also
    lets the two ways of learning be compared on exactly the same month-ends."""
    a, b = (walk_forward(with_learning(data, learn), "1m", 0.0, 0.1, date.min, date.max) for learn in ("steps", "daily"))
    assert a.scores.keys() == b.scores.keys() and len(a.scores) > 10
    assert list(a.ic.index) == list(b.ic.index) and not a.ic.equals(b.ic)
    assert b.learner.model.batches > 15 * a.learner.model.batches


def test_overlapping_lessons_do_not_make_the_model_look_surer(data, short_warm_up):
    """Two month-long lessons that start a day apart share 20 of their 21 days. Counting them as
    separate evidence would make every score look about 4.6 times surer than it is."""
    row = data.month_ends[-3]
    steps, daily = (walk_forward(with_learning(data, learn), "1m", 0.0, 0.1, date.min, date.max, [row]).errors[row]
                    for learn in ("steps", "daily"))
    assert 0.6 < (daily / steps).median() < 1.6


def test_a_half_life_means_the_same_time_however_often_the_model_learns(data):
    assert Learner(data, "1m", 2.0, 0.1, learn="steps").model.decay == pytest.approx(0.5 ** (1 / 24))
    assert Learner(data, "1m", 2.0, 0.1, learn="daily").model.decay == pytest.approx(0.5 ** (1 / 504))


def test_the_way_of_learning_comes_from_the_settings_and_a_typing_mistake_is_refused(data, cfg):
    assert not Learner(with_learning(data, "steps"), "1m", 0.0, 0.1).daily
    assert Learner(with_learning(data, "daily"), "1m", 0.0, 0.1).daily
    with pytest.raises(ValueError, match="daily"):
        Learner(data, "1m", 0.0, 0.1, learn="dayly")


def test_walk_finds_a_signal_that_was_planted(world, cfg):
    """Build a market where yesterday's return predicts tomorrow's, and check the model sees it."""
    d = open_dataset(cfg, date(2022, 3, 16), world)
    x = d.panel
    rng = np.random.default_rng(3)
    for i in range(len(d.market.days)):
        base = d.x(i)
        if len(base):
            d._y["1d", i] = (base["rev_1"] * 0.02 + rng.normal(0, 0.005, len(base))) if i + 2 < len(d.market.days) else None
    walk = walk_forward(d, "1d", 0.0, 0.1, date.min, date.max)
    assert walk.ic.mean() > 0.5
    w = dict(zip(x.names, walk.learner.model.weights()))
    assert max(w, key=lambda k: abs(w[k])) == "rev_1"


def test_dataset_needs_the_etf(tmp_path, cfg):
    with pytest.raises(FileNotFoundError):
        open_dataset(cfg, date(2021, 1, 1), tmp_path)
