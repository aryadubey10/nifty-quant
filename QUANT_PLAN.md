# NIFTY quant model: the idea and the build plan

Version 5, 22 December 2026. It replaces version 4. The engine and the simulator are now written, and the useful parts of the two projects you sent (the six Grok bots and Kronos) are built in.

- **Start here** says what's in the folder and what to type first.
- **Parts 1 to 3** are for you: the idea, what came from the two projects, and the choices.
- **Parts 4 to 6** are for Claude Code: rules, design and the tasks that are left.
- **Part 7** has the prompts to paste. **Part 8** covers going live, **Part 9** showing it to employers, **Part 10** the bots.

The simulator has its own guide, `SIMULATOR.md`.

---

## Start here

**The most important finding so far: nothing in this project has beaten simply holding the NIFTY 50 ETF, NIFTYBEES.** On ₹1,20,000 from 2017 to 2021, holding made 16.2% a year, the ten-share strategy 16.8% and the trend strategy 12.3%. The small lead is within luck, and after tax the ten-share strategy is behind (about 14.1% against 16.1%). Both strategies had a smaller worst fall (about 20% against 35%). So real money has no reason to follow either strategy today. The project is worth building for what you learn, what you can show, and the chance that a later idea does pass. Details are in `research/REPORT.md`.

**What's built, and what's left**

| Piece | State |
|---|---|
| Prices, membership, calendar, costs | Built. Free history, plus Upstox's newest days, so prices are complete up to yesterday (Task 2) |
| Features, four learning models, rankings with reasons | Built. Settings chosen on 2015 to 2021. The day, week and month models learn from every trading day whose result is known |
| Strategies S0, S1, S2, stops, safety rules | Built. The same engine runs the backtest, paper and orders |
| Scout, filter, bear, brief | Built, as code |
| News reader and helper bots | Role files written (Tasks 9 and 15) |
| Kronos | Adapter built, and run on the real Kronos code with untrained weights. The trained weights still have to be downloaded (Task 10) |
| Simulator | Built: `simulator.html` |
| TradingView check of S1 | Script and trade list ready. You run it (Task 4) |
| Paper accounts, real-account record, order files | Built. The three-month run starts in Task 8 |
| NIFTY 500 | The download and checks work. Research is Task 11 |
| C++ engine | Not started (Task 13) |

**Set it up**

1. Install the tools: `brew install uv node`. Node.js is only for the simulator's tests.
2. Unzip into place. In Terminal, with the zip in Downloads:

```bash
cd ~/Desktop
mv Quant Quant-old                      # only if you already have a Quant folder
unzip ~/Downloads/nifty-quant.zip       # makes ~/Desktop/Quant
cd Quant
```

3. Install, test and get the prices:

```bash
uv sync
uv run pytest -q
uv run quant data import-community
uv run quant research compare
open simulator.html
```

4. Run `claude` in the same folder and paste the first prompt from Part 7.

---

## Part 1. Your idea, reframed

**In one line:** a program that studies years of Indian share prices and, every trading day, ranks stocks by how much each is expected to beat or trail the others **over the next day, week, month and year**. It starts with the NIFTY 50 while you learn, then grows to all of the NIFTY 500. Its buy and sell list can be acted on by you or by a helper bot.

It has five parts:

1. **The memory.** Clean daily prices from 2014 onward, plus a record of which companies were in the NIFTY 50 and NIFTY 500 each month.
2. **The brain.** One small model per time horizon (day, week, month, year). Each learns from its own results as they come in. This is the online batch learning you asked for.
3. **The judge.** A backtester that replays history with real costs and tells you honestly which horizons beat simply buying the index. A horizon that fails is still shown, labelled **"failed: information only"**.
4. **The hands.** A daily ranking file to read, and a monthly order file to act on. A bot such as Grok or Claude can explain them. Sending orders automatically comes last.
5. **The desk.** Every day it flags unusual shares, argues against each buy, and writes a one-page brief (Part 2). Later, separate bots help with news and research (Part 10).

You can watch all five at work in the simulator.

The judge matters most. Nearly anyone can make a model that looks brilliant on old data. What is rare, and what employers look for, is proof that the result was not luck or a mistake.

**"Gets better over time" is a hypothesis, not a given.** A model that keeps learning can also learn noise. So the plan compares each learning model with a frozen copy. On 2015 to 2021, models that slowly forgot the past did worse than models that kept everything.

---

## Part 2. What came from the two projects

You asked for everything good in both. Each useful part is listed with where it went and, where it could be tested, what the test said. **Four of them went through five tests on 2015 to 2021, and none improved profit.** So they are built and can be switched on, but the ones that change trades are off.

### From the six Grok bots

The post's claim, $280 turned into $3,412 overnight, came with no proof. The way the bots divide the work is still sensible.

| Their idea | What's good about it | What it is here | Test result |
|---|---|---|---|
| **Scout** that watches for unusual volume | You can't read about 50 companies a day. It points at the few worth reading about. | `scout.py`. Flags a share when its volume is at least 2.5 times its 20-day median, it moved 2% or more, and at least ₹5 crore changed hands. Uses finished days only. | P005: flagged shares did no better or worse than the rest over five days. **A flag is not a signal.** |
| **Hard filter** that kills 98% | Simple checks come before opinions. | The brief shows how many shares are left after each check. S2 also skips shares that cost more than a slot, sit on your blocklist, or are stuck at a circuit limit. | Rules, not a forecast |
| **Reason finder** | An unusual move usually has a cause in the news. | The `why` role reads `why_request.json`, searches the news, and writes `why.md` with a link and date for each claim. It may suggest skipping, never buying. | Can't be backtested fairly: a model already knows old news |
| **Morning brief** | One page to read before the market opens. | `quant desk` writes `desk/<date>/brief.md`: scout, funnel, ten best ranks, objections, paper orders. | |
| **Same size for every buy** | One bad pick can't sink the account. | Ten equal slots in whole shares, and no single buy above 15% of the account. | Part of S2 from the start |
| **Exits**: −6%, or trailing after +12% | Losses are cut by rule, not by mood. | The `[exits]` settings. A stop starts the day after the buy, and a fall through the stop at the open sells at that worse price. | P001: worst fall 12% instead of 20%, but 9.2% a year instead of 12.5%. **Off.** |
| **Bear bot** with three reasons against each buy | Someone has to argue the other side. | `bear.py`. Nine checks, always at least three reasons, every one a number from prices. | P004, as a veto at three serious objections: 11.4% a year, same worst fall. **Off as a rule**, always written in the brief |
| **Scam-wallet veto** | Some things should never be bought, whatever the score. | `config/blocklist.csv`, for shares on NSE's ASM and GSM surveillance lists or any you rule out. | A rule |
| **Group chat** | You can see how a decision was made. | `desk/<date>/chat.jsonl`, and the Desk tab in the simulator. | |
| **No bot can bend the rules** | The rules hold when a bot is sure of itself. | Rules live in code and `config/default.toml`. The hash of the settings is written into every ranking, order file and trial. | |

**Left out:** memecoins, trading while you sleep, bots with access to a broker, and chat bots that make up numbers. Every number in the brief comes from code.

### From Kronos

Kronos is a model that writes possible future candles. Its authors say it learned from 45 exchanges around the world. Two things are useful: its methods, and the model itself as a challenger.

| Their idea | What's good about it | What it is here | Test result |
|---|---|---|---|
| **Read the whole candle**, not only the close | Where a day opened and closed inside its range says something about who was in control. | Four features in `features.py`, the `candle13` set: place of the close in the day's range, candle body, opening gap (5 days each) and daily range (21 days). | P002 and P003: no better for the day model, slightly worse for the month model. **Off** |
| **Scale each window, then clip it** | Shares at ₹150 and ₹15,000 become comparable, and a wild day can't take over. | Our features are ranks from −0.5 to +0.5 among the day's members, which does both. | Already in the plan |
| **Draw many futures** and see how far they spread | A forecast should say how sure it is. | `score_error` in `model.py`. Each score in the ranking has a `sureness`: the score divided by its own error. Below 1 is close to guessing. | Shown, not used to trade |
| **Swap only a few names at a time** (top-k with dropout) | Less trading, lower costs. | `max_swaps`: the most new names bought at one rebalance. | Set to 10, so it does nothing until you lower it |
| **Backtest with circuit limits and costs on both sides** | Otherwise a backtest buys shares nobody could buy. | A share with one price all day can't be traded that day. Buys and sells carry their own charges. | In the engine |
| **Fixed inputs, fixed answers** as a test | You notice at once when a change alters the results. | `tests/test_golden.py` | In the tests |
| **Score against the average, not in rupees** | Separates picking shares from the market going up. | Labels are each share's return minus the members' average. | Already in the plan |
| **A web page with candles and forecasts** | You learn faster by looking. | `simulator.html` | |
| **Forecast many shares in one batch** | Fast enough to run daily. | `kronos_adapter.py` asks for 20 paths for each member and keeps them apart, to show `score`, `spread` and `up_share`. | Works with the real code |
| **Fine-tune on your own market** | A general model may miss Indian habits. | Later, and only if the ready-made model earns it (Task 10). It needs a graphics card. | |

**Left out:** its calendar inputs (weekday, month), because they are the same for every share on a day and cancel out in a ranking. And replacing our model with Kronos: nothing shows it is better here. Its weights were released in August 2025 and its training data reportedly runs to June 2024, so a test on our locked years would be unfair. The only fair test is on forecasts saved from now on.

**Growing further.** The six bots run the day, and Kronos competes with our model. Each new idea goes through the same door: one proposal, one logged test, and then live forecasts before anyone believes it.

---

## Part 3. Money, choices and costs

The aim is learning how markets, data, models and honest testing work. Real money is the practice field.

**Profits are reinvested automatically.** Every order is sized from the account's current equity. Money you add is recorded as a deposit, so reports separate your deposits from what the strategy earned.

**Costs decide what a small account can trade.** At Zerodha rates [9], one buy and later sell of ₹1,000 costs ₹17.56 (1.76%), mostly a flat ₹15.34 depository charge. With ₹10,000 split across 10 stocks, that would eat most of what a strategy could earn. So a small real account trades only one ETF, NIFTYBEES. S2 runs on paper, and may trade real money only once the account reaches **₹1.2 lakh** and every gate has passed. Below ₹80,000 it goes back to the ETF. The gap between the two numbers stops it flipping back and forth.

**What the strategies did on 2015 to 2021.** From the end of 2014, S1 made 5.8% a year against 11.7% for holding, with a worst fall of 23% against 35%. Only 7 of its 34 trades made money. Version 4 said 8.6%, which was too high: the price file has more than 90 days with a false opening price, and buying at those flattered the result. The engine now cleans them.

**Safety rules for real money**

- About 91% of individual F&O traders lost money in FY25 [1], and about 7 in 10 intraday share traders in FY23 [2]. Avoid options and intraday trading.
- Use only money you could lose completely. Never use rent, fees or borrowed money.
- Whole years can be negative. NSE's own momentum index once fell about 68% from its peak [3].

### The choices, and why

| Question | Choice | Why |
|---|---|---|
| Language | **Python 3.12+ now, C++20 engine in Task 13** | Research moves fast in Python. Rebuilding the trading engine in C++, with a test that it matches exactly, mirrors how quant firms split the work and gives you real C++ to show. |
| Which stocks? | **Stage 1: NIFTY 50. Stage 2: all of the NIFTY 500.** Both use the members on each past date. | The NIFTY 50 had 83 companies over the whole period, so it's quick to work with. The NIFTY 500 covers about 92% of NSE's free-float market value [17]. One setting switches between them. |
| Horizons | **Day, week, month, year, each with its own model** | Each gets its own learning and its own honest test. |
| What trades real money? | **NIFTYBEES held (S0) or S1, once the gates pass. S2 from ₹1.2 lakh, if it passes** | Nothing has beaten holding yet. |
| Long or short? | **Buy only, no borrowing, no F&O** | You can't lose more than you put in. |
| Model | **Online ridge regression** on 9 features, one per horizon | It updates exactly with each new batch, is hard to overfit, and explains every rank. Kronos runs beside it as a challenger. |
| Prices now | **A volunteer's copy of NSE's daily files on GitHub** [19] | Free, no account, real prices up to 18 December 2026, refreshed about weekly. It is unofficial and excludes dividends. Splits and demergers are fixed in `config/corporate_events.csv`. |
| Prices for daily use | **The free history, plus the newest days from the Upstox API with an Analytics Token** (Task 2) | Free with an account, with candles from January 2000 [5][6]. The token is read-only and lasts a year [20]. |
| Index membership | **`marketcalls/india-index-pit-universe`**, pinned to commit `10bd1e25f93327b8b2d5f199ffcdc23bfe4c9b97` | MIT licence. Month-end lists from January 2015 to November 2026 [7][18]. It is an unofficial reconstruction. |
| TradingView | **For learning, for checking S1, and for the simulator's charts** | A Pine strategy tests one chart at a time. It can't rank 50 stocks. |

**Why "on each past date" matters.** If you test on today's list, you pick only companies that survived and grew. The backtest looks great and is false. This is called survivorship bias, the most common beginner mistake.

**Why not scrape NSE's website.** Its terms prohibit automated collection and use of its data for simulation [8]. Keep price data out of anything you publish, including `simulator.html`.

### The strategies

- **S0, hold.** Buy NIFTYBEES with 95% and keep it. Everything else has to beat this.
- **S1, the trend baseline.** Hold NIFTYBEES when its close is above its 200-day average, otherwise hold cash. It runs in both TradingView and Python, which checks the engine.
- **S2, the stock model.** Each month-end, rank the members with the 1-month model and hold the best 10.

### What trading costs

Zerodha delivery rates, checked September 2026 [9]. Brokerage is ₹0, but other charges apply. An equity ETF is cheaper than shares, because its securities transaction tax is 0.001% on the sale only [21].

| Buy and later sell | Shares | NIFTYBEES |
|---|---|---|
| ₹1,000 position | ₹17.56 (1.76%) | ₹15.57 (1.56%) |
| ₹10,000 position | ₹37.59 (0.38%) | ₹17.69 (0.18%) |
| ₹1,00,000 position | ₹237.82 (0.24%) | ₹38.82 (0.04%) |

---

## Part 4. Rules for Claude Code

> **For agentic workers:** use superpowers:executing-plans, or superpowers:subagent-driven-development if the user asks for subagents. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** connect the finished `quant` package to live data, prove it on paper, and then improve it.

**What exists:** one Python package, `src/quant/`, with a thin CLI in `cli.py`. Backtest, paper and order files share the same `engine.py`. `sim/engine.js` repeats that engine in the browser. Read the code before changing it: this plan describes decisions, not every line.

**Tech stack:** Python 3.12+ with uv, pandas, numpy, pyarrow, requests, pytest. Plain JavaScript and TradingView Lightweight Charts for the simulator. Task 13 adds C++20, pybind11 and scikit-build-core. Kronos needs PyTorch, as an optional extra.

### Global constraints

1. **No looking ahead.** A decision after the close on day T uses only data dated T or earlier. Orders fill at the open of the next trading day.
2. **The holdout is locked.** Development data ends on 2021-12-31. The holdout is **2022-01-01 to 2026-10-31**. It is opened exactly twice: once for S1 on NIFTYBEES alone (Task 5) and once for the NIFTY 500 models (Task 12). The NIFTY 50 models are never tested on it. Live models may *learn* from those dates, so that today's ranking is current, but nothing may show a return, rank IC or past ranking for them.
3. **Days after 2026-10-31 are for the simulator and paper trading.** Version 4 locked November 2026 as well. The end moved by one month so that the simulator could show the past month. It was decided before any result was looked at, and it leaves 58 months instead of 59. Don't move it again. The simulator's days are never evidence for a setting.
4. **Every experiment is logged** in `research/trials.csv`. Never delete rows.
5. **At most 9 settings for each of `1d`, `1w` and `1m` per universe, and exactly 1 for `1y`**, plus 20 trials a quarter for all proposals together. The code refuses more. The NIFTY 50 settings are used up, and so are 8 of this quarter's 20 (last quarter of 2026).
6. **No live order code until Gate C passes.** No task in this file may call a broker's order endpoint.
7. **Secrets** come from environment variables (`UPSTOX_TOKEN`), kept in `.env`. Never print a token. `.env`, `data/`, `state/`, `signals/`, `rankings/`, daily `desk/` folders and `simulator.html` are in `.gitignore`.
8. **Never invent market data.** If a download fails, stop and say so. Made-up prices belong only in `tests/`.
9. **Report honestly.** If a gate fails, write that down. Do not change the gate.
10. Dates are `datetime.date`, written as `YYYY-MM-DD`, in Asia/Kolkata. Money is INR as `float`.
11. Stocks are keyed by a permanent **company ID** (`cid`), never by ISIN or symbol, because both can change.
12. New dependencies need the user's approval.
13. **No bot gets broker credentials, or control of a broker app or website.** Bots read and write files in this folder only.
14. **The two engines stay equal.** A change to `engine.py`, `ledger.py`, `portfolio.py` or `costs.py` needs the same change in `sim/engine.js`.

### Review focus

The failures most likely to cost money. Each has a test already. Keep them passing.

| Failure | Expected behaviour | Test file |
|---|---|---|
| The model sees the future | Features, scores, scout and bear don't change when later days are removed | `test_learning.py`, `test_desk.py` |
| A normal day is mistaken for a month-end | Month-ends come from the exchange calendar, not from the latest bar | `test_basics.py` |
| A split or bonus rewrites old prices | It waits for your confirmation, then share counts are corrected and equity doesn't move | `test_prices.py`, `test_daily.py` |
| The whole download fails | Exit code 2, no order file, and the last good ranking is marked stale | `test_daily.py`, `test_cli.py` |
| A freak opening price | Replaced by that day's close | `test_prices.py` |
| A share gaps through its stop | Sold at the worse opening price | `test_engine.py` |
| A daily job runs twice | Same files, and nothing is learned or traded twice | `test_daily.py`, `test_cli.py` |
| The account is near ₹1 lakh | No flipping between S1 and S2 | `test_daily.py` |
| A research bot tries many ideas | Refused over the budget, and the refusal is logged | `test_research.py` |
| The browser and Python disagree | 12 settings give the same fills and equity, and the page shows a badge | `test_simulator.py` |

### Folder layout

```
QUANT_PLAN.md  SIMULATOR.md  README.md  CLAUDE.md
simulator.html                      the finished simulator, open it in a browser
config/default.toml                 every number the engine uses
config/holidays.csv                 NSE holidays, typed in by hand each year
config/special_sessions.csv         weekend sessions, such as Muhurat
config/corporate_events.csv         splits and demergers the free prices miss
config/blocklist.csv                shares never to buy
src/quant/
  config calendar ids universe      settings, trading days, companies, members
  community upstox store quality    prices: free, Upstox, saved, checked
  actions costs                     splits you confirm, charges
  features labels model dataset     what the model knows, and when
  ledger engine portfolio           money, one trading day, S0 S1 S2
  metrics research gates            results, experiments, locks, gates
  rankings paper accounts signal    the daily files
  scout bear desk kronos_adapter    ideas from the two projects
  simexport cli files               the simulator's data, commands
sim/                                the simulator's engine, page and styles
tests/                              all tests
pine/s1_trend.pine                  S1 for TradingView
research/                           REPORT.md, trials.csv, gates.json, holdout_log.csv, proposals/
.claude/agents/  ops/               bot roles, daily job
vendor/                             membership lists and the chart library, with licences
data/ state/ rankings/ signals/     made by the program, not committed
```

---

## Part 5. Design details

**Trading calendar.** Up to the last stored NIFTYBEES bar, trading days are the dates on which it has a bar. **For every date after that bar, including yesterday if it is missing**, they are weekdays not in `config/holidays.csv`, plus the dates in `config/special_sessions.csv`. T is a month-end only if the *next* trading day falls in another month, and a week-end only if the next trading day falls in another ISO week. **The latest bar is never assumed to be the end of anything.** The daily job warns when the holiday file doesn't cover the next 40 days, and any command that needs a missing date stops and asks for it.

**Universe.** Config `universe` is `"NIFTY50"` (stage 1) or `"NIFTY500"` (stage 2). At each month-end T, take that index's snapshot rows whose date falls in T's calendar month, drop rows with `is_extra = True`, and keep stocks with at least 253 closes up to T. That list is used for every trading day of the following month. A stock with no bar on a given day is left out of that day's ranking. The pinned file ends in early December 2026, so it must be updated every month (`quant universe update`). If T's month is missing, the latest snapshot may be used with a warning for up to 45 days. After that, no orders are written.

**Features**, for each stock on day T, from adjusted closes `P` and daily traded value `V`:

| Name | Formula |
|---|---|
| `mom_12_1` | P[T-21] / P[T-252] − 1 |
| `mom_6_1` | P[T-21] / P[T-126] − 1 |
| `rev_21` | P[T] / P[T-21] − 1 |
| `rev_5` | P[T] / P[T-5] − 1 |
| `rev_1` | P[T] / P[T-1] − 1 |
| `vol_126` | standard deviation of the last 126 daily log returns |
| `high_52w` | P[T] / max(P[T-251..T]) |
| `turnover_chg` | mean V over 21 days / mean V over 126 days |
| `liq_126` | log of median V over 126 days |

**Extra features, off by default.** The `candle13` set adds four from Kronos's idea: `close_place_5` (where the close sits in the day's range, −1 to +1, 5-day average), `body_5` (sum of close / open − 1 over 5 days), `gap_5` (sum of open / last close − 1 over 5 days) and `range_21` (average of (high − low) / close over 21 days).

**Which prices each run uses.** Every ranking, including the day ranking, is built from *complete past days* only. The 1-day model reads up to 252 earlier days for each stock, so an empty or half-finished morning can't distort it.

| Run | Prices used | What it does |
|---|---|---|
| **Evening preview**, 6:30 PM on T | Stored days, plus T's finished bar from the Intraday API, in memory only | Writes a ranking marked `preview`. Models don't learn, and no orders are written. It refuses if a stored day is missing before T. `quant sim build --today` uses the same prices. |
| **Morning final**, 7:30 AM on the next trading day | T's official bar from the Historical API, which appears around 7 AM [22] | Models learn, then the final ranking and order files are written before the 9:15 open. |

If T's official bar is missing at 7:30, try again at 8:00 and 8:30. If it is still missing, keep the last good ranking, mark it `stale: information only` with its age in days, and write no orders. The same applies if more than 5% of the universe has no bar for T.

Two things are never done, because each creates the bias it looks like it removes:

- **Never use a bar from a morning still in progress.** A 10 AM price is not comparable with full-day prices, and its traded value looks tiny.
- **Never copy yesterday's price into a missing day.** It invents a 0% move, which corrupts `rev_1`, `rev_5` and `vol_126`. The past fills the gap by being the history the features read, not by standing in for today.

**Feature details.** Indices count trading days for that stock. On each day, every feature is rank-scaled across that day's universe to −0.5 to +0.5: `(average rank − 1) / (n − 1) − 0.5`, with ties sharing their average rank and a single stock getting 0.

**Horizons.** Each horizon has its own learning model. Its *step dates* are when it learns, and its label runs from the next open to a later step date:

| Key | Step dates | Label end E for decision day T | Batches a year | Scoring starts after |
|---|---|---|---|---|
| `1d` | every trading day | **the open two trading days after T** | 252 | 250 batches |
| `1w` | week-ends | the next week-end | 52 | 104 batches |
| `1m` | month-ends | the next month-end | 12 | 24 batches |
| `1y` | month-ends | the month-end 12 months later | 12 | 24 batches |

**Learning every day.** The `1w` and `1m` models take a lesson from **every trading day**, not only from step dates (P006). Such a lesson ends at the close 5 or 21 trading days after T, and is used only after that close. So on any day the only days left out are those whose result does not exist yet. Step dates still decide when the first score counts and when rank IC is measured. Lessons that start a day apart overlap, so the error of a score is widened by √5 or √21. `1y` still learns at month-ends. `learn = "steps"` in `config/default.toml` brings the old way back, and `quant learned` lists the days.

**Label.** For `1w`, `1m` and `1y`: `y(T) = close(E) / open(T+1) − 1`. For `1d`: `y(T) = open(T+2) / open(T+1) − 1`, because a 1-day position is held overnight from one open to the next. (Open to close on the same day would be an intraday trade.) Then subtract the average across that day's universe. If a stock has no bar at E, use its last close before E and flag it. A label is used only after the close of E.

**Learning.** At each step date t, a horizon's model first adds, in date order, every batch whose label end E ≤ t that it hasn't learned yet. It then scores t. For each batch `X, y`:

```
A = d * A + XᵀX          b = d * b + Xᵀy
λ = λ_rel * trace(A) / k          (k = the number of features)
w = (A + λI)⁻¹ b
d = 0.5 ^ (1 / (half_life_years * batches_per_year))      d = 1 when the half-life is infinite
```

This gives the same weights as refitting on all past batches with older ones counting less. Only `A` and `b` are saved. Making λ relative to `trace(A)` lets one grid work for every horizon. `1y` is not searched: it uses an infinite half-life and `lambda_rel = 0.1`, because development data holds only about 4 independent years to score. On days that aren't step dates, a horizon scores with its latest weights. **Every horizon ranks every trading day.** Models learn only in the morning final run, from official bars.

**How sure a score is.** `error = sqrt(noise × xᵀ(A + λI)⁻¹x)`, where `noise` is the squared error left over per observation. The ranking shows `sureness = |score| / error`. It is optimistic, because shares move together, so treat 1 as guessing and 2 as weak.

**One trading day** (`engine.py`), always in this order:

1. Orders decided after yesterday's close are filled at today's open. Sales go first, then buys in rank order while cash lasts. A share with no bar, or with one price all day, can't be traded.
2. If exits are on, each holding bought before today is checked against its stop. The stop is 6% below the average cost, or 6% below the highest close once the share has closed 12% above cost, whichever is higher. A sale happens at the stop, or at the open if that is lower.
3. Holdings are valued at today's close.
4. On a decision day, new orders replace any that are still waiting.

**Portfolio (S2).** `decide` in `[portfolio]` says how often S2 chooses: month-ends (the plan's choice), week-ends or every day. Deciding every day cost more than half of the yearly return (P007). A slot is `equity × 0.98 × exposure / 10`. Keep a holding while its 1m rank is 20 or better, and replace the rest with the best-ranked stocks not held, at most `max_swaps` new names at once. Buy whole shares, and skip a share that costs more than its slot. A kept holding is resized only when it is more than 25% away from its slot. When NIFTYBEES closes below its 200-day average on T, exposure is 50% instead of 100%. Shares on the blocklist are never bought.

**Fills.** Buys at open × 1.001, sells at open × 0.999, plus all charges. The 0.1% is an assumption, to be replaced with measured slippage from live trading.

**When a limit is missed.** The buy limit is the reference close × 1.005 for the ETF and × 1.01 for shares. If the open is above it, the buy is skipped and tried again the next trading day with a new reference close, up to 3 days in all, then dropped until the next signal. The sell limit is the reference close × 0.995 for the ETF and × 0.99 for shares, but sells always complete on the same day: if the limit isn't met, re-price it. The backtest, paper account and real order files all follow this rule. Gate A turns the rule off, because the Pine script has no limits.

**Splits and bonuses.** At each sync the last 30 days are downloaded again. If old closes changed, that stock's full history is replaced. The ledger has a `corporate_action` event that multiplies the share count and divides the average cost, so a 1:1 bonus never looks like a 50% loss.

**Odd opening prices.** If a day opens more than 5% away from both the last close and its own close, on the same side, while the closes moved less than 3%, that opening price is replaced by the close.

**Dividends.** The free prices exclude them. Task 2 finds out whether Upstox's include them. If they do, S2 is compared with the index's total return. If not, it is compared with the index's price return. Both sides are always treated the same way.

**Safety limits.** At a 15% fall from the account's peak, halve the invested share. At 25%, stop buying: for 63 trading days in a backtest, and in the real account for as long as the fall is 25% or more. These are design choices, not proven optimal numbers. The backtest reports results with and without them.

**Which strategy the real account uses.** Checked at month-ends only. Move up to S2 at ₹1,20,000 (`s2_enter_equity`), move back below ₹80,000 (`s2_exit_equity`). S2 also needs Gates A, B2 and C to have passed. Otherwise use S1 if Gates A, B1 and C passed, or S0. The order file on a switch day lists every sell and buy needed.

**Order limits.** S2: no single buy above 15% of equity. S0 and S1: up to 96%, in NIFTYBEES only. At most 25 orders a day. Sells are never blocked by the size limit.

**Compounding and deposits.** Orders are sized from current equity, so profits are reinvested. Deposits and withdrawals are recorded separately, and returns are time-weighted, so added money never looks like profit.

**The desk.** For each finished day:

- *Scout* flags a share when volume ≥ 2.5 × the median of the 20 days before, the move is ≥ 2% either way, and ≥ ₹5 crore was traded.
- *Bear* checks nine things and gives each a nearness, where 1 means the line is crossed. Crossed ones are "serious", the nearest others are "watch":

| Objection | Serious when |
|---|---|
| `trend` | the close is below its 200-day average |
| `heat` | RSI(14) ≥ 75, or the close is ≥ 15% above its 50-day average |
| `rough` | its 126-day volatility is in the top fifth of members |
| `falling` | it fell ≥ 8% in five days |
| `heavy_selling` | a falling day this week had ≥ 3 × normal volume |
| `far_from_high` | it is ≥ 25% below its one-year high |
| `unsure` | the model's score is smaller than its own error |
| `market` | NIFTYBEES is below its 200-day average |
| `jumpy` | it fell ≥ 10% in one day in the past year |

- *Brief* puts both together with the paper orders. *Chat* keeps one line per role.

**Kronos.** Each member's last 250 finished candles go in, and 20 separate five-day paths come out (temperature 1.0, top-p 0.9, fixed seed). `score` is the average change, `spread` how far the paths disagree, `up_share` the share that end higher. A saved forecast is never rewritten. `quant kronos score` marks only forecasts whose five days have passed, and uses ones that don't overlap.

**The simulator.** `quant sim build` puts the prices, each day's scores, the desk's lines and `engine.js` into one HTML file. It refuses any window that touches the holdout. It also runs the plan's settings in Python and stores the result, and the page repeats the run and shows whether they match.

---

## Part 6. Tasks that are left

The engine is written, so these tasks connect it, check it against the outside world, and improve it. Do them in order. Every task ends with `uv run pytest -q` passing and a commit.

### Task 1. Unpack and prove it runs

- [ ] `git init` if the folder isn't a repository yet. Check that `.gitignore` leaves out `data/` and `simulator.html`, then commit everything else.
- [ ] `uv sync`, then `uv run pytest -q`. Expected: everything passes. Without Node.js, the browser-engine tests are skipped.
- [ ] `uv run quant data import-community`. Expected: 83 companies, and only `CAIRN` missing.
- [ ] `uv run quant data verify`. Expected: coverage 99.79%, and no gaps.
- [ ] `uv run quant research compare`. Expected: S0 16.2%, S2 16.8% and S1 12.3% a year for 2017 to 2021. Small differences mean the free price files were corrected since. Large ones need an explanation before going on.
- [ ] `uv run quant sim build`, then open `simulator.html`. The badge at the top right must say "✓ Matches the Python engine".
- [ ] Explain to the user, in simple words, how one trading day works in `engine.py`.

### Task 2. Connect Upstox

**Done on 22 December 2026, in a different way than first planned.** Upstox has no prices for companies that no longer exist, so taking everything from it would bring back survivorship bias. `source = "community+upstox"` keeps the free history and adds only the newest finished days. Details are in `REPORT.md`, *Upstox against the free files*.

- [x] The user puts an **Analytics Token** [20] in `.env` as `UPSTOX_TOKEN=...`. Never print it.
- [x] Compare the real replies with `parse_candles`. Two faults fixed, with tests: some days arrive twice, and one refused ISIN stopped the whole download.
- [x] Compare daily closes with the community prices for all members. Present members agree to the paisa over the past year.
- [x] Find out what Upstox adjusts for: splits and bonuses yes, demergers no. Older prices of some companies look adjusted for large dividends. `prices_include_dividends` stays false.
- [x] Add the missing volume corrections for BSE, Trent and Tech Mahindra, from public notices.
- [ ] Check the rows in `config/corporate_events.csv` whose basis says "from memory" against the companies' notices.
- [ ] When `quant data update` prints a note about a company, look at its notice before adding a row to `config/corporate_events.csv`.

### Task 3. Holidays and members for 2027

Without this the program stops on 31 December 2026.

- [ ] NSE released the 2027 list on 22 December 2026, according to the press. The user checks it against NSE's official 2027 holiday circular. Type it into `config/holidays.csv`, and any special sessions into `config/special_sessions.csv`. Never guess a date.
- [ ] `quant universe update` once a month. Look at the changes it lists. A "new" ISIN is often an old company with a new number, so check the company's name before running it again with `--accept`.
- [ ] Test: with the new list, `next_day(2026-12-31)` is the first trading day of 2027.

### Task 4. Gate A: does TradingView agree?

- [ ] The user pastes `pine/s1_trend.pine` into TradingView's Pine editor on `NSE:NIFTYBEES`, daily chart, and exports the list of trades.
- [ ] `uv run quant research s1-trades` writes ours to `research/s1_trades.csv`, with limits and slippage off.
- [ ] Compare them trade by trade. Compare dates and prices, not profit, because the script leaves out the flat ₹15.34 charge.

> **Gate A.** At least 10 consecutive S1 trades match on entry and exit dates, with prices within 0.2%. Explain every mismatch. Likely causes are dividend adjustment and the odd opening prices our engine cleans.

- [ ] Record it: `quant gate A passed --note "..."`, or `failed`.

### Task 5. Gate B1: open the holdout for S1

- [ ] Ask the user before this step. It can be done only once.
- [ ] `quant holdout s1 --open-holdout`. The result goes to `research/holdout_s1.json` and `REPORT.md`.

> **Gate B1.** On the holdout, after costs and with limits on, S1 must have both a smaller worst fall and a higher Sharpe than S0. Cash earns nothing, and Sharpe is measured above 6% a year.
> **If it fails, a small real account uses S0.** S1 stays on paper.

### Task 6. The daily job on the Mac

- [ ] Run `ops/daily.sh morning` by hand on two days. If yesterday's final prices are missing it ends with code 2 (stale). That is correct. Upstox had them soon after midnight on 23 December 2026.
- [ ] Run `ops/daily.sh evening` after 6 PM, and check that the preview changes nothing in `state/models/`.
- [ ] Install `ops/com.quant.daily.plist` as its comment explains. Set the Mac's time zone to India.
- [ ] Create a file named `STOP` and check that nothing runs. Delete it.

### Task 7. Practise the real-account record

- [ ] In a copy of the folder, record a deposit, a buy, a sale and a withdrawal with `quant real ...`, and explain each line of `quant real status` to the user.
- [ ] Run `quant signal`. With old prices it must say "Stale" and write no file. After `quant data update` it must write a file with no orders, and say that Gates A and C have not passed.
- [ ] Ask the user whether anything in the order file is unclear, and fix the wording.

### Task 8. Paper trading, and Gate C

- [ ] Start both accounts: `quant paper step`. `paper_s1` has ₹10,000 and `paper_s2` ₹1,20,000. S2 buys nothing until the first month-end.
- [ ] The daily job then moves them forward. A missed day is caught up from stored prices.
- [ ] `quant paper report` compares them with a backtest over the same days.

> **Gate C.** Three monthly rebalances with no missed trading day, no manual fix, and paper equity within 0.5% of the backtest, for both accounts. Confirming a split is not a manual fix.
> Three months can show that the system works. They are far too short to show that a strategy makes money.

### Task 9. The desk

- [ ] After the daily job, ask the `why` role to read `desk/<date>/why_request.json` and write `why.md`. Do this by hand for two weeks before scheduling anything, because each run costs model time.
- [ ] Check ten of its claims against their links with the user. Tighten `.claude/agents/why.md` if any is wrong.
- [ ] Put the current NSE surveillance names that are index members into `config/blocklist.csv`, with dates and reasons. The user downloads NSE's list by hand.
- [ ] Keep a tally in `desk/skips.csv`: each order the bear or `why` suggested skipping, and what the share did over the next month. After six months it shows whether their advice is worth anything.

### Task 10. Kronos as a challenger

- [ ] Clone Kronos into `third_party/Kronos` at commit `67b630e67f6a18c9e9be918d9b4337c960db1e9a`, and run `uv sync --extra kronos`. The first run downloads the weights from huggingface.co.
- [ ] Run `quant kronos forecast --size small` on a finished day and time it. If it takes over ten minutes, use `--size mini`.
- [ ] Add it to the daily job after `quant rank`, as a step that may fail without stopping the rest. It saves forecasts and touches no order.
- [ ] After three months, run `quant kronos score`, and compare its rank IC with the week model's on the same days.

Kronos gets a vote only through the promotion rule in Task 14. Fine-tuning on Indian prices comes after that, needs a graphics card, and must stop at 2021 data.

### Task 11. Stage 2: the NIFTY 500, development data only

You may start this while Gate C is still running.

- [ ] Set `universe = "NIFTY500"`, get the prices, and run `quant data verify`. A trial run on 22 December 2026 found prices for 97.30% of member days (95% is needed), and **64 unexplained jumps in price, 42 of them before 2022**.
- [ ] Find the company's own notice for every one of those jumps, and add it to `config/corporate_events.csv`. Most are probably demergers, where part of the company was split off. Left alone, each looks like a crash and spoils the result. For a confirmed demerger, the factor is that day's first open divided by the last close, as in the rows already there. Without a notice, don't add a row: tell the user.
- [ ] Add 0.3% slippage for shares outside the NIFTY 100, tests first, in **both** engines. `vendor/pit-universe/NIFTY100.csv` has the members.
- [ ] Run `quant research grid` and `quant research compare`. These are new trials.
- [ ] Choose one setting per horizon: for `1m`, the best Sharpe of S2 over the index after costs; for `1d` and `1w`, the best t-statistic. Prefer a neighbour if the winner is an isolated spike. Write it in `REPORT.md`, set `tag = "frozen-v1"`, commit and tag. Nothing may change after this.

### Task 12. Open the holdout once more, and Gate B2

- [ ] Ask the user first. If S2 lags the index on development data for the NIFTY 500 too, say so: opening the holdout for an idea that already failed uses it up for nothing.
- [ ] `quant holdout s2 --open-holdout`. It compares S2 with the index, plain momentum, doubled costs, and **the same model with learning frozen at the end of 2021**.
- [ ] Not written yet, so add these with tests before opening: the equal-weight universe, a repeat with ₹10,00,000, and top-10 portfolios for `1d` and `1w` after costs.
- [ ] Write every number in `REPORT.md`, and each horizon's status in `gates.json`.

> **Gate B2, for S2 and the `1m` horizon.** All must hold on the holdout:
> 1. S2 beats the index and the plain momentum portfolio, after costs.
> 2. It still beats the index when all costs are doubled.
> 3. Its worst fall is no more than 5 percentage points deeper than the index's.
> 4. The deflated Sharpe of its **monthly return over the index** is at least 0.90, counting every `1m` trial logged in both universes.
>
> Number 4 is hard on purpose. With 58 months, S2 needs a yearly Sharpe of about 0.6 over the index, even before counting trials.
>
> **Other horizons.** `1d` and `1w` are `"passed"` only if holdout mean rank IC > 0 with a t-statistic of at least 2 on step dates that don't overlap, **and** their top-10 portfolio beats the equal-weight universe after costs. `1y` can be at most `"weak evidence"`. Anything else is `"failed: information only"`.
>
> **If S2 fails, it never trades real money.** That's a normal outcome, and the project is still worth showing. A new idea needs new unseen data, which means paper trading it from that day on.

- [ ] If it passes, the NIFTY 500 version still needs its own three monthly rebalances under Gate C.

### Task 13. The C++ engine

**Files:** `cpp/pyproject.toml` (scikit-build-core, pybind11), `cpp/CMakeLists.txt`, `cpp/include/engine.hpp`, `cpp/src/engine.cpp`, `cpp/src/bindings.cpp`, `tests/test_cpp_parity.py`

**Produces:** a module `quant_engine` that repeats `ledger.py`, `costs.py` and `engine.py`. `sim/engine.js` is a good model for it, because it is already a second copy that matches.

- [ ] Reuse the 12 settings in `tests/test_simulator.py` as the test: same fills, and equity within 0.01.
- [ ] Test: the seven cost values in `tests/test_basics.py`.
- [ ] Print the time per backtest for both engines in `REPORT.md`. Speed isn't the point. Matching exactly is.

### Task 14. Shadow models, and how anything gets promoted

- [ ] Build `shadow.py`: `quant shadow add <proposal-id>` registers a changed setting with today's date, `quant rank` also scores it into `state/shadows/<id>/`, and `quant shadow report` compares it with the live model using only later dates.
- [ ] Test: a shadow never writes to `signals/` and never changes the live models.
- [ ] Test: promotion is refused before the minimum time below.

**Promotion rule.** A shadow, Kronos included, replaces a live model only when it has run for at least **6 months for `1d`, 12 for `1w` or 24 for `1m`**, its rank IC beats the live model's with a t-statistic of at least 2 on the paired difference (and, for `1m`, on S2's paper return after costs), and the user approves it. Each promotion is a new tag. Kronos's five-day forecasts count as `1w`.

### Task 15. Research bots

Start this only when at least one horizon has passed in `gates.json`.

- [ ] Let the `researcher` role write proposal P008. The user approves it before the run.
- [ ] Read the result together. Is it better than luck, after counting all trials?

### Task 16. Show it

- [ ] Make a public repository without price data, tokens, account details, current rankings or `simulator.html`.
- [ ] Record a short screen video of the simulator, or build a page from made-up prices and label it as made up.
- [ ] Put the finding first: what was tested, what failed, and how the project knows.

---

## Part 7. Prompts for Claude Code

**To start:**

> Read CLAUDE.md and QUANT_PLAN.md fully. The engine is already written, so don't rebuild it. Do Task 1 only. Show me the output of each command, tell me about anything that differs from what the plan expects, and explain in simple words how one trading day works in `engine.py`. I am learning Python and C++, so point out one concept worth studying. Stop there.

**For each later task:**

> Do Task N from QUANT_PLAN.md. For any code change, write the failing test first. Do not start the next task. Stop and ask me if the plan and reality disagree.

**To refresh the simulator each week:**

> Run `quant data import-community` and `quant sim build`. Tell me what S2 bought and sold since last week, what each trade made or lost, and how it compares with holding NIFTYBEES. Don't suggest settings from it.

**To test an idea from the simulator:**

> I changed these settings in the simulator: (paste the copied command). Write it up as the next proposal from `research/proposals/TEMPLATE.md`, including what would kill it. After I approve it, run it once and fill in the result.

**To look for mistakes, after any change to the engine or features:**

> Review this code only for looking ahead and survivorship bias. Try to break it: write a test that would catch a leak, and tell me what you found even if it is nothing.

**For the helper bot (Grok, Claude or any other), with the brief or order file attached:**

> Explain this file in simple words. Tell me the data date, which horizons have status "passed", and which are untested or information only. You may warn me about news, results dates or anything unusual, and you may suggest skipping an order. You must not add a stock, raise a quantity, or place an order. If `valid_until` has passed, tell me to ignore the file.

A chat bot can be confidently wrong, so it may only make the plan more careful, never bolder.

---

## Part 8. Going live, only after the gates

| Real money in | Needs |
|---|---|
| S0, holding NIFTYBEES | Gates A and C |
| S1 | Gates A, B1 and C |
| S2 | Gates A, B2 and C, and ₹1.2 lakh |

1. **By hand first.** Read the order file and place the orders yourself in your broker's app. You need no order API and no static IP. **A small account trades only NIFTYBEES**, about 5 round trips a year with S1. Record every fill with `quant real fill`, or the next order file will be wrong.
2. **Then semi-automatic.** The program prepares the orders and you type a confirmation. Zerodha's Personal API is free and can place orders, and its official Python client is `pykiteconnect` [4]. It has no market data [12], so prices still come from Upstox.
3. **Fully automatic last,** and only if it saves you something. For a few orders a month, it may not.

**When you use an order API**

- A static IP registered with the broker is required, at roughly ₹1,500 a year [13].
- Below 10 orders a second you don't need to register the strategy with the exchange.
- Plain market orders aren't allowed through the API. Use limit orders [13].
- Zerodha's access token expires each morning, so a fresh login is needed on trading days [12].
- A self-built algorithm may be used for yourself, your spouse, and dependent children and parents, not for others [14].
- **Do not sell or share signals or rankings** without advice. A provider of black-box algorithms must register as a SEBI Research Analyst [14].

**Before anything goes live,** read the "nothing has beaten holding" line in **Start here** again. If that is still true, S0 is the honest choice: buy NIFTYBEES and hold it, which needs no model at all.

**Market timing.** Since 3 August 2026, normal trading in F&O stocks, including all of the NIFTY 50, ends at 3:15 PM, followed by a closing auction [15]. Place orders between 9:20 and 10:30 AM. If a buy hasn't filled by 10:30, cancel it; the program tries again the next day. If a sell hasn't filled, re-price it and finish it that day.

**Kill switch.** Before every run, the program checks for a file named `STOP`. If it exists, nothing is sent. The order limits in Part 5 also apply.

**Tax.** Shares sold within 12 months are taxed at 20% plus cess. Longer holdings are taxed at 12.5% on gains above ₹1.25 lakh a year. Intraday and F&O profits are business income at your slab rate [16]. S1 sells often, so most of its gains are taxed at the higher short-term rate, while S0 can wait for the lower one. Confirm your own case with a chartered accountant.

---

## Part 9. Showing it to employers

- **Lead with the method:** "I built a Python research platform and a C++ execution engine for Indian equities, with point-in-time data, a locked holdout, multi-horizon online learning, tests for look-ahead leaks, and a browser simulator that is checked against the Python engine trade by trade." Say the C++ part only after Task 13.
- **Show the failures.** Publish `trials.csv`, `gates.json`, the five proposals and the holdout result, even if it lost. "I tested the popular ideas, and here is why I turned them off" is a stronger line than a lucky backtest.
- **Show the horizon comparison.** Which horizons carry signal in Indian large caps, and does learning beat frozen? That's a real research question with your own answer.
- **Show the parity test** between the Python, JavaScript and C++ engines. It caught a real mistake while this was being built: prices rounded to paise in the page changed which orders fitted.
- **Keep out of the public repository:** price data, tokens, account details, current rankings and signals.
- **Be ready to explain:** ridge and why λ is relative, survivorship bias, overlapping labels, how costs change the result, and what the deflated Sharpe ratio does.

**Later upgrades, one at a time:** gradient-boosted trees as a challenger on new unseen data, sector limits, then the US or Europe. A new market needs a calendar, a cost table, dated index membership and a data source. Check India's overseas remittance rules first.

---

## Part 10. Bot departments

Your idea matches how quant firms split the work: a trading desk that acts on signals, developers who own the engine, and researchers who look for better signals. The rule that keeps it safe: **bots propose, the engine judges, you decide.**

| Department | Who | Reads | Writes | May not | Starts |
|---|---|---|---|---|---|
| Trading desk | Grok bot or a Claude agent (`desk.md`), and the news reader (`why.md`) | `desk/<date>/`, `rankings/`, `signals/`, paper reports | `desk/<date>/why.md`: news with links, warnings, orders worth skipping | add a stock, raise a quantity, place an order, touch a broker app or website | Task 9 |
| Engine | Claude Code with `engine.md` | everything | `src/`, `tests/`, `ops/`, tests first | change gates, holdout dates, `gates.json` or past rows of `trials.csv` | now |
| Research | one or more researcher agents (`researcher.md`) | `REPORT.md`, `trials.csv`, papers | `research/proposals/`, shadow configs | edit `src/`, open the holdout, exceed the trial budget | Task 15 |
| You | | everything | approvals and real orders | | now |

**Why the research bots need limits.** A bot can try a hundred ideas a day. Test enough ideas on the same history and one will look brilliant by luck, which is exactly what the deflated Sharpe ratio and the locked holdout guard against. So research bots share a budget of 20 development trials a quarter, and an idea is promoted only after it beats the live model on data that didn't exist when it was proposed (Task 14).

**Why files, not chat.** Bots pass work to each other through files in this repository: proposals, briefs and reports. Every decision has a record, and Grok or Claude can fill any role.

**Grok bot can control your computer.** Never let it, or any bot, near your broker login, app or website. You place the orders.

**The scout, filter, bear and brief are plain code,** so they cost nothing to run and can't invent a number. Only the news reader needs a language model. The research bots come last, after at least one horizon has passed in Task 12. For job applications, the C++ engine is worth more than the bots. Bots can only judge ideas against a working engine and honest gates. Without them, research bots produce confident guesses.

**Keep some research for yourself.** Write at least one proposal a month. The bots should speed up your learning, not replace it.

**Cost.** Every bot run uses paid model time. Start with one news read a day, and add more only when a bot has proved useful.

---

## What only you can do

1. Open an Upstox account and generate an **Analytics Token** on its Developer Apps page (Task 2). Keep it in `.env` and never paste it into a chat.
2. Find NSE's official 2027 holiday circular (Task 3). **The program stops on 31 December 2026 without it.**
3. Make a free TradingView account and run the Pine script on NIFTYBEES (Task 4).
4. Approve each opening of the holdout (Tasks 5 and 12), and each promotion.

---

## What changed after version 5

On 22 December 2026, at the user's request:

| Change | Where |
|---|---|
| The week and month models learn from every trading day, as soon as its result is known | Part 5, P006 |
| How often S2 decides is a setting. Every day was tested, and lost badly | Part 5, P007 |
| Prices are complete up to yesterday: free history plus Upstox's newest days | Task 2, `quant data update` |
| `quant learned`, and `quant sim build --today` | `src/quant/README.md` |
| Virtual accounts that start at once and keep their settings: `quant paper start` and `quant paper show`. The user's own, `s2-lakh` and `hold-lakh`, started on 23 December 2026 with ₹1,00,000 each. They are not the Gate C accounts | `paper.py` |
| Volumes corrected for BSE, Trent and Tech Mahindra, which moved S2's result by about a point a year | `REPORT.md`, *Corrections* |
| On a Mac that syncs its Desktop with iCloud, the Python environment lives in `venv.nosync` | `README.md` |

## What changed from version 4

| Change | Where |
|---|---|
| The engine is written, so the tasks are about connecting, checking and improving it | Part 6 |
| The useful parts of the six Grok bots and Kronos are built and tested | Part 2 |
| Simulator of the past month | `SIMULATOR.md` |
| The locked test data ends on 31 October 2026, not 30 November, decided before any result was looked at | Part 4, rules 2 and 3 |
| S1's development result corrected from 8.6% to 5.8% a year, after cleaning false opening prices | Part 3 |
| Free prices first, Upstox second | Part 3, Task 2 |
| Real results on development data: no strategy beats holding NIFTYBEES | Start here, `research/REPORT.md` |

The fixes from the review of version 3 are all still in.

---

## Sources

Checked on 22 December 2026. Rates and rules change, so check them again before going live. Items 2 and 11 were confirmed from search listings only.

1. SEBI study of individual F&O traders, July 2025: https://www.sebi.gov.in/sebi_data/attachdocs/jul-2025/1751900271726.pdf
2. SEBI intraday study, FY23: https://www.business-standard.com/markets/news/7-in-10-intraday-traders-in-equity-cash-suffered-losses-in-fy23-sebi-study-124072400975_1.html
3. NSE Indices momentum whitepaper, 2026: https://www.niftyindices.com/docs/default-source/indices/nifty200-momentum-30/momentum-strategy-whitepaper_2026.pdf
4. Zerodha Python client: https://github.com/zerodha/pykiteconnect
5. Broker API fees compared, September 2026: https://cernoquant.com/blog/broker-api-charges-comparison
6. Upstox historical candle API: https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/
7. Dated index membership: https://github.com/marketcalls/india-index-pit-universe
8. NSE terms of use: https://www.nseindia.in/static/nse-terms-of-use
9. Zerodha charges, September 2026: https://www.indfolio.com/calculators/zerodha-brokerage-calculator
10. Upstox on price adjustment: https://community.upstox.com/t/does-upstox-historical-candle-data-v3-api-provides-adjusted-closing-prices/13082
11. Deflated Sharpe ratio, Bailey and López de Prado: https://papers.ssrn.com/abstract=2460551
12. Kite Connect FAQ: https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs
13. Zerodha on the April 2026 algo rules: https://inthemoneybyzerodha.substack.com/p/sebi-algo-trading-changes-april-2026
14. SEBI circular on retail algo trading, 4 February 2025: https://ftp.caalley.com/sebi25/1738665456458.pdf
15. Closing auction timings: https://finvezto.com/reports/new-stock-market-timings-cas-august-2026
16. Capital gains tax, FY 2026-27: https://univest.in/blogs/capital-gains-tax-on-shares-fy-2026-27-stcg-ltcg-stt
17. NIFTY 500 coverage, about 91.76% of NSE free-float market value as of 30 September 2025: https://www.nseindia.com/static/products-services/indices-nifty500-index
18. Pinned membership data, checked in this session (exactly 50 and 500 regular members every month in the NIFTY 50 and NIFTY 500 files, January 2015 to November 2026): https://github.com/marketcalls/india-index-pit-universe/tree/10bd1e25f93327b8b2d5f199ffcdc23bfe4c9b97
19. Free daily prices, updated about weekly. The repository has no licence, so keep the data private: https://github.com/BennyThadikaran/eod2_data
20. Upstox Analytics Token: https://upstox.com/developer/api-documentation/analytics-token/
21. Zerodha on STT for ETFs: https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/stt-etfs
22. Upstox staff on when daily candles appear: https://community.upstox.com/t/historical-data-api-missing-current-day-candle-after-market-close/14005
23. Upstox intraday candle API: https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data
24. Kronos, code (MIT licence) and paper: https://github.com/shiyu-coder/Kronos and https://arxiv.org/abs/2508.02739
25. TradingView Lightweight Charts, Apache 2.0 licence: https://github.com/tradingview/lightweight-charts
