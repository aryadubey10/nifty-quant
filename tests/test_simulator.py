"""The browser engine must give the same answers as the Python engine."""
import copy
import json
import shutil
import subprocess
import sys
from datetime import date

import numpy as np
import pandas as pd
import pytest

from conftest import COMPANIES, PROJECT
from quant import ETF, engine
from quant.bear import Bear, Veto, rsi
from quant.portfolio import s0, s1, s2
from quant.research import HoldoutError
from quant.simexport import add_check, build_data, build_page

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
START, END = date(2021, 6, 15), date(2022, 3, 16)

# (settings in the browser, the same settings in Python)
CASES = [
    ({}, {}),
    ({"rebalance": "week"}, {}),
    ({"rebalance": "day", "horizon": "1d"}, {}),
    ({"exits": True}, {"exits.enabled": True}),
    ({"exits": True, "rebalance": "week", "stop_loss": 0.03, "trail_start": 0.05, "trail": 0.03},
     {"exits.enabled": True, "exits.stop_loss": 0.03, "exits.trail_start": 0.05, "exits.trail": 0.03}),
    ({"n_hold": 3, "keep_rank": 3, "max_swaps": 1, "rebalance": "week"},
     {"portfolio.n_hold": 3, "portfolio.keep_rank": 3, "portfolio.max_swaps": 1}),
    ({"bear_veto": 2}, {"desk.bear_veto": 2}),
    ({"use_limits": False, "slippage": 0.003, "regime_exposure": 1.0, "safety": False},
     {"fills.use_limits": False, "fills.slippage": 0.003, "portfolio.regime_exposure": 1.0, "safety.enabled": False}),
    ({"dd_half": 0.04, "dd_stop": 0.08, "pause_days": 10, "rebalance": "week"},
     {"safety.dd_half": 0.04, "safety.dd_stop": 0.08, "safety.pause_days": 10}),
    ({"cash": 9000}, {}),
    ({"strategy": "S1", "cash": 10000, "regime_days": 50}, {"portfolio.regime_days": 50}),
    ({"strategy": "S0", "cash": 10000}, {}),
]


@pytest.fixture(scope="module")
def doc(data):
    return build_data(data, START, END, "made up")


@pytest.fixture(scope="module")
def browser(doc, tmp_path_factory):
    path = tmp_path_factory.mktemp("js") / "in.json"
    path.write_text(json.dumps({"doc": doc, "cases": [a for a, _ in CASES]}))
    r = subprocess.run([NODE, str(PROJECT / "tests/parity.js"), str(path)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def python_run(data, doc, changes, settings):
    cfg, m, base = data.cfg.with_values(changes), data.market, data.market.row[date.fromisoformat(doc["days"][0])]
    a, b, days = doc["first"] + base, doc["last"] + base, doc["decisions"]
    strategy, cash = settings.get("strategy", "S2"), settings.get("cash", cfg.account.paper_s2_cash)
    if strategy != "S2":
        return engine.run(m, cfg, {"S0": s0, "S1": s1}[strategy](m, cfg), range(a, b + 1), a, b, cash)
    h = settings.get("horizon", "1m")
    scores = {d["row"] + base: pd.Series(d["scores"][h]) for d in days}
    # The page counts objections once, with the month model's score, whatever horizon is chosen.
    month = [{d["row"] + base: pd.Series(d[k]["1m"]) for d in days} for k in ("scores", "errors")]
    veto = Veto(Bear(m), cfg, data.members.on, *month)
    every = settings.get("rebalance", "month")
    rows = [d["row"] + base for d in days if every == "day" or d["week_end" if every == "week" else "month_end"]]
    return engine.run(m, cfg, s2(m, cfg, scores, veto), rows, a, b, cash, safety=True)


@needs_node
@pytest.mark.parametrize("k", range(len(CASES)))
def test_same_result_as_python(data, doc, browser, k):
    settings, changes = CASES[k]
    py, js, base = python_run(data, doc, changes, settings), browser["runs"][k], data.market.row[date.fromisoformat(doc["days"][0])]
    row = lambda d: data.market.row[d] - base
    assert [(f["cid"], f["row"], f["qty"], f["flag"]) for f in js["fills"]] == [(f.cid, row(f.day), f.qty, f.flag) for f in py.fills]
    np.testing.assert_allclose([f["price"] for f in js["fills"]], [f.price for f in py.fills], rtol=1e-12)
    np.testing.assert_allclose(js["equity"], py.equity.to_numpy(), rtol=1e-10)
    assert [(t["cid"], row(p.sell_day), t["reason"]) for t, p in zip(js["trades"], py.trades)] == \
           [(p.cid, t["sellRow"], p.reason) for t, p in zip(js["trades"], py.trades)]
    np.testing.assert_allclose([t["pnl"] for t in js["trades"]], [t.pnl for t in py.trades], rtol=1e-8, atol=1e-6)
    assert [tuple(s) for s in js["skipped"]] == [(row(d), c) for d, c in py.skipped]
    if settings.get("cash", 1) and k != len(CASES) - 1:
        assert js["fills"]


@needs_node
def test_the_page_opens_with_the_plans_own_decision_days(data, browser, tmp_path):
    """[portfolio] decide sets the page's starting choice and the run Python checks it against."""
    weekly = copy.copy(data)
    weekly.cfg = data.cfg.with_values({"portfolio.decide": "week"})
    doc = build_data(weekly, START, END, "made up")
    add_check(doc, weekly)
    path = tmp_path / "in.json"
    path.write_text(json.dumps({"doc": doc, "cases": [{}]}))
    r = subprocess.run([NODE, str(PROJECT / "tests/parity.js"), str(path)], capture_output=True, text=True, timeout=60)
    (page,), want = json.loads(r.stdout)["runs"], doc["check"][0]
    assert (len(page["fills"]), page["equity"][-1]) == (want["fills"], pytest.approx(want["end"], abs=0.01))
    assert page["fills"] == browser["runs"][1]["fills"] != browser["runs"][0]["fills"]        # weekly, not monthly


@needs_node
def test_profit_shown_adds_up_to_the_account(browser):
    for r in browser["runs"]:
        s = r["stats"]
        assert s["gain"] == pytest.approx(sum(t["pnl"] for t in r["trades"] + r["open"]), abs=0.01)
        assert s["booked"] == pytest.approx(s["won"] + s["lost"]) and s["trades"] == s["wins"] + s["losses"]


@needs_node
def test_chart_lines(doc, browser):
    close = pd.Series(doc["bars"][ETF][3])
    compare = lambda js, py, skip=0: np.testing.assert_allclose(np.array(js[skip:], float), py.to_numpy()[skip:], rtol=1e-9)
    compare(browser["sma"], close.rolling(20).mean())
    compare(browser["bands"]["up"], close.rolling(20).mean() + 2 * close.rolling(20).std(ddof=0))
    # RSI and EMA start differently in pandas, and agree once the start has faded.
    np.testing.assert_allclose(np.array(browser["rsi"][280:], float), rsi(close.to_frame())[0][280:], atol=0.01)
    np.testing.assert_allclose(np.array(browser["ema"][280:], float), close.ewm(span=20, adjust=False).mean()[280:], rtol=1e-6)
    t = browser["technicals"]
    assert len(t["votes"]) == 15 and t["label"] in ("Strong buy", "Buy", "Neutral", "Sell", "Strong sell")


def test_the_page_says_what_each_model_has_learned_from(data, doc):
    days, last = data.market.days, data.market.row[END]
    month = doc["learned"]["1m"]
    assert month["newest"] == str(days[last - 21])           # the newest day whose month is over
    assert month["lessons"] == sum(len(data.x(i)) > 1 for i in range(last - 20)) and doc["learned"].keys() == set(doc["horizons"])


def test_the_page_never_scores_a_locked_day(data):
    locked = data.cfg.with_values({"data.holdout_start": "2021-07-01", "data.holdout_end": "2021-07-31"})
    data_cfg, data.cfg = data.cfg, locked
    try:
        with pytest.raises(HoldoutError, match="locked holdout"):
            build_data(data, START, END, "made up")
    finally:
        data.cfg = data_cfg


def test_the_page_is_one_file_with_nothing_to_download(doc, tmp_path):
    out = build_page(doc, PROJECT / "sim", PROJECT / "vendor/lightweight-charts/lightweight-charts.standalone.production.js", tmp_path / "s.html")
    page = out.read_text()
    assert "/*DATA*/" not in page and '"etf":"NIFTYBEES"' in page
    assert "<script src" not in page and "<link rel=\"stylesheet\"" not in page


@needs_node
def test_the_demo_is_plainly_made_up_and_uses_no_real_company(tmp_path):
    """The demo is published, so it may hold nothing but invented companies and prices."""
    r = subprocess.run([sys.executable, str(PROJECT / "tests/demo.py"), str(tmp_path / "demo.html")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    page = (tmp_path / "demo.html").read_text()
    doc = json.JSONDecoder().raw_decode(page, page.index("const DATA = ") + 13)[0]
    assert doc["made_up"] is True and set(doc["bars"]) == {*COMPANIES, ETF} and "development" not in doc
    assert "made up" in doc["source"] and len(doc["check"]) == 2
