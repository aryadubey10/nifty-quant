# Rules for Claude Code in this folder

`QUANT_PLAN.md` is the plan. Part 4 has the full rules and Part 6 the tasks. Do one task at a time, then stop.

**Never:**

- open the holdout (2022-01-01 to 2026-10-31), or show a return, rank IC or past ranking for those dates, outside Tasks 5 and 12
- write code that calls a broker's order endpoint, or open a broker's website or app
- upload with `--no-verify`, or publish real prices. The repository is public, and `ops/hooks/pre-push` checks every upload
- print or save a token. Secrets come from environment variables, kept in `.env`
- invent market data or guess a holiday. Made-up prices belong only in `tests/`
- change a gate, or a past row of `research/trials.csv` or `research/holdout_log.csv`
- use the simulator's month to choose a setting

**Always:**

- write the failing test first
- change `src/quant/engine.py` and `sim/engine.js` together, then run `tests/test_simulator.py`
- find out why `tests/test_golden.py` failed before saving new answers
- report results that disappoint as plainly as good ones
- explain new ideas in simple words: the user is learning Python, C++ and markets

**Commands**

```
uv sync                                   install
uv run pytest -q                          all tests, about a minute
uv run quant data import-community        free prices, refreshed weekly
uv run quant data update                  the same, plus Upstox's newest days (UPSTOX_TOKEN in .env)
uv run quant learned                      which days each model has learned from
uv run quant paper show --today           the virtual accounts, after 6 PM (--live while the market is open)
uv run quant research compare             S0, S1 and S2 on development data
uv run quant sim build                    simulator.html
uv run python tests/demo.py demo.html     the public demo, on invented prices only
```

**Where things are.** One trading day happens in `engine.py`. Everything the model may know is in `features.py` and `labels.py`, and `dataset.py` decides when it may learn it. Money is in `ledger.py`. Commands are in `cli.py`, and every number that can change is in `config/default.toml`.
