"""Fixed inputs, fixed answers (an idea from Kronos's own tests).

If one of these changes, the engine now behaves differently. Either that is a bug, or it is
on purpose: then run `python tests/test_golden.py` to save the new answers, and say why in
the commit message.
"""
import json
from datetime import date
from pathlib import Path

import pytest

GOLDEN = Path(__file__).parent / "fixtures/golden.json"


def answers(data, cfg):
    from quant.research import backtest_etf, backtest_s2, momentum_scores, walk_forward
    day = data.month_ends[-2]
    out = {"scores": {}}
    for h in ("1d", "1w", "1m"):
        s = walk_forward(data, h, 5.0, 0.1, date.min, date.max, [day]).scores[day]
        out["scores"][h] = {c: round(float(v), 12) for c, v in s.sort_index().iloc[:5].items()}
    rows = [i for i in data.month_ends if data.members.on(i)]
    for name, c in (("s2", cfg), ("s2_exits", cfg.with_values({"exits.enabled": True}))):
        r = backtest_s2(data, c, momentum_scores(data, rows), 120_000.0, safety=True)
        out[name] = {"end": round(float(r.equity.iloc[-1]), 4), "fills": len(r.fills), "trades": len(r.trades)}
    r = backtest_etf(data, cfg, "S1", 250, 10_000.0)
    out["s1"] = {"end": round(float(r.equity.iloc[-1]), 4), "fills": len(r.fills), "trades": len(r.trades)}
    return out


def test_nothing_changed_by_accident(data, cfg, short_warm_up):
    want, got = json.loads(GOLDEN.read_text()), answers(data, cfg)
    for h, scores in want["scores"].items():
        assert got["scores"][h] == pytest.approx(scores, rel=1e-6)
    for name in ("s1", "s2", "s2_exits"):
        assert got[name] == pytest.approx(want[name], rel=1e-8)


if __name__ == "__main__":
    import sys

    class Save:
        @pytest.fixture(autouse=True)
        def save(self, data, cfg, short_warm_up):
            GOLDEN.parent.mkdir(exist_ok=True)
            GOLDEN.write_text(json.dumps(answers(data, cfg), indent=1) + "\n")
            print(f"saved {GOLDEN}")

        def pytest_collection_modifyitems(self, items):
            items[:] = items[:1]

    sys.exit(pytest.main([__file__, "-q", "-s"], plugins=[Save()]))
