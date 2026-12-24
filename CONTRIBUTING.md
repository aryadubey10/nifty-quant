# Contributing

Questions, corrections and small fixes are welcome, from beginners too. You don't need a broker account or any real price data: the tests and the demo run on invented prices.

## Set up

```bash
git clone https://github.com/aryadubey10/nifty-quant.git
cd nifty-quant
git config core.hooksPath ops/hooks     # stops private files from being uploaded by mistake
uv sync
uv run pytest -q                        # about a minute
uv run python tests/demo.py demo.html   # the simulator, on invented prices
```

Install Node.js as well if you change anything in `sim/`. Without it, the tests that compare the two engines are skipped.

## The rules that keep results honest

1. **Write the failing test first.** For a bug, that is a test which shows the bug.
2. **No looking ahead.** A decision after the close of day T may use only data from day T or earlier.
3. **The two engines stay equal.** A change to `engine.py`, `ledger.py`, `portfolio.py` or `costs.py` needs the same change in `sim/engine.js`.
4. **January 2022 to October 2026 stays locked.** Please don't post results for those dates, even out of curiosity. They are the only fair test left.
5. **Never commit real prices.** Their licence doesn't allow it. Invented prices belong in `tests/`.
6. **An idea for the strategy starts as a proposal,** from [the template](research/proposals/TEMPLATE.md), and says what would kill it before it is run. Ideas that fail stay in the record.
7. **Nothing that can place an order** will be merged.

## Where help is most useful

- **Company notices.** Rows in `config/corporate_events.csv` that say "from memory" need checking against the company's own notice.
- **Running it elsewhere.** It is used on a Mac and tested on Linux. Windows has not been tried.
- **The NIFTY 500.** Its price files still have unexplained jumps, most of them probably demergers (Task 11 in `QUANT_PLAN.md`).
- **Clearer words.** If a sentence in the guides confused you, that is a bug worth reporting.
