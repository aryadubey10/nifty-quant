# NIFTY quant simulator

[![tests](https://github.com/aryadubey10/nifty-quant/actions/workflows/tests.yml/badge.svg)](https://github.com/aryadubey10/nifty-quant/actions/workflows/tests.yml) [![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Test a trading idea on Indian shares **honestly**: with real charges, the companies that were in the index at the time, and a record of every idea that failed. Then watch it trade, day by day, in your browser, with pretend money.

### [▶ Try the demo in your browser](https://aryadubey10.github.io/nifty-quant/)

Nothing to install. The demo runs the real engine on invented companies and prices, because real prices may not be republished.

[![The simulator, showing buys and sales on a price chart](docs/demo.png)](https://aryadubey10.github.io/nifty-quant/)

It never places an order. It's a learning project, not investment advice.

## Why this exists

A beginner's backtest nearly always looks wonderful, and is nearly always wrong. It tests only companies that survived, forgets the charges, or quietly tries fifty ideas and shows the best one. Each of those mistakes has a guard here that you can read and check:

| The mistake | What this project does about it | See |
|---|---|---|
| Testing only today's winners | Uses the companies that were in the NIFTY 50 in each past month: 83 over the years, not today's 50 | [`universe.py`](src/quant/universe.py) |
| Seeing the future | A model may learn a result only after it has happened, and tests check it by removing the future | [`test_learning.py`](tests/test_learning.py) |
| Forgetting costs | Charges every Indian delivery fee, and assumes slightly worse prices than the open | [`costs.py`](src/quant/costs.py) |
| Trying until something looks good | Logs every experiment, limits how many are allowed, and writes down what would kill an idea before testing it | [`trials.csv`](research/trials.csv), [proposals](research/proposals) |
| Judging on the data you tuned on | Keeps January 2022 to October 2026 locked for one final test. The code refuses to show those years | [`research.py`](src/quant/research.py) |
| Trusting one program | A second engine, in JavaScript, must give the same trades and the same final value | [`test_simulator.py`](tests/test_simulator.py) |

## The honest result so far

**Nothing here has beaten simply holding the NIFTY 50 ETF, NIFTYBEES.** From 2017 to 2021, holding made 16.2% a year, the ten-share model strategy 16.8% and the trend strategy 12.3%. That small lead is within luck, and tax reverses it: about 14.1% a year for the model strategy against 16.1% for holding. Both strategies had smaller worst falls (about 20% against 35%). Everything that was tried, and why most of it was switched off, is in the [research report](research/REPORT.md). The strategies and the data are explained in [`src/quant/README.md`](src/quant/README.md).

---

## Run it on real prices in five minutes

You need a Mac or Linux computer, Python 3.12 or later, and [uv](https://docs.astral.sh/uv/). Node.js is only needed for the simulator's tests.

```bash
brew install uv                       # once
git clone https://github.com/aryadubey10/nifty-quant.git
cd nifty-quant
uv sync                               # installs the Python packages
uv run quant data import-community    # real daily prices, free, about a minute
uv run quant sim build                # writes simulator.html
open simulator.html                   # or double-click it
```

The repository holds no price data. `import-community` downloads it to `data/`, and `sim build` packs it into one HTML file. That file needs no internet and no installation, and it isn't committed, because the prices can't be republished (see *Data and licences*).

**If `uv run quant` says `No module named 'quant'`** on a Mac, your Desktop or Documents folder probably syncs with iCloud. iCloud marks everything inside `.venv` as hidden, and Python ignores hidden link files. Clearing the mark doesn't help, because it comes back within a second. Give the folder a name that iCloud leaves alone (this fixed it on the Mac where it was found):

```bash
mv .venv venv.nosync && ln -s venv.nosync .venv && chflags nohidden venv.nosync
uv sync --reinstall-package nifty-quant
```

---

## Reading the screen

**The badge, top right.** The page runs its own JavaScript copy of the trading engine. "✓ Matches the Python engine" means it repeated the plan's settings and got the same trades and the same final value, to the paisa. If it ever says "Differs", don't trust the page.

**The top row.** Account value, profit or loss after costs, what NIFTYBEES did over the same days, money from finished trades, profit or loss on shares still held, charges, and the deepest fall from a peak.

**The price chart.** Pick a company, or click any trade to jump to it.

| You see | It means |
|---|---|
| Hollow candle / solid candle | The day closed above / below its open |
| Black arrow up | A buy, with the number of shares and the price |
| Green arrow down and line | Sold at a profit, with the amount in rupees and percent |
| Red arrow down and line | Sold at a loss |
| Circle and dashed line | Still held, with the profit or loss so far |
| Grey background | The days being tested. Earlier days are there for context |

Switch on SMA 20, 50 and 200, EMA 20, Bollinger bands, volume, RSI and MACD. Drag to move and scroll to zoom.

**Replay.** Press **Play** to watch the period unfold a day at a time, or drag the slider. Space plays and pauses, and the arrow keys move one day. Everything on the page shows only what was known on that day.

**Account value.** The strategy against the same money left in NIFTYBEES. Dots mark days on which trades were closed.

**Where the money was made and lost.** One bar per trade, best to worst. Striped bars are still held.

**Every trade.** Dates, prices, costs, profit and why each trade ended. Click a heading to sort, or save the table as CSV. Buys skipped because the price opened above the limit are listed underneath.

**The longer picture, 2017 to 2021.** The three strategies over the years the model was built on. This is the chart that matters for judging them, and the settings don't change it.

**Desk tab.** What each role said after that day's close: the scout (unusual volume), the filter, the model, the bear (reasons not to buy), the risk rules and the clerk.

**Analysis tab.** For the chosen company: a count of buy and sell votes from moving averages, RSI, MACD and others, like TradingView's technical rating, then the model's ranks and the bear's objections. **The strategy doesn't use the vote count.**

---

## Changing the settings

Every change reruns the test at once. **Start from** loads a ready-made set, and **Reset** returns to the plan's values.

| Setting | Plan's value | What it does |
|---|---|---|
| Strategy | S2 | S2 buys the best-ranked shares. S1 holds NIFTYBEES while it is above its 200-day average. S0 just holds NIFTYBEES |
| Rank by the next | month | Which model picks the shares: day, week, month or year |
| Decide every | month-end | How often S2 chooses again: month-end, week-end or every day |
| Starting money | ₹1,20,000 | With little money, expensive shares don't fit their slot and are skipped |
| First decision | a date in the window | Buys happen at the next morning's opening price |
| How many | 10 | Shares held at once |
| Keep while ranked | 20 | A share is kept until its rank is worse than this |
| Most new names at once | 10 | Lower means less trading |
| Resize when off by | 25% | How far a holding may drift from its slot before it is adjusted |
| Use stops | off | Sell by rule between decisions |
| Stop loss / trail after a gain of / trailing stop | 6% / 12% / 6% | The stop rules, when switched on |
| Trend average | 200 days | For S1's rule and for S2's safety cut |
| Invested when below it | 50% | S2's share in the market when NIFTYBEES is below its average |
| Skip at this many serious objections | 0 (never) | The bear's veto |
| Cut back after big falls | on | Half invested after a 15% fall, no buying after 25% |
| Slippage | 0.1% | How much worse than the opening price you trade |
| Costs, times normal | 1 | 0 shows what costs take. 2 is a stress test |
| Use limit prices / limit above close | on / 1% | Skip a buy that opens too far above the last close |

**Things worth trying**

- Set *Decide every* to day and *Rank by the next* to day. The day model has the clearest signal, and costs still eat it.
- Set *Costs* to 0, then 1, then 2.
- Switch on *Use stops* and see which trades end earlier.
- Change *Strategy* to S0 and compare.

**A few weeks can't tell you whether a strategy works.** If a change looks good, press **Copy as command**. It gives you the line that tests the same settings on 2015 to 2021 and logs the result, which is the honest way to find out. Don't pick settings from the simulator's weeks.

**A link to a view.** Add settings after `#`, for example `simulator.html#strategy=S1&theme=dark` or `simulator.html#company=TCS&day=2026-12-04`.

---

## Other periods

```bash
uv run quant data import-community    # newest free prices, refreshed about weekly
uv run quant data update              # the same, plus Upstox's newest days (needs UPSTOX_TOKEN in .env)
uv run quant sim build                # the latest weeks again
uv run quant sim build --today        # after 6 PM, with today's closing prices too (needs the token)
uv run quant sim build --start 2020-02-03 --end 2020-04-30 --out crash.html
```

Any window after 31 October 2026 works, and so does any window between January 2017 and December 2021. In `crash.html`, choose 3 February 2020 as the first decision to see the 2020 crash: S2 lost 10.3% and NIFTYBEES 16.3%.

**January 2022 to October 2026 is refused.** Those years are locked as the final, one-time test of the strategy. Looking at results there, even once out of curiosity, would spoil the only fair test left.

---

## What it can't show

- **One price a day.** Orders fill at the opening price plus slippage. Real orders may do better or worse.
- **No dividends,** for the strategy or for NIFTYBEES.
- **It isn't live.** It uses finished days only, never a day that is still going on.
- **Unofficial prices.** They come from a volunteer's copy of NSE's daily files.

---

## More

| File | What it is |
|---|---|
| [`src/quant/README.md`](src/quant/README.md) | The strategies, how to use them, and what data they were trained and tested on |
| [`SIMULATOR.md`](SIMULATOR.md) | The simulator in more detail, including how it's built |
| [`research/REPORT.md`](research/REPORT.md) | Every result so far |
| [`QUANT_PLAN.md`](QUANT_PLAN.md) | The full build plan and what's left |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | How to help, and the rules that keep results honest |
| [`SECURITY.md`](SECURITY.md) | What the program can and can't do, how to keep your token private, and how to report a problem |
| [`CLAUDE.md`](CLAUDE.md) | Rules Claude Code follows in this repository |

Tests: `uv run pytest -q` (227 tests, about a minute). With Node.js installed, 12 of them check that the browser engine and the Python engine give the same fills and final value. They use invented prices, so they need no download.

## Data and licences

| Part | Licence |
|---|---|
| This code | MIT, see [`LICENSE`](LICENSE). It doesn't cover the parts below, which keep their own licences |
| Index membership lists, `vendor/pit-universe`, by marketcalls | MIT |
| TradingView Lightweight Charts, `vendor/lightweight-charts` | Apache 2.0. Keep the TradingView logo on the charts |
| Daily prices from [eod2_data](https://github.com/BennyThadikaran/eod2_data) | No licence stated, so they're downloaded, never committed. Don't publish `simulator.html` |
| Kronos (optional, cloned into `third_party/`) | MIT |

**How it was made.** By a student learning markets and programming, together with Claude, Anthropic's AI, which wrote most of the code. That is one reason for the tests, the second engine and the locked years: they check the work, whoever wrote it.

This project isn't connected with NSE, NSE Indices, Upstox, Zerodha or TradingView. Their names belong to them.

Nothing here can place an order, and no bot may touch a broker's login, app or website. Keep any `UPSTOX_TOKEN` in `.env`, which git ignores.
