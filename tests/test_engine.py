"""Fills, stops, safety rules and profit, with the arithmetic written out."""
import numpy as np
import pandas as pd
import pytest

from conftest import flat_market
from quant.engine import Engine, run
from quant.ledger import Ledger, Target
from quant.portfolio import build_targets, s0, s1

ETF = "NIFTYBEES"
FLAT = (100, 101, 99, 100)


@pytest.fixture
def plain(cfg):
    """No costs, slippage or limits, so results can be worked out by eye."""
    off = {f"costs.{k}": 0.0 for k in cfg.to_dict()["costs"]}
    return cfg.with_values(off | {"fills.slippage": 0.0, "fills.use_limits": False})


def want(*pairs):
    return lambda i, held, equity, factor: [Target(c, q) for c, q in pairs]


def market(rows, extra=None):
    return flat_market({ETF: [FLAT] * len(rows), "X": rows, **(extra or {})})


def test_a_decision_fills_at_the_next_open_with_slippage_and_charges(cfg):
    m = market([FLAT, (100.5, 103, 100, 102), (104, 105, 103, 104)])
    c = cfg.with_values({"portfolio.n_hold": 1})
    r = run(m, c, want(("X", 10)), [], 0, 2, 10_000.0)
    fill = r.fills[0]
    assert (fill.day, fill.qty) == (m.days[1], 10)
    assert fill.price == pytest.approx(100.5 * 1.001)
    value = 10 * 100.5 * 1.001
    charges = value * (0.001 + (0.0000307 + 0.000001) * 1.18 + 0.00015)
    assert fill.charges == pytest.approx(charges)
    assert r.equity.iloc[1] == pytest.approx(10_000 - value - charges + 10 * 102)


def test_profit_of_a_round_trip_includes_both_sides_of_the_charges(cfg):
    m = market([FLAT, FLAT, (110, 111, 109, 110), FLAT])
    decide = lambda i, held, equity, factor: [] if held else [Target("X", 10)]
    r = run(m, cfg, decide, [1], 0, 3, 10_000.0)
    (t,) = r.trades
    assert t.buy_price == pytest.approx(100.1) and t.sell_price == pytest.approx(109.89)
    assert t.charges == pytest.approx(sum(f.charges for f in r.fills))
    assert t.pnl == pytest.approx((109.89 - 100.1) * 10 - t.charges)
    assert r.equity.iloc[-1] - 10_000 == pytest.approx(t.pnl)          # all cash again: the books balance


def test_the_books_always_balance(data, cfg):
    from quant.research import backtest_s2, momentum_scores
    rows = [i for i in data.month_ends if data.members.on(i)][2:]
    r = backtest_s2(data, cfg.with_values({"exits.enabled": True}), momentum_scores(data, rows), 120_000.0, safety=True)
    m, last = data.market, len(data.market.days) - 1
    open_gain = sum((m.last_close[last, m.col[c]] - p.avg_price) * p.qty - p.buy_charges for c, p in r.ledger.positions.items())
    assert len(r.trades) > 20
    assert r.equity.iloc[-1] == pytest.approx(120_000 + sum(t.pnl for t in r.trades) + open_gain, abs=0.01)
    assert r.ledger.cash >= 0


def test_a_buy_above_its_limit_waits_and_is_dropped_after_three_tries(cfg):
    up = [(100 * 1.02 ** k, 100 * 1.02 ** k * 1.01, 100 * 1.02 ** k * 0.999, 100 * 1.02 ** k) for k in range(6)]
    r = run(market(up), cfg, want(("X", 10)), [], 0, 5, 10_000.0)
    assert r.fills == [] and len(r.skipped) == 3
    calm = [FLAT, (102, 103, 101, 102), (102.5, 103, 102, 102.5), FLAT]
    r = run(market(calm), cfg, want(("X", 10)), [], 0, 3, 10_000.0)
    assert [f.day for f in r.fills] == [r.equity.index[2]]             # second try, measured from the new close


def test_a_share_stuck_at_its_circuit_limit_cannot_be_traded(plain):
    stuck = (120, 120, 120, 120)
    r = run(market([FLAT, stuck, FLAT]), plain, want(("X", 10)), [], 0, 2, 10_000.0)
    assert [f.day for f in r.fills] == [r.equity.index[2]]


def test_sales_happen_before_buys_and_buys_shrink_to_the_cash(plain):
    m = market([FLAT] * 4, {"Y": [FLAT] * 4})
    decide = lambda i, held, equity, factor: [Target("X", 100)] if not held else [Target("Y", 500)]
    r = run(m, plain, decide, [1], 0, 3, 10_000.0)
    assert [(f.cid, f.qty) for f in r.fills] == [("X", 100), ("X", -100), ("Y", 100)]


def test_a_company_that_stops_trading_is_sold_at_its_last_close(plain):
    r = run(market([FLAT, FLAT, (90, 91, 89, 90), None, None]), plain, want(("X", 10)), [], 0, 4, 10_000.0)
    assert (r.fills[-1].price, r.fills[-1].flag) == (90, "data_ended")


def test_a_day_without_a_bar_makes_a_sale_wait(plain):
    m = market([FLAT, FLAT, None, (105, 106, 104, 105), FLAT])
    r = run(m, plain, lambda i, held, *_: [] if held else [Target("X", 10)], [1], 0, 4, 10_000.0)
    assert (r.fills[-1].day, r.fills[-1].price) == (m.days[3], 105)


# --- exits
def exits(plain, **more):
    return plain.with_values({"exits.enabled": True, **more})


def test_stop_loss_sells_at_the_stop(plain):
    r = run(market([FLAT, FLAT, (98, 99, 93, 95), FLAT]), exits(plain), want(("X", 10)), [], 0, 3, 10_000.0)
    assert (r.trades[0].reason, r.trades[0].sell_price) == ("stop_loss", pytest.approx(94))
    assert r.trades[0].pnl == pytest.approx(-60)


def test_a_gap_below_the_stop_sells_at_the_worse_open(plain):
    r = run(market([FLAT, FLAT, (90, 91, 88, 89), FLAT]), exits(plain), want(("X", 10)), [], 0, 3, 10_000.0)
    assert r.trades[0].sell_price == 90


def test_no_stop_on_the_day_of_purchase(plain):
    r = run(market([FLAT, (100, 101, 80, 85), (86, 88, 85, 86)]), exits(plain), want(("X", 10)), [], 0, 2, 10_000.0)
    assert r.fills[-1].day == r.equity.index[2]


def test_trailing_stop_starts_after_a_12_percent_gain(plain):
    rows = [FLAT, FLAT, (105, 111, 104, 110), (112, 121, 111, 120), (118, 119, 112, 113), FLAT]
    r = run(market(rows), exits(plain), want(("X", 10)), [], 0, 5, 10_000.0)
    assert r.trades[0].reason == "trailing_stop" and r.trades[0].sell_price == pytest.approx(120 * 0.94)
    rows = [FLAT, FLAT, (105, 111, 104, 110), (109, 110, 102, 103), FLAT]        # only +10%, so no trailing stop yet
    assert run(market(rows), exits(plain), want(("X", 10)), [], 0, 4, 10_000.0).trades == []


# --- splits
def test_a_bonus_does_not_change_the_value(cfg):
    led = Ledger(10_000, cfg)
    led.buy("X", flat_market({ETF: [FLAT]}).days[0], 11, 100.0)
    before = led.value({"X": 100.0})
    led.corporate_action("X", 1.5, 100 / 1.5)
    assert led.positions["X"].qty == 16 and led.value({"X": 100 / 1.5}) == pytest.approx(before)


def test_saving_and_loading_gives_the_same_engine(data, cfg):
    from quant.portfolio import s2
    from quant.research import momentum_scores
    rows = [i for i in data.month_ends if data.members.on(i)]
    decide = s2(data.market, cfg, momentum_scores(data, rows))
    a = Engine(data.market, cfg, decide, 120_000.0, safety=True)
    b = Engine(data.market, cfg, decide, 120_000.0, safety=True)
    for i in range(rows[2], rows[8]):
        a.step(i, i in rows)
        b.step(i, i in rows)
        b = Engine(data.market, cfg, decide, 1.0, safety=True).restore(b.state())
    assert a.equity == b.equity and a.ledger.trades == b.ledger.trades and a.ledger.trades


# --- choosing shares
def order(*names):
    return [(c, -k) for k, c in enumerate(names)]


def test_kept_dropped_and_new_names(cfg):
    names = list("ABCDEFGHIJ")
    got = build_targets(order(*names), {"C": 10, "F": 10, "G": 10}, dict.fromkeys(names, 100.0), 4_000 / 0.98, 1.0, cfg)
    assert [(t.cid, t.qty) for t in got] == [("C", 10), ("F", 10), ("A", 10), ("B", 10)]        # G is ranked 7th: out


def test_max_swaps_limits_the_turnover(cfg):
    names = list("ABCDEFGHIJ")
    c = cfg.with_values({"portfolio.max_swaps": 1})
    got = build_targets(order(*names), dict.fromkeys("GHIJ", 10), dict.fromkeys(names, 100.0), 4_000 / 0.98, 1.0, c)
    assert [t.cid for t in got] == ["G", "H", "I", "A"]


def test_a_share_that_costs_more_than_its_slot_is_passed_over(cfg):
    names, prices = list("ABCDEF"), dict.fromkeys("ABCDEF", 100.0) | {"A": 5_000.0}
    got = build_targets(order(*names), {}, prices, 4_000 / 0.98, 1.0, cfg)
    assert [t.cid for t in got] == ["B", "C", "D", "E"]


def test_small_drifts_are_not_traded(cfg):
    names = list("ABCDEF")
    held = {"A": 9, "B": 14}
    got = build_targets(order(*names), held, dict.fromkeys(names, 100.0), 4_000 / 0.98, 1.0, cfg)
    assert [(t.cid, t.qty) for t in got][:2] == [("A", 9), ("B", 10)]


def test_ties_are_settled_by_name(cfg):
    from quant.portfolio import ranked
    assert [c for c, _ in ranked(pd.Series({"B": 1.0, "A": 1.0, "C": 2.0}))] == ["C", "A", "B"]


# --- S0, S1 and the safety rules
def test_s1_matches_a_separate_calculation(data, cfg):
    """S1 done again the slow way, straight from the rules in the plan, with limits and costs off."""
    m, c = data.market, cfg.with_values({f"costs.{k}": 0.0 for k in cfg.to_dict()["costs"]} |
                                        {"fills.slippage": 0.0, "fills.use_limits": False, "portfolio.regime_days": 50})
    start, last = 60, len(m.days) - 1
    r = run(m, c, s1(m, c), range(start, last + 1), start, last, 100_000.0)
    o, k = m.O[:, m.col[ETF]], m.C[:, m.col[ETF]]
    cash, units = 100_000.0, 0
    for i in range(start, last):
        up = k[i] > np.mean(k[i - 49:i + 1])
        if up and units == 0:
            units = int(0.95 * cash / k[i])
            units = min(units, int(cash / o[i + 1]))
            cash -= units * o[i + 1]
        elif not up and units:
            cash += units * o[i + 1]
            units = 0
    assert r.equity.iloc[-1] == pytest.approx(cash + units * k[last], abs=0.01)
    assert len(r.trades) > 5


def test_s0_buys_once(data, cfg):
    m = data.market
    r = run(m, cfg, s0(m, cfg), range(300, 900), 300, 900, 10_000.0)
    assert len(r.fills) == 1 and r.trades == []


def test_a_25_percent_fall_pauses_buying(plain):
    fall = [FLAT, FLAT, (75, 76, 70, 72), *[(72, 73, 71, 72)] * 5]
    m = market(fall, {"Y": [FLAT] * 8})
    c = plain.with_values({"safety.pause_days": 3})
    decide = lambda i, held, equity, factor: [Target("X", 100)] if i < 2 else [Target("Y", 10)]
    r = run(m, c, decide, range(1, 8), 0, 7, 10_000.0, safety=True)
    buys = [m.days.index(f.day) for f in r.fills if f.cid == "Y"]
    assert buys[0] == 6                                    # paused after day 2, may decide again on day 5
    assert run(m, c, decide, range(1, 8), 0, 7, 10_000.0, safety=False).fills[1].day == m.days[3]


def test_a_15_percent_fall_halves_the_invested_share(plain):
    seen = []
    m = market([FLAT, FLAT, (84, 85, 83, 84), (84, 85, 83, 84)])
    run(m, plain, lambda i, held, equity, factor: seen.append(factor) or [Target("X", 100)], [2], 0, 3, 10_000.0, safety=True)
    assert seen == [1.0, 0.5]
