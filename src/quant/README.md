# The strategies: what they do, how to use them, and what data they've seen

This folder is the engine. This page explains the three strategies, the model behind S2, the data it was trained on, what it has and hasn't been tested on, and the commands to run it. To just look at it working, use the simulator: see the [main README](../../README.md).

**Summary:** on the years used to build it, the model strategy earned about the same as simply holding the NIFTY 50 ETF, and less after tax. It fell much less in the 2020 crash. The real test, on 2022 to October 2026, is locked and hasn't been opened.

---

## 1. The three strategies

All three trade only shares or the NIFTYBEES ETF on NSE. They only buy: no short selling, no borrowing, no futures or options. Decisions are made after a day's close and filled at the next day's open.

| | Rule | Decides | Trades a year |
|---|---|---|---|
| **S0, hold** | Put 95% of the money in NIFTYBEES and keep it | Once | 0 |
| **S1, trend** | Hold NIFTYBEES (95%) while its close is above its 200-day average, otherwise hold cash | Every day | about 5 round trips |
| **S2, the model** | Rank the NIFTY 50 members with the 1-month model and hold the best 10 | Each month-end | about 40 round trips |

**S0 is the benchmark.** Every other strategy has to beat it after costs, or there's no reason to use it.

### S2 in detail

1. **Rank.** After the last trading day of the month, the 1-month model scores every current NIFTY 50 member (section 2) and sorts them, best first.
2. **Size.** Each of 10 slots gets `equity × 0.98 × exposure ÷ 10`. Exposure is 100%, or 50% when NIFTYBEES closes below its 200-day average. Shares are whole. A share that costs more than its slot is skipped, and the next rank is taken.
3. **Keep or replace.** A holding stays while its rank is 20 or better. It is resized only when it is more than 25% away from its slot. The rest are sold, and the best-ranked shares not yet held are bought.
4. **Fill.** Next morning: sales first, then buys in rank order while cash lasts. Buys fill at open + 0.1%, sales at open − 0.1%, plus Zerodha's delivery charges. A buy is skipped if the share opens more than 1% above the last close, and it's retried for up to 3 days. A share stuck at a circuit limit (one price all day) can't be traded.
5. **Safety.** After a 15% fall from the account's peak, only half is invested. After 25%, nothing is bought for 63 trading days in a backtest; in real use, until you review it. Shares in `config/blocklist.csv` are never bought.

**Built but switched off**, because tests on 2015 to 2021 showed no improvement (`research/proposals/`):

- stop loss at −6% and trailing stop after +12% (P001: worst fall 12% instead of 20%, but 9.2% a year instead of 12.5%)
- skip a buy with three serious objections from the bear (P004: 11.4% a year)
- four candle-shape features (P002, P003)
- deciding every day, not at month-ends (P007: 5.4% a year instead of 16.8%, because four times the trades cost four times the charges)

P001 to P004 were measured when S2 still learned from month-ends only and made 12.5% a year.

### Costs

Zerodha delivery rates, checked September 2026, in `config/default.toml`. Brokerage is ₹0, but taxes and fees aren't.

| Buy and later sell | Shares | NIFTYBEES |
|---|---|---|
| ₹1,000 | ₹17.56 (1.76%) | ₹15.57 (1.56%) |
| ₹10,000 | ₹37.59 (0.38%) | ₹17.69 (0.18%) |
| ₹1,00,000 | ₹237.82 (0.24%) | ₹38.82 (0.04%) |

Most of the cost of a small trade is a flat ₹15.34 depository charge per sale. That's why a small account should trade only NIFTYBEES: S2 needs at least ₹1,20,000 before its ten slots are worth filling.

---

## 2. The model behind S2

Four small models, one per horizon, rank every member by how much it is expected to beat or trail the others over the **next day, week, month and year**. S2 uses the month model. The others appear in the daily ranking file and the simulator.

**What it looks at.** Nine numbers per share, from finished days only (`features.py`):

| Feature | Meaning |
|---|---|
| `mom_12_1` | return over the past year, leaving out the last month |
| `mom_6_1` | return over the past six months, leaving out the last month |
| `rev_21`, `rev_5`, `rev_1` | return over the last month, week and day |
| `vol_126` | how much the price has been swinging (six months) |
| `high_52w` | how close the price is to its one-year high |
| `turnover_chg` | rupees traded this month against the last six months |
| `liq_126` | how much is traded on a normal day |

On each day, each number is turned into a rank among the members, from −0.5 to +0.5. A share worth ₹150 and one worth ₹15,000 become comparable, and one wild value can't dominate.

**What it predicts.** Each share's return against the members' average (`labels.py`). For the month model: from the next day's open to the close 21 trading days after the decision. Predicting *relative* return separates picking shares from the market as a whole going up.

**How it learns: every day, from every day whose result is known.** Ridge regression, updated one batch at a time (`model.py`). Each trading day is a lesson: what the shares looked like that evening, and what they then did. The day, week and month models add one new lesson a day, 50 examples at a time, and recalculate their nine weights. They never need the old data again, and they can only learn a result after it has happened (`dataset.py`).

| Model | A result is known after | So on any evening, the only days not learned from are |
|---|---|---|
| Day | 2 trading days (buy at one open, sell at the next) | the newest 2 |
| Week | 5 trading days | the newest 5 |
| Month, which S2 trades on | 21 trading days | the newest 21 |
| Year (month-ends only) | 12 months | the past year |

This is as close as possible to "learn from everything except the last day". A month-long result for yesterday doesn't exist yet, and making one up would be cheating. `uv run quant learned` shows the exact days. Until December 2026 the week and month models learned only from week-ends and month-ends; learning daily made the month ranking better in all five test years (P006).

**Every score can be explained:** each feature's value × its weight adds up exactly to the score.

**Settings in use** (`config/default.toml`): every horizon keeps all past lessons at full weight. Models that slowly forgot the past did worse in testing. The penalty (`lambda_rel`) is 1.0 for day and week, 0.01 for month and 0.1 for year.

**How much it knows**, measured on 2015 to 2021 (rank IC: 0 is guessing, 1 is perfect):

| Horizon | Rank IC | t-statistic | In plain words |
|---|---|---|---|
| Day | 0.034 | 6.7 | The clearest signal, but half the list changes every day, and costs are about ten times the gain |
| Week | 0.031 | 2.5 | Weak |
| Month | 0.072 | 2.3 | The best ten beat the average by about 0.55% a month before costs, which still can't be told apart from luck (t = 1.3) |
| Year | −0.003 | −0.1 | Knows nothing |

---

## 3. The data

| | Source | Covers |
|---|---|---|
| **Prices** | [eod2_data](https://github.com/BennyThadikaran/eod2_data), a volunteer's copy of NSE's daily files | Daily open, high, low, close and volume from 1 January 2014, refreshed about weekly |
| **The newest days** | [Upstox](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/), with your own free token | Finished days that the free files don't have yet, so the models can learn every day |
| **Index members** | [`marketcalls/india-index-pit-universe`](https://github.com/marketcalls/india-index-pit-universe), pinned commit in `vendor/pit-universe/COMMIT` | Month-end NIFTY 50, 100 and 500 lists, January 2015 to November 2026 |
| **Trading days** | `config/holidays.csv` and `config/special_sessions.csv`, typed in by hand | Up to 31 December 2026. **Add 2027 before then, or the program stops** |

**Who is in the universe.** Each month, the companies that were *actually in the NIFTY 50 that month*, not today's list. Using today's list would test only the companies that survived and grew, which makes any backtest look better than it was (survivorship bias). Over the whole period that's 83 companies. Prices cover 99.79% of member-days; only CAIRN is missing. A company needs 253 days of prices before it can be ranked.

**How the prices are cleaned.**

- The source adjusts prices for splits and bonuses. `config/corporate_events.csv` fixes what it misses: volumes, and demergers such as ADANIENT's in 2015.
- **Why not take everything from Upstox?** It has no prices at all for companies that no longer exist (HDFC Ltd, CAIRN, IDFC), which would quietly turn the test into one of survivors only. It also doesn't correct for demergers. So `quant data update` keeps the free history and adds only new days. If the two sources disagree about a company, its new days wait, and it is left out of the ranking until they agree.
- An opening price far from both neighbouring closes, on a calm day, is replaced by that day's close (`quality.py`). NIFTYBEES had more than 90 of these, such as 67.00 between closes of 83.25 and 83.40. Buying at them made S1 look much better than it was.
- **Dividends aren't included,** for the shares or for NIFTYBEES. Both sides of every comparison are treated the same way.
- A missing day is never filled by copying the day before.

---

## 4. Trained on what, tested on what

The years are split into three parts, fixed before any result was looked at:

| Period | Name | Used for |
|---|---|---|
| 2014 | history only | Features need a year of past prices, so nothing is scored here |
| **2015-01-01 to 2021-12-31** | **development** | Training the models, choosing settings, and every result in this page |
| **2022-01-01 to 2026-10-31** | **holdout, locked** | The final test, **not opened yet** |
| 2026-11-01 onward | demonstration and paper | The simulator and the paper accounts |

**"Trained" means two different things here:**

- **The settings** (how fast to forget, how strong a penalty, how many shares) were chosen on **2015 to 2021** only.
- **The model's weights** keep learning. In a test, each day's ranking uses only results known by that day. For today's ranking, the model has learned from **every day since January 2015 whose result is known**, the locked years included.

The month model first needs 24 months of learning, so S2's results start on 31 January 2017.

**Tested on, so far: the same development years, walk-forward.** Each prediction was made before its result was known, which rules out the model "seeing the future". But the settings (how fast to forget, how strong a penalty) were *chosen* on these years from 9 options per horizon. So these results are somewhat flattered, and the code records how many settings were tried (`research/trials.csv`). That count is used to discount any later result.

| ₹1,20,000, 31 Jan 2017 to 31 Dec 2021, after costs | A year | Worst fall | Sharpe |
|---|---|---|---|
| S2, the month model | 16.8% | 19% | 0.83 |
| S0, hold NIFTYBEES | 16.2% | 35% | 0.68 |
| NIFTY 50 index, prices only | 15.5% | 38% | 0.57 |
| S1, 200-day trend | 12.3% | 20% | 0.60 |
| S2's rules with plain 12-month momentum | 10.4% | 21% | 0.34 |

**S2 has not beaten S0.** A lead of 0.6 points is well within luck. After tax it turns around, to about 14.1% a year against 16.1%, because S2 sells within a year and pays the higher short-term rate each time.

From the end of 2014 with ₹10,000, S1 made 5.8% a year against 11.7% for S0. Sharpe is measured above a 6% risk-free rate. Run `uv run quant research compare` to see this table again.

**The real test: the locked holdout, 2022 to October 2026.** No return, rank IC or ranking for those years has been shown. The code refuses unless `--open-holdout` is given, and it logs every opening in `research/holdout_log.csv`. It will be opened exactly twice:

1. For S1 on NIFTYBEES, after TradingView confirms the engine's trades (gates A and B1).
2. For the NIFTY 500 version of S2, after it is built and frozen (gate B2). The NIFTY 50 model will **never** be scored on these years, because it was looked at too much while being built.

The live models do *learn* from those years, so today's ranking is up to date. Nothing that shows how they did there is ever printed.

**After October 2026: the simulator and paper trading.** These are genuinely new days, but a few weeks are far too few to judge a strategy. From 23 November to 22 December 2026, S2 made +1.0% while NIFTYBEES made +0.35%. Starting on 2 November instead, S2 lost 2.0% while NIFTYBEES gained 9.2%.

**Not tested yet:** the engine against TradingView, three months of paper trading, real slippage (0.1% is a guess), and the Kronos forecasting model with its trained weights.

---

## 5. How to use it

Setup, from the repository's root:

```bash
uv sync
uv run quant data import-community      # free prices, about a minute
uv run quant data update                # or: the same plus Upstox's newest days, with UPSTOX_TOKEN in .env
uv run quant data verify                # missing days and unexplained jumps
uv run pytest -q                        # 227 tests
```

**Look at the strategies**

| Command | What it does |
|---|---|
| `uv run quant research compare` | S0, S1 and S2 on 2017 to 2021, the table above |
| `uv run quant learned` | Which days each model has learned from, and which it can't know yet |
| `uv run quant sim build` and `open simulator.html` | The simulator. Add `--today` after 6 PM to include today's closing prices |
| `uv run quant rank --asof 2026-12-18` | Rank every member as of a finished day, on all four horizons, with the reasons. Files go to `rankings/` |
| `uv run quant desk --asof 2026-12-18` | That day's one-page brief in `desk/`: unusual shares, top ranks, objections, paper orders |

Without `--asof`, `quant rank` says **"Stale"** when yesterday's prices are missing: the program won't rank old prices as if they were today's. `quant data update` fetches them, with an Upstox token in `.env`. Upstox has a day's final prices soon after midnight.

**Trade live with pretend money**

| Command | What it does |
|---|---|
| `uv run quant paper start NAME --strategy S2 --cash 100000` | Opens a virtual account. It chooses now, from finished days only, and buys at the next market open. S0 holds NIFTYBEES, for comparison |
| `uv run quant paper show --live --every 60` | While the market is open: the same accounts at the latest prices, again every minute until it closes. Or double-click `ops/live.command`, which first fetches and records the finished days |
| `uv run quant paper show --today` | After 6 PM: what every account holds, what each share made or lost, and the orders waiting. Looking changes nothing |
| `uv run quant paper step` | Records the finished days. `--mine` does only the accounts you opened. Without it, it also starts the plan's own two accounts: S1 with ₹10,000 and S2 with ₹1,20,000 |
| `uv run quant paper report` | Compares them with a backtest over the same days |
| `uv run quant daily morning` | The whole routine: prices, ranking, paper accounts, brief and order files |

A virtual account keeps the settings it started with. To try other settings, open another one beside it, for example `uv run quant --change portfolio.n_hold=5 paper start five-shares`. The time it was opened is saved in `state/accounts/`, so you can prove that the shares were chosen before the market opened.

**Test an idea, honestly**

1. Copy `research/proposals/TEMPLATE.md` and write the idea, what you expect, and what result would kill it.
2. Run it once on the development years: `uv run quant research trial --proposal P008 --what "..." --set portfolio.n_hold=5`
3. Write the result in the proposal, good or bad.

Every run is logged, and all proposals together get 20 runs a quarter (8 are used). The code refuses more, because trying many variations on the same years will eventually find one that looks good by luck.

**Real money.** `uv run quant signal` writes the order list for a real account, and `uv run quant real deposit / fill / status` keeps the record of what you actually did. **The order list stays empty until gates A and C pass** (`research/gates.json`), and nothing here can place an order: you do that yourself in your broker's app.

| Real money in | Needs |
|---|---|
| S0, hold NIFTYBEES | Gates A and C |
| S1 | Gates A, B1 and C |
| S2 | Gates A, B2 and C, and at least ₹1,20,000 |

Until something beats holding NIFTYBEES, S0 is the honest choice for real money, and it needs no model at all.

**Change a setting.** Every number is in `config/default.toml`. Change it for one run with `--change name=value`, for example `uv run quant --change portfolio.n_hold=5 research compare`. Any change alters the config hash written into every ranking, order file and trial.

**Where things are in this folder**

| File | Job |
|---|---|
| `engine.py`, `ledger.py`, `portfolio.py`, `costs.py` | One trading day, money, S0/S1/S2, charges. `sim/engine.js` repeats these and must stay equal |
| `features.py`, `labels.py`, `dataset.py`, `model.py` | What the model knows, what it predicts, when it may learn, and how |
| `rankings.py`, `signal.py`, `paper.py`, `accounts.py` | The daily files: rankings, order lists, paper and real accounts |
| `community.py`, `upstox.py`, `store.py`, `quality.py`, `universe.py`, `calendar.py`, `ids.py` | Prices, members, trading days and permanent company IDs |
| `research.py`, `metrics.py`, `gates.py` | Experiments, the trial budget, the holdout lock and the gates |
| `scout.py`, `bear.py`, `desk.py` | The daily desk: unusual volume, reasons not to buy, the brief |
| `kronos_adapter.py` | Kronos, a pretrained forecasting model, as an optional challenger |
| `simexport.py`, `cli.py` | The simulator's data, and the `quant` command |
