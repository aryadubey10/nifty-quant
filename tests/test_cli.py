"""The commands a person or the daily job types."""
import json
import shutil
from datetime import date, datetime

import pytest

from conftest import LAST, PROJECT
from quant import cli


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
    monkeypatch.setattr(cli, "data_import", lambda p, a: 0)
    assert run("daily", "morning") == 0
    for name in (f"rankings/{LAST}.csv", f"rankings/{LAST}.json", f"signals/paper_s1/{LAST}.json", f"signals/paper_s2/{LAST}.json",
                 f"desk/{LAST}/brief.md", f"desk/{LAST}/chat.jsonl"):
        assert (root / name).exists(), name
    first = {p: p.read_bytes() for p in root.rglob("*.json")}
    assert run("daily", "morning") == 0
    assert {p: p.read_bytes() for p in root.rglob("*.json")} == first


def test_a_failed_download_stops_the_job_with_code_2(run, root, monkeypatch):
    monkeypatch.setattr(cli, "data_import", lambda p, a: 0)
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
