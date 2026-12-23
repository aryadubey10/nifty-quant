"""Rankings, paper accounts, the real account and order files."""
import json
from datetime import date

import pandas as pd
import pytest

from conftest import LAST
from quant import engine, paper
from quant.accounts import RealAccount, Refused
from quant.actions import Action
from quant.dataset import open_dataset
from quant.engine import Order
from quant.gates import load_gates, passed, set_gate
from quant.ids import CompanyIds
from quant.rankings import StaleData, rank_final, rank_preview
from quant.signal import check_orders, choose_strategy, write_real_orders
from quant.store import Store


@pytest.fixture
def ids(root):
    return CompanyIds.load(root / "vendor/pit-universe")


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


# --- rankings
def test_ranking_files(root, cfg, data, ids):
    r = rank_final(data, root, LAST, ids)
    t = pd.read_csv(root / f"rankings/{LAST}.csv")
    for h in ("1d", "1w", "1m", "1y"):
        assert sorted(t[f"rank_{h}"]) == list(range(1, len(t) + 1))
    doc = json.loads((root / f"rankings/{LAST}.json").read_text())
    for s in doc["stocks"]:
        for h, why in s["why"].items():
            assert sum(why.values()) == pytest.approx(r.scores[h][s["symbol"]], abs=1e-9)
    assert doc["horizons"]["1m"]["status"] == "untested" and doc["mode"] == "final"
    assert json.loads((root / "rankings/latest.json").read_text())["status"] == "current"


def test_running_twice_changes_nothing(root, data, ids):
    rank_final(data, root, LAST, ids)
    before = files(root / "rankings"), files(root / "state")
    rank_final(data, root, LAST, ids)
    assert (files(root / "rankings"), files(root / "state")) == before


def test_a_saved_model_gives_the_same_ranking_as_learning_from_scratch(root, cfg, ids):
    early = open_dataset(cfg, date(2022, 2, 25), root)
    rank_final(early, root, date(2022, 2, 25), ids)
    later = open_dataset(cfg, LAST, root)
    a = rank_final(later, root, LAST, ids).table
    for p in (root / "state/models").rglob("*.json"):
        p.unlink()
    b = rank_final(later, root, LAST, ids).table
    pd.testing.assert_frame_equal(a, b)


def test_an_old_day_is_not_ranked_with_a_model_that_knows_more(root, cfg, ids):
    early = open_dataset(cfg, date(2022, 2, 25), root)
    a = rank_final(early, root, date(2022, 2, 25), ids).table
    rank_final(open_dataset(cfg, LAST, root), root, LAST, ids)
    b = rank_final(early, root, date(2022, 2, 25), ids).table
    pd.testing.assert_frame_equal(a, b)


def test_stale_prices_write_no_ranking_and_say_so(root, data, ids):
    rank_final(data, root, LAST, ids)
    before = files(root / "rankings")
    with pytest.raises(StaleData, match="prices end on"):
        rank_final(data, root, date(2022, 3, 18), ids)
    after = files(root / "rankings")
    assert before.keys() == after.keys()
    doc = json.loads((root / "rankings/latest.json").read_text())
    assert (doc["status"], doc["data_age_days"], doc["data_date"]) == ("stale: information only", 2, str(LAST))


def test_too_many_missing_companies_is_stale(root, cfg, ids):
    store = Store(root / "data/bars")
    for c in ("CO01", "CO02"):
        b = store.bars(c)
        store.replace(c, b[b["date"] < LAST])
    with pytest.raises(StaleData, match="no bar"):
        rank_final(open_dataset(cfg, LAST, root), root, LAST, ids)


def test_one_missing_company_is_left_out_and_listed(root, cfg, ids):
    c = cfg.with_values({"data.max_missing_share": 0.10})
    store = Store(root / "data/bars")
    b = store.bars("CO01")
    store.replace("CO01", b[b["date"] < LAST])
    r = rank_final(open_dataset(c, LAST, root), root, LAST, ids)
    assert "CO01" not in set(r.table["symbol"]) and "CO01 has no bar" in r.doc["warnings"][0]


def test_locked_days_are_refused(root, cfg, ids):
    c = cfg.with_values({"data.holdout_start": "2022-01-01", "data.holdout_end": "2022-12-31"})
    with pytest.raises(PermissionError, match="locked"):
        rank_final(open_dataset(c, LAST, root), root, LAST, ids)
    assert not (root / "rankings").exists()


def test_a_preview_teaches_the_models_nothing(root, data, ids):
    rank_final(data, root, LAST, ids)
    before = files(root / "state"), files(root / "data")
    rank_preview(data, root, ids)
    assert (files(root / "state"), files(root / "data")) == before
    assert (root / f"rankings/preview/{LAST}.csv").exists()


# --- paper accounts
@pytest.mark.parametrize("account,decide", [("paper_s1", "month"), ("paper_s2", "month"), ("paper_s2", "week"), ("paper_s2", "day")])
def test_paper_day_by_day_equals_the_backtest(root, cfg, account, decide, short_warm_up):
    c = cfg.with_values({"portfolio.regime_days": 30, "portfolio.decide": decide})
    days = [d for d in open_dataset(c, LAST, root).market.days if d >= date(2021, 12, 29)]
    for d in days[::4] + [days[-1]]:                       # some mornings are missed on purpose
        paper.step(open_dataset(c, d, root), account, root, [])
    full = open_dataset(c, LAST, root)
    before = (root / f"state/{account}.json").read_bytes()
    paper.step(full, account, root, [])
    assert (root / f"state/{account}.json").read_bytes() == before
    got = paper.report(full, account, root)
    assert got["paper"] == pytest.approx(got["backtest"], abs=0.01) and got["within_gate_c"]
    assert json.loads(before)["engine"]["ledger"]["fills"]


def test_a_split_needs_your_confirmation_and_then_changes_nothing(root, cfg, short_warm_up):
    first, second = date(2021, 12, 31), date(2022, 1, 14)
    paper.step(open_dataset(cfg, first, root), "paper_s2", root, [])
    e = paper.step(open_dataset(cfg, date(2022, 1, 7), root), "paper_s2", root, [])
    cid = sorted(e.ledger.positions)[0]
    plain = json.loads((root / "state/paper_s2.json").read_text())
    expected = paper.step(open_dataset(cfg, second, root), "paper_s2", root, []).equity
    (root / "state/paper_s2.json").write_text(json.dumps(plain))
    store = Store(root / "data/bars")
    b = store.bars(cid)
    b[["open", "high", "low", "close"]] /= 2                # the source rewrites the past after a 1:1 bonus
    store.replace(cid, b)
    data = open_dataset(cfg, second, root)
    with pytest.raises(paper.NeedsYou, match="quant data confirm"):
        paper.step(data, "paper_s2", root, [Action(cid, date(2022, 1, 12), 2.0, False)])
    got = paper.step(data, "paper_s2", root, [Action(cid, date(2022, 1, 12), 2.0, True)])
    assert got.equity == pytest.approx(expected, abs=0.01)


# --- virtual accounts you open yourself
MIDDLE = date(2022, 1, 12)                                  # not a month-end


@pytest.mark.parametrize("strategy", ["S0", "S1", "S2"])
def test_an_account_opened_today_chooses_today_and_then_follows_the_backtest(root, cfg, strategy, short_warm_up):
    c = cfg.with_values({"portfolio.regime_days": 30})
    first = open_dataset(c, MIDDLE, root)
    e = paper.open_account(first, "mine", strategy, 100_000.0, root, "2022-01-12T20:00")
    assert e.orders and not e.ledger.positions and e.equity == 100_000          # chosen, but nothing bought before the next open
    for day in (date(2022, 1, 13), date(2022, 2, 8), LAST):
        paper.step(open_dataset(c, day, root), "mine", root, [])
    full = open_dataset(c, LAST, root)
    m, a, b = full.market, full.market.row[MIDDLE], len(full.market.days) - 1
    rows = sorted({a, *paper.decision_rows(full, strategy, a, b)})
    want = engine.run(m, c, paper.decider(full, strategy, rows, root), rows, a, b, 100_000.0, safety=strategy == "S2")
    saved = json.loads((root / "state/accounts/mine.json").read_text())
    assert saved["engine"]["equity"] == pytest.approx(want.equity.iloc[-1], abs=0.01) and want.fills[0].day == date(2022, 1, 13)
    assert [d for d, _ in saved["history"]] == [str(d) for d in m.days[a:]] and saved["opened_at"] == "2022-01-12T20:00"
    assert paper.report(full, "mine", root)["within_gate_c"]


def test_a_running_account_keeps_the_settings_it_started_with(root, cfg, short_warm_up):
    paper.open_account(open_dataset(cfg, MIDDLE, root), "mine", "S2", 100_000.0, root, "t")
    path = root / "state/accounts/mine.json"
    opened = path.read_bytes()
    paper.step(open_dataset(cfg, LAST, root), "mine", root, [])
    want = path.read_bytes()
    path.write_bytes(opened)
    changed = cfg.with_values({"portfolio.n_hold": 2, "portfolio.decide": "day", "fills.slippage": 0.02, "model.1m.learn": "steps",
                               "model.features": "candle13"})
    paper.step(open_dataset(changed, LAST, root), "mine", root, [])
    assert path.read_bytes() == want


def test_an_account_is_never_opened_twice_or_with_a_bad_name(root, cfg, short_warm_up):
    data = open_dataset(cfg, MIDDLE, root)
    paper.open_account(data, "mine", "S0", 100_000.0, root, "t")
    before = files(root / "state")
    for name, strategy, cash in (("mine", "S2", 5e4), ("paper_s2", "S2", 5e4), ("../x", "S2", 5e4), ("ok", "S9", 5e4), ("ok", "S2", 0)):
        with pytest.raises(ValueError):
            paper.open_account(data, name, strategy, cash, root, "t")
    assert files(root / "state") == before and paper.opened(root) == ["mine"]


def test_looking_at_an_account_does_not_move_it(root, cfg, short_warm_up):
    paper.open_account(open_dataset(cfg, MIDDLE, root), "mine", "S2", 100_000.0, root, "t")
    before, full = files(root / "state"), open_dataset(cfg, LAST, root)
    e, doc = paper.advance(full, "mine", root, [])
    text = paper.describe(e, doc)
    assert files(root / "state") == before
    assert e.equity == paper.step(full, "mine", root, []).equity                 # the look and the real step agree
    for cid, p in e.ledger.positions.items():
        assert cid in text and f"{p.qty}" in text
    assert "₹1,00,000" in text and paper.rupees(e.equity) in text


def test_while_the_market_is_open_orders_fill_but_nothing_is_chosen(root, cfg, short_warm_up, monkeypatch):
    """31 January is a day on which S2 chooses. Until it is over, its prices may only fill orders and value shares."""
    paper.open_account(open_dataset(cfg, date(2022, 1, 28), root), "mine", "S2", 100_000.0, root, "t")
    before, day = files(root / "state"), open_dataset(cfg, date(2022, 1, 31), root)
    scored, real = [], paper.model_scores
    monkeypatch.setattr(paper, "model_scores", lambda data, rows, *a: scored.extend(rows) or real(data, rows, *a))
    live, doc = paper.advance(day, "mine", root, [], live=True)
    assert scored == [] and files(root / "state") == before                       # the model never saw the unfinished day
    over, _ = paper.advance(day, "mine", root, [])
    assert scored == [len(day.market.days) - 1]
    assert live.equity == over.equity and live.ledger.holdings() == over.ledger.holdings() != {}
    assert {o.cid for o in live.orders} <= {c for _, c in live.skipped}           # only this morning's missed buys still wait
    text = paper.describe(live, doc, "at 13:20 on 2022-01-31, with the market open")
    assert "at 13:20" in text and "after the close on 2022-01-31" not in text


def test_a_buy_that_opened_too_high_is_named(root, cfg, short_warm_up):
    paper.open_account(open_dataset(cfg, MIDDLE, root), "mine", "S0", 100_000.0, root, "t")
    store = Store(root / "data/bars")
    b = store.bars("NIFTYBEES")
    b.loc[b["date"] == date(2022, 1, 13), ["open", "high"]] *= 1.03
    store.replace("NIFTYBEES", b)
    e, doc = paper.advance(open_dataset(cfg, date(2022, 1, 13), root), "mine", root, [], live=True)
    assert not e.ledger.positions and "Not bought" in paper.describe(e, doc) and "NIFTYBEES" in paper.describe(e, doc)


def test_rupees_are_written_the_indian_way():
    assert [paper.rupees(x) for x in (0, 999, 1000, 100000, 12345678, -1234.6)] == ["₹0", "₹999", "₹1,000", "₹1,00,000", "₹1,23,45,678", "−₹1,235"]


# --- the real account
@pytest.fixture
def real(root, cfg):
    return RealAccount(root / "state/real_ledger.csv", cfg)


def test_a_deposit_and_a_fill(real, data):
    real.deposit(10_000, date(2022, 3, 1))
    real.fill("NIFTYBEES", "BUY", 30, 280.0, date(2022, 3, 2), reference=279.0)
    s = real.load(data.market, LAST)
    assert s.cash == pytest.approx(1_600 - 30 * 280 * (0.0000317 * 1.18 + 0.00015), abs=0.01)
    assert s.ledger.holdings() == {"NIFTYBEES": 30} and s.slippage == pytest.approx(280 / 279 - 1)


def test_impossible_entries_are_refused_and_not_saved(real):
    real.deposit(1_000, date(2022, 3, 1))
    with pytest.raises(Refused, match="needs"):
        real.fill("NIFTYBEES", "BUY", 30, 280.0, date(2022, 3, 2))
    with pytest.raises(Refused, match="shows 0"):
        real.fill("NIFTYBEES", "SELL", 1, 280.0, date(2022, 3, 2))
    with pytest.raises(Refused):
        real.withdraw(2_000, date(2022, 3, 2))
    assert len(real.rows()) == 1


def test_adding_money_is_not_profit(real, data):
    d = data.market.days
    real.deposit(10_000, d[-20])
    real.fill("NIFTYBEES", "BUY", 50, float(data.market.O[-19, data.market.col["NIFTYBEES"]]), d[-19])
    a = real.load(data.market, d[-1])
    real.deposit(50_000, d[-10])
    b = real.load(data.market, d[-1])
    assert b.equity == pytest.approx(a.equity + 50_000)
    assert abs(b.growth - 1) < abs(a.growth - 1)           # the same rupee result on more money
    real.withdraw(50_000, d[-9])
    assert real.load(data.market, d[-9]).drawdown < 0.10     # taking money out is not a loss


def test_a_split_is_applied_once(real, data):
    real.deposit(10_000, date(2022, 3, 1))
    real.fill("CO00", "BUY", 10, 100.0, date(2022, 3, 2))
    split = [Action("CO00", date(2022, 3, 8), 2.0, True), Action("CO00", date(2022, 3, 9), 3.0, False)]
    for _ in range(2):
        assert real.load(data.market, LAST, split).ledger.holdings() == {"CO00": 20}


# --- which strategy, and the order file
def gates(*names):
    doc = load_gates("no such file")
    for n in names:
        doc["gates"][n]["status"] = "passed"
    return doc


def test_which_strategy_the_real_account_follows(cfg):
    pick = lambda eq, now=None, end=True, g=("A", "B1", "B2", "C"): choose_strategy(now, eq, end, gates(*g), cfg)
    assert pick(50_000, g=("A", "B1", "C")) == "S1"
    assert pick(50_000, g=("A", "C")) == "S0"
    assert pick(50_000, g=("A", "B1")) is None and pick(500_000, g=("B1", "B2")) is None
    assert pick(500_000, g=("A", "B1", "C")) == "S1"        # S2 failed or has not been tested


def test_the_strategy_does_not_flip_back_and_forth(cfg):
    now, seen = None, []
    for equity in (100_000, 125_000, 95_000, 79_000):
        now = choose_strategy(now, equity, True, gates("A", "B1", "B2", "C"), cfg)
        seen.append(now)
        assert choose_strategy(now, 1_000_000, False, gates("A", "B1", "B2", "C"), cfg) == now
    assert seen == ["S1", "S2", "S2", "S1"]


def test_order_size_limits(cfg):
    good, notes = check_orders([Order("NIFTYBEES", "BUY", 95, 1000.0)], 100_000, cfg)
    assert len(good) == 1 and notes == []
    good, notes = check_orders([Order("X", "BUY", 16, 1000.0), Order("Y", "SELL", 18, 1000.0)], 100_000, cfg)
    assert [o.cid for o in good] == ["Y"] and "dropped" in notes[0]
    assert check_orders([Order(f"C{k}", "SELL", 1, 1.0) for k in range(26)], 1e6, cfg)[0] == []


def test_no_gates_no_real_orders(root, real, data):
    real.deposit(50_000, date(2022, 3, 1))
    doc = json.loads(write_real_orders(root, real.load(data.market, LAST), data, gates(), {}).read_text())
    assert doc["orders"] == [] and doc["strategy"] is None and "Gates A and C" in doc["warnings"][0]


def test_a_real_order_file(root, real, data):
    real.deposit(50_000, date(2022, 3, 1))
    state = real.load(data.market, LAST)
    path = write_real_orders(root, state, data, gates("A", "C"), {})
    doc = json.loads(path.read_text())
    (o,) = doc["orders"]
    close = data.market.C[-1, data.market.col["NIFTYBEES"]]
    assert (doc["strategy"], o["side"], o["qty"]) == ("S0", "BUY", int(0.95 * 50_000 / close))
    assert o["limit"] == pytest.approx(close * 1.005, abs=0.06) and doc["valid_until"] == "2022-03-17"
    first = path.read_bytes()
    assert write_real_orders(root, real.load(data.market, LAST), data, gates("A", "C"), {}).read_bytes() == first


def test_moving_to_s2_sells_the_etf_and_buys_shares(root, cfg, real, short_warm_up):
    c = cfg.with_values({"account.max_order_share_s2": 0.30})        # four slots in this test, not ten
    before, end, next_day = (open_dataset(c, d, root) for d in (date(2022, 1, 28), date(2022, 1, 31), date(2022, 2, 1)))
    real.deposit(200_000, date(2022, 1, 3))
    etf = before.market.col["NIFTYBEES"]
    write_real_orders(root, real.load(before.market, before.market.days[-1]), before, gates("A", "C"), {})
    real.fill("NIFTYBEES", "BUY", 100, float(before.market.C[-1, etf]), date(2022, 1, 28))
    doc = json.loads(write_real_orders(root, real.load(end.market, end.market.days[-1]), end, gates("A", "B2", "C"), {}).read_text())
    assert doc["strategy"] == "S2" and doc["orders"][0]["side"] == "SELL" and doc["orders"][0]["qty"] == 100
    buys = [o["symbol"] for o in doc["orders"] if o["side"] == "BUY"]
    assert len(buys) == 4 and "NIFTYBEES" not in buys
    doc = json.loads(write_real_orders(root, real.load(next_day.market, date(2022, 2, 1)), next_day, gates("A", "B2", "C"), {}).read_text())
    assert [o["symbol"] for o in doc["orders"] if o["side"] == "BUY"] == buys and doc["orders"][0]["attempt"] == 2


def test_real_s2_orders_use_the_same_decision_days_as_paper(root, cfg, real, short_warm_up):
    """Deciding every day, the day after a decision is a fresh plan, not a second attempt at the old one."""
    c = cfg.with_values({"account.max_order_share_s2": 0.30, "portfolio.decide": "day"})
    real.deposit(200_000, date(2022, 1, 3))
    for day in (date(2022, 1, 31), date(2022, 2, 1)):
        d = open_dataset(c, day, root)
        doc = json.loads(write_real_orders(root, real.load(d.market, day), d, gates("A", "B2", "C"), {}).read_text())
    assert doc["strategy"] == "S2" and doc["data_date"] == "2022-02-01"
    assert doc["orders"] and {o["attempt"] for o in doc["orders"]} == {1}


def test_gates_need_evidence(tmp_path):
    p = tmp_path / "g.json"
    with pytest.raises(ValueError, match="evidence"):
        set_gate("A", "passed", "", date(2026, 12, 22), p)
    set_gate("A", "passed", "12 trades matched", date(2026, 12, 22), p)
    assert passed(load_gates(p), "A") and not passed(load_gates(p), "A", "C")
