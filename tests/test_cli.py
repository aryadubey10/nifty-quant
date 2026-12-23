"""The commands a person or the daily job types."""
import json
import os
import shutil
from datetime import date, datetime

import pandas as pd
import pytest

from conftest import COMPANIES, LAST, PROJECT
from quant import cli, community, upstox
from quant.store import Store


@pytest.fixture
def run(root, monkeypatch, short_warm_up):
    text = (PROJECT / "config/default.toml").read_text()
    for old, new in (('start = "2014-01-01"', 'start = "2018-01-01"'), ('holdout_start = "2022-01-01"', 'holdout_start = "2030-01-01"'),
                     ('holdout_end = "2026-10-31"', 'holdout_end = "2030-12-31"')):
        assert text.count(old) == 1
        text = text.replace(old, new)
    (root / "config/default.toml").write_text(text)
    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 17, 7, 30))
    return lambda *args: cli.main(["--root", str(root), *args])


def test_the_morning_job_writes_everything_and_can_run_twice(run, root, monkeypatch):
    monkeypatch.setattr(cli, "data_update", lambda p, a: 0)
    assert run("daily", "morning") == 0
    for name in (f"rankings/{LAST}.csv", f"rankings/{LAST}.json", f"signals/paper_s1/{LAST}.json", f"signals/paper_s2/{LAST}.json",
                 f"desk/{LAST}/brief.md", f"desk/{LAST}/chat.jsonl"):
        assert (root / name).exists(), name
    first = {p: p.read_bytes() for p in root.rglob("*.json")}
    assert run("daily", "morning") == 0
    assert {p: p.read_bytes() for p in root.rglob("*.json")} == first


def test_a_failed_download_stops_the_job_with_code_2(run, root, monkeypatch):
    monkeypatch.setattr(cli, "data_update", lambda p, a: 0)
    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 21, 7, 30))
    assert run("daily", "morning") == 2
    assert not (root / "signals").exists() and not list((root / "rankings").glob("2022*"))


def test_the_stop_file_stops_everything(run, root):
    (root / "STOP").touch()
    assert run("daily", "morning") == 3 and run("daily", "evening") == 3
    assert not (root / "rankings").exists()


def test_the_holdout_needs_gate_a_and_its_flag(run, root, capsys):
    assert run("holdout", "s1") == 1 and "Gate A" in capsys.readouterr().out
    assert run("gate", "A", "passed", "--note", "12 of 12 trades matched") == 0
    assert run("holdout", "s1") == 1 and "locked" in capsys.readouterr().err
    assert run("holdout", "s2", "--open-holdout") == 1 and not (root / "research/holdout_log.csv").exists()


def test_a_trial_is_logged_with_its_change(run, root):
    assert run("research", "trial", "--proposal", "P006", "--what", "stops", "--set", "exits.enabled=true") == 0
    rows = (root / "research/trials.csv").read_text().splitlines()
    assert "P006" in rows[1] and any(",s2_cagr," in r for r in rows)
    assert run("research", "trial", "--proposal", "P007", "--what", "nothing") == 1


def test_the_simulator_builds_from_the_command_line(run, root):
    for folder in ("sim", "vendor/lightweight-charts"):
        (root / folder).mkdir(parents=True)
        for f in (PROJECT / folder).iterdir():
            (root / folder / f.name).write_bytes(f.read_bytes())
    assert run("sim", "build", "--start", "2022-01-10", "--end", str(LAST)) == 0
    page = (root / "simulator.html").read_text()
    doc = json.JSONDecoder().raw_decode(page, page.index("const DATA = ") + 13)[0]
    assert doc["days"][doc["first"]] == "2022-01-10" and doc["days"][doc["last"]] == str(LAST)
    assert len(doc["check"]) == 2 and set(doc["development"]["runs"]) == {"S0", "S1", "S2"}


def test_the_real_account_from_the_command_line(run, capsys):
    assert run("real", "deposit", "--amount", "10000", "--date", "2022-03-01") == 0
    assert run("real", "fill", "--symbol", "NIFTYBEES", "--side", "BUY", "--qty", "9999", "--price", "50", "--date", "2022-03-02") == 1
    assert "needs" in capsys.readouterr().err
    assert run("signal") == 0 and "Gates A and C" in capsys.readouterr().out


def test_no_code_in_the_package_can_place_an_order():
    for p in (PROJECT / "src").rglob("*.py"):
        text = p.read_text().lower()
        assert not any(x in text for x in ("place_order", "order/place", "kiteconnect", "/orders", "requests.post")), p.name
    assert date(2022, 3, 16) == LAST


def test_membership_update_names_only_real_newcomers(tmp_path, monkeypatch, capsys):
    """Extra rows (temporary demerger lines) are not members, so they are not reported as new."""
    import requests
    head = "date,symbol,current_symbol,isin,company,is_extra\n"
    old = head + "2026-11-30,AAA,AAA,INE000A01011,Aaa Ltd.,False\n"
    new = old + ("2026-12-31,AAAX,AAAX,INE000A01011,Aaa Ltd.,False\n"           # renamed
                 "2026-12-31,BBB,BBB,INE000B01019,Bbb Ltd.,False\n"             # a newcomer
                 "2026-12-31,CCC,CCC,INE000C01017,Ccc Ltd.,True\n")             # an extra line
    folder = tmp_path / "vendor/pit-universe"
    folder.mkdir(parents=True)
    shutil.copytree(PROJECT / "config", tmp_path / "config")
    for name in ("NIFTY50", "NIFTY100", "NIFTY500"):
        (folder / f"{name}.csv").write_text(old)

    class Reply:
        text = new
        def raise_for_status(self): pass
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply())

    assert cli.main(["--root", str(tmp_path), "universe", "update"]) == 0
    said = capsys.readouterr().out
    assert "BBB (INE000B01019)" in said and "INE000C01017" not in said and "2026-12-31" in said
    assert (folder / "NIFTY50.csv").read_text() == old                          # nothing replaced yet
    assert cli.main(["--root", str(tmp_path), "universe", "update", "--accept"]) == 0
    assert "2026-12-31,AAAX,AAA,INE000A01011" in (folder / "NIFTY50.csv").read_text()   # keeps its company ID


def test_a_paper_report_before_the_first_step_says_what_to_do(run, capsys):
    assert run("paper", "report") == 1
    assert "quant paper step" in capsys.readouterr().out


def test_the_paper_report_can_be_printed(run, capsys):
    assert run("paper", "step", "--asof", "2022-01-31") == 0        # a month-end, so S2 buys the next day
    assert run("paper", "step") == 0
    capsys.readouterr()
    assert run("paper", "report") == 0
    assert capsys.readouterr().out.count('"within_gate_c": true') == 2


def test_kronos_score_without_finished_forecasts(run, capsys):
    assert run("kronos", "score") == 1
    assert "No Kronos forecast" in capsys.readouterr().out


# --- prices, morning and evening
def test_each_price_source_is_used_as_the_settings_say(run, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(community, "import_community", lambda *a, **k: asked.append("free files") or [])
    monkeypatch.setattr(upstox, "sync", lambda *a, **k: asked.append("all from Upstox") or [])
    monkeypatch.setattr(upstox, "top_up", lambda api, store, ids, cids, end, known: asked.append(("newest days", end, len(cids))) or ["CO01: waits"])
    assert run("--change", "data.source=community+upstox", "data", "update") == 0
    assert asked == ["free files", ("newest days", LAST, 15)] and "CO01: waits" in capsys.readouterr().out
    for source, want in (("community", "free files"), ("upstox", "all from Upstox")):
        asked.clear()
        assert run("--change", f"data.source={source}", "data", "update") == 0 and asked == [want]
    assert run("--change", "data.source=yahoo", "data", "update") == 1 and "yahoo" in capsys.readouterr().err


def test_the_token_is_found_in_the_env_file_and_never_shown(run, root, monkeypatch, capsys):
    monkeypatch.setenv("UPSTOX_TOKEN", "x")
    monkeypatch.delenv("UPSTOX_TOKEN")                       # both lines, so that it is gone again afterwards
    found = []
    monkeypatch.setattr(cli, "data_update", lambda p, a: found.append(os.environ.get("UPSTOX_TOKEN")) or 0)
    (root / ".env").write_text('# keys\nOTHER=1\nUPSTOX_TOKEN="secret-token"\n')
    assert run("data", "update") == 0 and found == ["secret-token"] and "OTHER" not in os.environ
    monkeypatch.setenv("UPSTOX_TOKEN", "from-the-shell")
    assert run("data", "update") == 0 and found[-1] == "from-the-shell"
    assert "secret" not in "".join(capsys.readouterr())


@pytest.fixture
def evening(run, root, monkeypatch):
    """6:30 PM on the last made-up day. Its bars are at Upstox, and not stored yet."""
    store, today = Store(root / "data/bars"), {}
    for path in (root / "data/bars").glob("*.parquet"):
        bars = store.bars(path.stem)
        if bars["date"].iloc[-1] == LAST:
            today[path.stem] = bars.tail(1)
            store.replace(path.stem, bars.iloc[:-1])

    class Service:
        asked = []
        def __init__(self, *a, **k): pass
        def today(self, key):
            name = key.split("|")[1]
            name = "NIFTYBEES" if name == "ETF" else COMPANIES[int(name[3:6])]
            self.asked.append(name)
            return today[name]
    monkeypatch.setattr(upstox, "Upstox", Service)
    monkeypatch.setattr(upstox, "etf_key", lambda: "NSE_EQ|ETF")
    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 16, 18, 30))
    return run


def bars_on_disk(root):
    return {p.name: p.read_bytes() for p in (root / "data/bars").iterdir()}


def test_the_evening_ranking_is_the_one_the_stored_day_would_give(evening, root, world):
    from quant.config import Config
    from quant.dataset import open_dataset
    from quant.ids import CompanyIds
    from quant.rankings import rank_preview
    before = bars_on_disk(root)
    assert evening("rank", "--mode", "preview") == 0
    got = pd.read_csv(root / f"rankings/preview/{LAST}.csv")
    assert bars_on_disk(root) == before and not (root / "state").exists()        # nothing is stored or learned
    want = rank_preview(open_dataset(Config.load(root / "config/default.toml"), LAST, world), root / "elsewhere", CompanyIds.load(world / "vendor/pit-universe")).table
    assert got["symbol"].tolist() == want["symbol"].tolist() and got["score_1m"].tolist() == pytest.approx(want["score_1m"].tolist(), rel=1e-4)


def test_the_simulator_can_include_today(evening, root):
    for folder in ("sim", "vendor/lightweight-charts"):
        shutil.copytree(PROJECT / folder, root / folder)
    before = bars_on_disk(root)
    assert evening("sim", "build", "--start", "2022-02-14", "--today") == 0
    page = (root / "simulator.html").read_text()
    doc = json.JSONDecoder().raw_decode(page, page.index("const DATA = ") + 13)[0]
    assert doc["days"][doc["last"]] == str(LAST) and bars_on_disk(root) == before


def test_today_is_not_added_on_top_of_a_hole(evening, root, capsys):
    """Monday's prices after Friday's, with Thursday's missing, would look like a one-day move that never happened."""
    store = Store(root / "data/bars")
    for path in (root / "data/bars").glob("*.parquet"):
        store.replace(path.stem, store.bars(path.stem).iloc[:-1])
    for command in (("rank", "--mode", "preview"), ("sim", "build", "--today")):
        assert evening(*command) == 1 and "quant data update" in capsys.readouterr().err


def test_a_day_that_is_still_going_on_is_never_used(evening, monkeypatch, capsys):
    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 16, 14, 0))
    assert evening("rank", "--mode", "preview") == 1 and "after 6 PM" in capsys.readouterr().err


def test_what_each_model_has_learned_from_can_be_shown(run, data, capsys):
    assert run("learned") == 0
    line = {x.split()[0]: x for x in capsys.readouterr().out.splitlines() if x.split()}
    days = data.market.days
    assert str(days[-3]) in line["day"] and str(days[-6]) in line["week"] and str(days[-22]) in line["month"]
    assert all(str(LAST) in line[k] for k in ("day", "week", "month"))
    assert "every day" in line["month"] and "month-ends" in line["year"]


# --- virtual accounts you open yourself
def test_opening_and_watching_a_virtual_account(evening, root, monkeypatch, capsys):
    """Opened in the morning on yesterday's prices, looked at that evening, moved forward the next morning."""
    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 16, 8, 0))
    assert evening("paper", "start", "lakh", "--strategy", "S2", "--cash", "100000") == 0
    said, day_before = capsys.readouterr().out, "2022-03-15"
    orders = json.loads((root / f"signals/lakh/{day_before}.json").read_text())
    assert orders["orders"] and orders["valid_until"] == str(LAST) and all(o["symbol"] in said for o in orders["orders"])
    assert "pretend" in said and json.loads((root / "state/accounts/lakh.json").read_text())["opened_at"] == "2022-03-16T08:00"
    opened = (root / "state/accounts/lakh.json").read_bytes()

    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 16, 18, 30))
    assert evening("paper", "show", "--today") == 0
    look = capsys.readouterr().out
    assert str(LAST) in look and "not recorded" in look and (root / "state/accounts/lakh.json").read_bytes() == opened

    store, world = Store(root / "data/bars"), upstox.Upstox()                 # overnight, the day's prices are stored
    for path in (root / "data/bars").glob("*.parquet"):
        name = path.stem
        if name in ("NIFTY 50", "CO07"):
            continue
        key = "NSE_EQ|ETF" if name == "NIFTYBEES" else f"NSE_EQ|INE{COMPANIES.index(name):03d}A01012"
        store.upsert(name, world.today(key))
    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 17, 7, 30))
    assert evening("paper", "step") == 0 and "lakh" in capsys.readouterr().out
    assert evening("paper", "show") == 0
    value = [x for x in look.splitlines() if "Worth" in x]
    assert value and value[0] in capsys.readouterr().out                       # last night's look was right


def test_a_virtual_account_is_not_opened_on_old_prices(run, root, monkeypatch, capsys):
    monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 21, 8, 0))
    assert run("paper", "start", "lakh") == 2 and "quant data update" in capsys.readouterr().out
    assert not (root / "state").exists() and run("paper", "show") == 1


def test_watching_an_account_while_the_market_is_open(evening, root, monkeypatch, capsys):
    clock = lambda h, m: monkeypatch.setattr(cli, "now", lambda: datetime(2022, 3, 16, h, m))
    clock(8, 0)
    assert evening("paper", "start", "lakh") == 0
    wanted = {o["symbol"] for o in json.loads((root / "signals/lakh/2022-03-15.json").read_text())["orders"]}
    before, disk = (root / "state/accounts/lakh.json").read_bytes(), bars_on_disk(root)
    capsys.readouterr()
    assert evening("paper", "show", "--live") == 1 and "9:15" in capsys.readouterr().err         # not open yet

    clock(13, 20)
    upstox.Upstox.asked.clear()
    assert evening("paper", "show", "--live") == 0
    said = capsys.readouterr().out
    assert "at 13:20" in said and "market open" in said and "not recorded" in said
    assert set(upstox.Upstox.asked) == wanted | {"NIFTYBEES"}                                    # only the shares it needs
    assert (root / "state/accounts/lakh.json").read_bytes() == before and bars_on_disk(root) == disk
    assert evening("rank", "--mode", "preview") == 1                                             # ranking still waits for the close

    naps = []
    def nap(seconds):
        naps.append(seconds)
        clock(15, 31 if len(naps) > 1 else 29)
    monkeypatch.setattr(cli.time, "sleep", nap)
    capsys.readouterr()
    assert evening("paper", "show", "--live", "--every", "60") == 0
    said = capsys.readouterr().out
    assert naps == [60, 60] and said.count("Worth") == 3 and "at 15:31" in said and "closed" in said      # it stops by itself


def test_only_your_own_accounts_can_be_recorded(run, root, capsys):
    """The plan's two accounts start when you decide to start them, not because you watched your own."""
    assert run("paper", "step", "--mine") == 1 and "quant paper start" in capsys.readouterr().out
    assert run("paper", "start", "lakh", "--strategy", "S0") == 0
    assert run("paper", "step", "--mine") == 0 and "lakh" in capsys.readouterr().out
    assert not (root / "state/paper_s1.json").exists() and not (root / "state/paper_s2.json").exists()
