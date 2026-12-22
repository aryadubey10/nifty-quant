"""The log, the budgets and the two locks on the holdout."""
from datetime import date, datetime

import pandas as pd
import pytest

from quant import research as R
from quant.dataset import index_closes, open_dataset

NOW = datetime(2026, 12, 22, 18, 0)


def test_development_data_ends_before_the_holdout(world, cfg):
    assert open_dataset(cfg, cfg.dev_end, world).market.days[-1] <= cfg.dev_end


def test_the_grid_refuses_data_from_after_the_development_years(data, cfg, tmp_path):
    with pytest.raises(R.HoldoutError):
        R.grid(data, cfg, None, R.Trials(tmp_path / "t.csv"), NOW, 1e5)
    with pytest.raises(R.HoldoutError):
        R.trial(data, cfg, "1m", "P1", "x", None, R.Trials(tmp_path / "t.csv"), NOW, 1e5)


def test_the_grid_logs_28_settings_and_then_refuses_a_29th(dev, cfg, world, tmp_path, short_warm_up):
    t = R.Trials(tmp_path / "t.csv")
    got = R.grid(dev, cfg, index_closes(cfg, dev.market, world), t, NOW, 1e5, start=date(2019, 1, 1))
    assert len(got) == 28 and got["mean_ic"][:27].between(-1, 1).all()     # too short for the year model
    assert [len(t.configs("NIFTY50", h)) for h in ("1d", "1w", "1m", "1y")] == [9, 9, 9, 1]
    extra = R.with_params(cfg, "1d", 3.0, 0.5)
    with pytest.raises(R.BudgetError):
        t.check(extra, "1d", "grid", NOW)
    assert t.read()[-1]["metric"] == "refused"
    t.check(R.with_params(cfg, "1d", 2.0, 0.1), "1d", "grid", NOW)       # an old setting may be run again


def test_the_quarter_budget_covers_all_proposals_and_starts_again(cfg, tmp_path):
    t = R.Trials(tmp_path / "t.csv")
    for k in range(R.QUARTER_BUDGET):
        c = cfg.with_values({"portfolio.regime_days": 100 + k})
        t.check(c, "1m", f"P{k % 3}", NOW)
        t.log(c, "1m", f"P{k % 3}", "x", {"mean_ic": 0.0}, NOW)
    c = cfg.with_values({"portfolio.regime_days": 99})
    with pytest.raises(R.BudgetError):
        t.check(c, "1m", "P9", NOW)
    t.check(c, "1m", "P9", datetime(2027, 1, 2))


def test_a_trial_follows_the_setting_for_how_often_s2_decides(world, cfg, tmp_path, short_warm_up):
    got = {}
    for decide in ("month", "day"):
        c = cfg.with_values({"portfolio.decide": decide})
        d = open_dataset(c, c.dev_end, world)
        got[decide] = R.trial(d, c, "1m", "P9", decide, index_closes(c, d.market, world), R.Trials(tmp_path / f"{decide}.csv"), NOW, 1e5)
    month, day = got["month"], got["day"]
    assert day["s2_trades"] > month["s2_trades"] and day["s2_charges"] > month["s2_charges"]
    # The ranking itself is still judged on month-ends, so overlapping months can't flatter it.
    assert (day["ic_count"], day["mean_ic"]) == (month["ic_count"], pytest.approx(month["mean_ic"]))


def test_the_holdout_opens_once_for_each_strategy(cfg, tmp_path):
    path = tmp_path / "h.csv"
    with pytest.raises(R.HoldoutError, match="locked"):
        R.open_holdout("S1", cfg, False, NOW, path)
    R.open_holdout("S1", cfg, True, NOW, path)
    with pytest.raises(R.HoldoutError, match="already used"):
        R.open_holdout("S1", cfg, True, NOW, path)
    R.open_holdout("S2-NIFTY500", cfg, True, NOW, path)


def test_the_gate_sums_run_from_start_to_end(data, cfg, world, short_warm_up):
    # On made-up prices, over made-up years: this checks the sums, not a strategy.
    index = index_closes(cfg, data.market, world)
    b1 = R.gate_b1(data, cfg, date(2021, 1, 1), date(2022, 3, 16), 10_000.0)
    s0, s1 = b1["S0"], b1["S1"]
    assert b1["passed"] == (s1["max_drawdown"] < s0["max_drawdown"] and s1["sharpe"] > s0["sharpe"])
    b2 = R.gate_b2(data, cfg, index, date(2021, 1, 1), date(2022, 2, 28), 120_000.0, 9, 0.01)
    assert set(b2["results"]) == {"S2", "double_costs", "frozen", "momentum", "index"}
    assert b2["results"]["double_costs"]["end"] < b2["results"]["S2"]["end"]
    assert len(b2["checks"]) == 4 and b2["passed"] == all(b2["checks"].values())
    assert 0 <= b2["deflated_sharpe"] <= 1


def test_equal_weight_starts_at_one_and_follows_the_members(data):
    a, b = data.month_ends[15], data.month_ends[17]
    got = R.equal_weight(data, a, b)
    m, members = data.market, data.members.on(a)
    first = pd.Series({c: m.last_close[data.month_ends[16], m.col[c]] / m.last_close[a, m.col[c]] for c in members}).mean()
    assert got.iloc[0] == 1.0 and got[m.days[data.month_ends[16]]] == pytest.approx(first)
    assert len(got) == b - a + 1


def test_scout_study_reports_both_directions(dev, cfg, tmp_path):
    c = cfg.with_values({"desk.scout_volume_ratio": 1.5, "desk.scout_min_move": 0.01, "desk.scout_min_value": 0})
    got = R.scout_study(dev, c, "P5", R.Trials(tmp_path / "t.csv"), NOW)
    assert got["up_flags"] > 20 and got["down_flags"] > 20 and abs(got["up_next5d"]) < 0.02
