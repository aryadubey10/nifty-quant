import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from quant import metrics as M
from quant.ledger import Fill


def series(values, start="2024-01-01", freq="B"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq=freq).date, dtype=float)


def test_growth_and_worst_fall():
    e = pd.Series([100, 121.0], index=[date(2022, 1, 1), date(2024, 1, 1)])
    assert M.cagr(e) == pytest.approx(0.10, abs=1e-3)
    assert M.max_drawdown([100, 120, 90, 130, 117]) == pytest.approx(0.25)


def test_the_starting_day_alone_is_not_counted_as_a_month():
    e = pd.Series([100, 110, 121.0], index=[date(2023, 12, 29), date(2024, 1, 31), date(2024, 2, 29)])
    assert M.monthly(e).round(4).tolist() == [0.1, 0.1]


def test_rank_ic_bounds():
    a = pd.Series([1, 2, 3, 4.0], index=list("abcd"))
    assert M.rank_ic(a, a * 10) == pytest.approx(1) and M.rank_ic(a, -a) == pytest.approx(-1)


def test_deflated_sharpe_falls_as_more_ideas_are_tried():
    few, many = (M.deflated_sharpe(0.2, 0.01, n, 58, 0.0, 3.0) for n in (1, 40))
    assert few == pytest.approx(M.N.cdf(0.2 * math.sqrt(57) / math.sqrt(1 + 0.5 * 0.04)))
    assert many < few


def test_the_sharpe_that_gate_b2_needs():
    # 58 months, one trial, normal returns: a yearly Sharpe near 0.6 over the index gives 0.90.
    assert M.deflated_sharpe(0.60 / math.sqrt(12), 0.0, 1, 58, 0.0, 3.0) == pytest.approx(0.90, abs=0.01)


def test_tax_uses_the_oldest_shares_and_the_right_rate(cfg):
    fills = [Fill("X", date(2023, 1, 2), 10, 100, 0), Fill("X", date(2024, 1, 2), 10, 200, 0),
             Fill("X", date(2024, 6, 3), -15, 300, 0)]
    short = 5 * (300 - 200)                                # the first ten were held over a year: tax free below 1.25 lakh
    assert M.after_tax(fills, cfg) == {2024: pytest.approx(short * 0.20 * 1.04)}


def test_tstat():
    v = np.array([1, 2, 3.0])
    assert M.tstat(v) == pytest.approx(2 / 1 * math.sqrt(3))
