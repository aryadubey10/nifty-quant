"""Config, calendar, costs, company IDs, membership."""
from datetime import date

import pytest

from conftest import PROJECT
from quant.calendar import Calendar
from quant.config import Config
from quant.costs import Kind, Side, delivery_charges
from quant.ids import CompanyIds
from quant.universe import Universe, compare

CFG = Config.load(PROJECT / "config/default.toml")


def test_changed_copy_leaves_the_original_alone_and_changes_the_hash():
    other = CFG.with_values({"portfolio.n_hold": 5})
    assert (CFG.portfolio.n_hold, other.portfolio.n_hold) == (10, 5)
    assert CFG.hash() != other.hash()
    assert CFG.hash() == Config.load(PROJECT / "config/default.toml").hash()
    with pytest.raises(KeyError):
        CFG.with_values({"portfolio.no_such_name": 1})


def test_the_locked_years():
    assert CFG.dev_end == date(2021, 12, 31)
    assert CFG.holdout == (date(2022, 1, 1), date(2026, 10, 31))


def test_risky_ideas_are_off_by_default():
    assert not CFG.exits.enabled and CFG.desk.bear_veto == 0 and CFG.model.features == "core9"


# --- calendar
JAN = [date(2026, 1, d) for d in (1, 2, 5, 6, 7, 8, 9, 12, 13, 14)]


def cal(past=JAN):
    return Calendar(past, [date(2026, 1, 15), date(2026, 1, 26)], [date(2026, 2, 1)], date(2026, 12, 31))


def test_the_newest_bar_is_not_taken_for_a_month_end():
    assert not cal().is_month_end(date(2026, 1, 14))
    assert cal().is_month_end(date(2026, 1, 30))


def test_a_holiday_after_the_last_bar_comes_from_the_list():
    assert cal().next_day(date(2026, 1, 14)) == date(2026, 1, 16)
    assert not cal().is_trading_day(date(2026, 1, 26))


def test_a_failed_download_does_not_look_like_a_holiday():
    # Bars stop on the 14th. On the 20th the last completed day is still the 19th, so the data is stale.
    assert cal().last_completed(date(2026, 1, 20), session_over=False) == date(2026, 1, 19)


def test_weekend_session_counts():
    assert cal().next_day(date(2026, 1, 30)) == date(2026, 2, 1)      # Sunday, Budget day


def test_week_end_is_the_last_trading_day_of_the_week():
    assert cal().is_week_end(date(2026, 1, 9)) and not cal().is_week_end(date(2026, 1, 8))


def test_the_end_of_the_holiday_list_stops_the_program():
    with pytest.raises(ValueError, match="holiday list ends"):
        cal().next_day(date(2026, 12, 31))


# --- costs: the table in Part 3 of the plan
@pytest.mark.parametrize("kind,value,round_trip", [
    (Kind.STOCK, 1_000, 17.56), (Kind.STOCK, 5_000, 26.46), (Kind.STOCK, 10_000, 37.59), (Kind.STOCK, 100_000, 237.82),
    (Kind.EQUITY_ETF, 1_000, 15.57), (Kind.EQUITY_ETF, 10_000, 17.69), (Kind.EQUITY_ETF, 100_000, 38.82)])
def test_cost_of_buying_and_later_selling(kind, value, round_trip):
    got = delivery_charges(Side.BUY, kind, value, CFG) + delivery_charges(Side.SELL, kind, value, CFG)
    assert got == pytest.approx(round_trip, abs=0.01)


# --- the pinned membership files
@pytest.fixture(scope="module")
def ids():
    return CompanyIds.load(PROJECT / "vendor/pit-universe")


@pytest.mark.parametrize("name,size", [("NIFTY50", 50), ("NIFTY500", 500)])
def test_every_month_has_the_right_number_of_companies(name, size):
    u = Universe(PROJECT / f"vendor/pit-universe/{name}.csv")
    assert {len(u.members(date(y, m, 1))) for y, m in u.months() if date(y, m, 1) <= date(2026, 11, 1)} == {size}


def test_an_isin_change_keeps_the_same_company(ids):
    changed = [c for c in ids.all() if len(ids.isins(c)) > 1]
    assert len(changed) > 10
    for c in changed[:20]:
        assert {ids.cid(i) for i in ids.isins(c)} == {c}


def test_an_old_membership_list_is_refused():
    u = Universe(PROJECT / "vendor/pit-universe/NIFTY50.csv")
    with pytest.raises(ValueError, match="days old"):
        u.members(date(2027, 3, 31))


def test_an_update_that_rewrites_the_past_is_reported(tmp_path):
    old = PROJECT / "vendor/pit-universe/NIFTY50.csv"
    assert compare(old, old) == []
    lines = old.read_text().splitlines(keepends=True)
    (tmp_path / "NIFTY50.csv").write_text("".join(x for x in lines if not x.startswith("2016-03-31,TCS,")))
    assert compare(old, tmp_path / "NIFTY50.csv") == ["2016-03: gone ['TCS'], new []"]
