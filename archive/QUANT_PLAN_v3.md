# NIFTY quant model: the idea and the build plan

Written 22 December 2026, version 3: Python first, C++ engine later, day/week/month/year rankings, NIFTY 50 first and then all of the NIFTY 500, and bot departments. Keep this file in `~/Desktop/Quant`, open Claude Code there, and paste the first prompt from Part 7.

- **Parts 1 to 3** are for you: the idea, what it can earn on your budget, and the choices made.
- **Parts 4 to 6** are for Claude Code: rules, design and tasks.
- **Part 7** has the prompts to paste. **Part 8** covers going live. **Part 9** covers showing it to employers. **Part 10** covers the bot departments.

---

## Part 1. Your idea, reframed

**In one line:** a program that studies years of Indian share prices and, every trading day, ranks stocks by how likely each is to beat the others **over the next day, week, month and year**. It starts with the NIFTY 50 while you learn, then grows to all of the NIFTY 500. Its buy and sell list can be acted on by you or by a helper bot.

It has four parts:

1. **The memory.** Clean daily prices from 2014 onward, plus a record of which companies were in the NIFTY 50 and NIFTY 500 on each date.
2. **The brain.** One small model per time horizon (day, week, month, year). Each learns from its own results as they come in. This is the online batch learning you asked for.
3. **The judge.** A backtester that replays history with real costs and tells you honestly which horizons beat simply buying the index. A horizon that fails is still shown, labelled **"failed: information only"**.
4. **The hands.** A daily ranking file to read, and a monthly order file to act on. A bot such as Grok or Claude can explain them. Sending orders automatically comes last. Later, separate bots run a trading desk, the engine and the research (Part 10).

The judge matters most. Nearly anyone can make a model that looks brilliant on old data. What is rare, and what employers look for, is proof that the result was not luck or a mistake.

**"Gets better over time" is a hypothesis, not a given.** A model that keeps learning can also learn noise. So the plan compares each learning model with a frozen copy.

---

## Part 2. Learning first, and how the money grows

The aim is learning how markets, data, models and honest testing work. Real money is the practice field.

**Profits are reinvested automatically.** Every order is sized from the account's current equity, so gains buy more shares next time and the account compounds. Money you add is recorded as a deposit (Task 14), so reports separate your own deposits from what the strategy earned.

**Costs decide what a small account can trade.** At Zerodha rates [9], one buy and later sell of ₹1,000 costs ₹17.56 (1.76%), mostly a flat ₹15.34 depository charge. With ₹10,000 split across 10 stocks, that cost would eat most of what the strategy could earn. So the program enforces one rule: **below ₹1,00,000 of equity, the order file trades only S1**, one ETF with a few trades a year. S2 runs as paper trading until the account reaches ₹1 lakh. The daily rankings are for learning at any size.

**Safety rules for real money:**

- About 91% of individual F&O traders lost money in FY25 [1], and about 7 in 10 intraday share traders in FY23 [2]. Avoid options and intraday trading.
- Use only money you could lose completely. Never use rent, fees or borrowed money.
- Whole years can be negative. NSE's own momentum index once fell about 68% from its peak [3].

---

## Part 3. The choices, and why

| Question | Choice | Why |
|---|---|---|
| Language | **Python 3.12+ now, C++20 engine in Task 16** | Python has ready tools for data and models (pandas, numpy, scikit-learn), so research moves fast. Ranking 500 stocks a day needs no extra speed. Rebuilding the trading engine in C++, with a test that it matches the Python one exactly, mirrors how quant firms split the work and gives you real C++ to show. |
| Which stocks? | **Stage 1: NIFTY 50. Stage 2: all of the NIFTY 500.** Both use the members on each past date. | The NIFTY 50 had 95 companies over the whole period, so data and debugging are quick while you learn. The NIFTY 500 covers about 92% of NSE's free-float market value [17]. The same code runs both, and one config setting switches between them. |
| Horizons | **Day, week, month, year, each with its own model** | Each horizon gets its own learning and its own honest test. |
| What trades real money? | **S1 below ₹1 lakh, S2 (monthly, 10 stocks) above it** | Costs on small positions, Part 2. |
| Long or short? | **Buy only, no borrowing, no F&O** | You can't lose more than you put in. |
| Model | **Online ridge regression** on 9 features, one per horizon | It updates exactly with each new batch, is hard to overfit, and explains every rank. Bigger models come later, if they earn it. |
| Price data | **Upstox historical API** | Free with an account, daily candles from January 2000 [5][6]. |
| Index membership | **`marketcalls/india-index-pit-universe`**, pinned to commit `10bd1e25f93327b8b2d5f199ffcdc23bfe4c9b97` | MIT licence. Month-end NIFTY 50, 100 and 500 lists from January 2015 to November 2026, with ISINs and the DVR and demerger lines flagged [7][18]. It is an unofficial reconstruction, so Task 3 checks it. |
| TradingView | **For learning and for checking the engine** | A Pine strategy tests one chart at a time. It can't rank 50 or 500 stocks. |

**Why "on each past date" matters.** If you test on today's list, you pick only companies that survived and grew. The backtest looks great and is false. This is called survivorship bias, the most common beginner mistake.

**Why not scrape NSE's website.** Its terms prohibit automated collection and use of its data for simulation [8]. Use a broker's API, and read that broker's data terms, which this plan did not review.

### Two strategies

**S1, the trend baseline.** Hold the NIFTY 50 ETF NIFTYBEES when its close is above its 200-day average, otherwise hold cash. It runs in both TradingView and Python, which proves the engine is right, and it's the real-money strategy below ₹1 lakh.

**S2, the stock model.** Each month-end, rank the universe with the 1-month model and hold the best 10.

### What trading costs

Zerodha delivery rates, checked September 2026 [9]. Brokerage is ₹0, but other charges apply.

| Buy and later sell | Charges | As a % |
|---|---|---|
| ₹1,000 position | ₹17.56 | 1.76% |
| ₹5,000 position | ₹26.46 | 0.53% |
| ₹10,000 position | ₹37.59 | 0.38% |
| ₹1,00,000 position | ₹237.82 | 0.24% |

---

## Part 4. Rules for Claude Code

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a Python package and CLI, `quant`, that syncs data, ranks the NIFTY 50 (stage 1) and later the NIFTY 500 (stage 2) daily on four horizons, backtests S1 and S2 honestly, learns as results arrive, and writes explainable ranking and order files. A C++ engine is added last.

**Architecture:** one package, `src/quant/`, with a thin CLI in `cli.py`. Backtest, paper and live modes share the same feature, model, portfolio and ledger code. Only the price source and the order destination differ. Task 16 adds a C++ ledger, `quant_engine`, that must match the Python ledger exactly. Tasks 17 and 18 add what the bot departments need.

**Tech stack:** Python 3.12+ with uv, pandas, numpy, pyarrow (Parquet), scipy, requests, matplotlib, pytest. Task 16 adds C++20, pybind11 and scikit-build-core.

**Spec:** Parts 2, 3 and 5 of this file.

### Global constraints

1. **No looking ahead.** A decision after the close on day T uses only data dated T or earlier. Orders fill at the open of the next trading day.
2. **The holdout is locked.** Development data ends on 2021-12-31. Data from 2022-01-01 to 2026-11-30 is opened once, in Task 11. Code must refuse to backtest or score past 2021-12-31 without `--open-holdout`, and log each use to `research/holdout_log.csv`.
3. **Every experiment is logged** in `research/trials.csv`: time, git commit, horizon, config hash, metric name, value. Never delete rows.
4. **At most 9 configurations per horizon per universe** (Tasks 10 and 15), plus the research budget in Task 17. Do not add more to rescue a bad result.
5. **No live order code until Gate C passes.** Tasks 1 to 14 must contain no call to a broker's order endpoint.
6. **Secrets** come from environment variables (`UPSTOX_TOKEN`). `.env`, `data/`, `state/`, `signals/` and `rankings/` are in `.gitignore`. Never print a token.
7. **Never invent market data.** If a download fails, stop and say so. Made-up prices belong only in `tests/fixtures/`.
8. **Report honestly.** If a gate fails, write that down. Do not change the gate.
9. Dates are `datetime.date`, written as ISO `YYYY-MM-DD`, in Asia/Kolkata. Money is INR as `float`, compared in tests with `pytest.approx(abs=0.01)`.
10. Stocks are keyed by **ISIN** inside the program. Symbols are for display only, because symbols change.
11. New dependencies beyond the tech stack need the user's approval.
12. **No bot gets broker credentials, or control of a broker app or website.** Bots read and write files in this repository only.

### Review focus

The failures most likely to cost money. Each has a named test.

| Failure | Expected behaviour | Test in |
|---|---|---|
| A split or bonus looks like a crash | Any unexplained one-day move above 25% is quarantined and reported | Task 3 |
| A held stock leaves the index or stops trading | Sold at the next available open, or at its last close if there is none, and flagged | Task 7 |
| A share costs more than its slot | Skip it and buy the next rank | Task 7 |
| Data is stale when rankings or orders run | Refuse to write, exit code 2 | Tasks 12, 13 |
| A daily job runs twice | Same files, and no model learns the same batch twice | Task 12 |
| Equity below ₹1,00,000 | Orders are for S1 only, with a warning | Task 13 |
| A research bot tries many ideas on the same history | Every trial is logged and counted, a budget limits them, and nothing is promoted without shadow results on data after its registration | Task 17 |

### Folder layout

```
pyproject.toml  CLAUDE.md  README.md  .gitignore
config/default.toml                 all parameters
src/quant/
    config.py   calendar.py  store.py   upstox.py   universe.py  quality.py
    costs.py    features.py  labels.py  model.py    portfolio.py ledger.py
    backtest.py metrics.py   research.py rankings.py signal.py   paper.py
    cli.py
tests/  tests/fixtures/
vendor/pit-universe/                pinned membership files and their LICENSE
pine/s1_trend.pine
research/trials.csv  research/holdout_log.csv  research/gates.json  research/REPORT.md
research/proposals/                 ideas from you and the research bots (Task 17)
.claude/agents/  ops/               bot roles and the daily job (Task 18)
cpp/                                Task 16 only
data/  state/  rankings/  signals/  desk/  not committed
```

---

## Part 5. Design details

**Trading calendar.** Trading days are the dates on which NIFTYBEES has a bar. A week-end is the last trading day of an ISO week. A month-end is the last trading day of a calendar month.

**Universe.** Config `universe` is `"NIFTY50"` (stage 1) or `"NIFTY500"` (stage 2). At each month-end T, take that index's snapshot rows whose date falls in T's calendar month (the latest one if there are two), drop rows with `is_extra = True`, and keep stocks with at least 253 closes up to T. That list is used for every trading day of the following month. A stock with no bar on a given day is left out of that day's ranking.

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

Indices count trading days for that stock. On each day, every feature is rank-scaled across that day's universe to −0.5 to +0.5: `(average rank − 1) / (n − 1) − 0.5`, with ties sharing their average rank and a single stock getting 0.

**Horizons.** Each horizon has its own learning model. Its *step dates* are when it learns, and its label runs from the next open to a later step date:

| Key | Step dates | Label end E for decision day T | Batches a year | Scoring starts after |
|---|---|---|---|---|
| `1d` | every trading day | the next trading day | 252 | 250 batches |
| `1w` | week-ends | the next week-end | 52 | 104 batches |
| `1m` | month-ends | the next month-end | 12 | 24 batches |
| `1y` | month-ends | the month-end 12 months later | 12 | 24 batches |

**Label.** `y(T) = close(E) / open(first trading day after T) − 1`, minus its average across that day's universe. If a stock has no bar at E, use its last close before E and flag it. A label is known only at the close of E.

**Learning.** At each step date t, a horizon's model first adds, in date order, every batch whose label end E ≤ t that it hasn't learned yet. It then scores t. For each batch `X, y`:

```
A = d * A + XᵀX          b = d * b + Xᵀy
λ = λ_rel * trace(A) / k          (k = 9 features)
w = (A + λI)⁻¹ b
d = 0.5 ^ (1 / (half_life_years * batches_per_year))      d = 1 when the half-life is infinite
```

This gives the same weights as refitting on all past batches with older ones counting less. Only `A` and `b` are saved. Making λ relative to `trace(A)` lets one grid work for every horizon. On days that aren't step dates, a horizon scores with its latest weights. **Every horizon ranks every trading day.**

**Portfolio (S2).** Hold 10 stocks at equal weight. Keep a holding while its 1m rank is 20 or better, otherwise replace it with the best-ranked stock not held. Buy whole shares. When NIFTYBEES closes below its 200-day average on T, invest 50% instead of 100%.

**Fills.** Buys at open × 1.001, sells at open × 0.999, plus all charges. The 0.1% is an assumption, to be replaced with measured slippage from live trading.

**Safety limits.** At a 15% fall from the account's peak, halve the invested share. At 25%, stop buying until the user reviews. These are design choices, not proven optimal numbers. The backtest reports results with and without them.

**Small account.** `s2_min_equity = 100000`. Below it, the order file is for S1 only.

**Compounding and deposits.** Orders are sized from current equity, so profits are reinvested. Deposits and withdrawals are recorded separately, and returns are time-weighted, so added money never looks like profit.

---

## Part 6. Build tasks

For every task: write the tests first, run them and watch them fail, implement, run them and watch them pass, then commit. Test command: `uv run pytest -q`. Each task names its files and the interfaces later tasks rely on.

### Task 1. Project skeleton, config and calendar

**Files:** `pyproject.toml`, `CLAUDE.md`, `README.md`, `.gitignore`, `config/default.toml`, `src/quant/config.py`, `src/quant/calendar.py`, `src/quant/cli.py`, `tests/test_config.py`, `tests/test_calendar.py`

**Produces:**
```python
@dataclass(frozen=True)
class Config:            # every parameter named in Part 5, read with tomllib
    @staticmethod
    def load(path: Path) -> "Config": ...
    def hash(self) -> str: ...              # sha256 of canonical JSON
def parse_date(iso: str) -> date            # raises ValueError
def week_ends(days: Sequence[date]) -> list[date]
def month_ends(days: Sequence[date]) -> list[date]
```

- [ ] Test: `parse_date("2026-02-30")` raises `ValueError`, and `parse_date("2026-12-22").isoformat() == "2026-12-22"`.
- [ ] Test: changing any one config value changes `hash()`.
- [ ] Test: for trading days 2026-01-29 (Thu), 2026-01-30 (Fri), 2026-02-02 (Mon), `month_ends` is `[2026-01-30, 2026-02-02]` and `week_ends` is `[2026-01-30, 2026-02-02]`.
- [ ] Copy "Global constraints" into `CLAUDE.md`. `uv run quant --help` runs. Commit.

### Task 2. Price store and Upstox download

**Files:** `store.py`, `upstox.py`, `tests/test_store.py`, `tests/test_upstox.py`, `tests/fixtures/upstox_candles.json`

**Produces:**
```python
class Store:                                # one Parquet file per ISIN under data/bars/
    def __init__(self, root: Path): ...
    def upsert(self, isin: str, bars: pd.DataFrame) -> None   # columns: date, open, high, low, close, volume
    def bars(self, isin: str, start: date, end: date) -> pd.DataFrame
    def panel(self, isins: Sequence[str], start: date, end: date, field: str) -> pd.DataFrame  # dates × ISINs
def parse_candles(payload: dict) -> pd.DataFrame          # sorted ascending by date
def trading_days(store: Store, start: date, end: date) -> list[date]   # in calendar.py, from NIFTYBEES
```

Endpoint: `GET https://api.upstox.com/v3/historical-candle/{instrument_key}/days/1/{to}/{from}`, Bearer token from `UPSTOX_TOKEN`. Each request covers at most 10 years. Limits are 50 a second, 500 a minute and 2,000 per 30 minutes [6]. Keys look like `NSE_EQ|<ISIN>` and must be URL-encoded. Look up NIFTYBEES's key in Upstox's instrument file.

- [ ] Test: the fixture parses to the right number of bars, ascending.
- [ ] Test: upserting the same bars twice leaves one row per date.
- [ ] Test: an error response raises with the API's message and never returns an empty frame.
- [ ] Implement `quant data sync`: every ISIN ever in the configured index's snapshots (95 for NIFTY 50, about 1,091 for NIFTY 500) plus NIFTYBEES, from 2014-01-01, at most 1 request a second, resumable. Commit.

### Task 3. Universe and data checks

**Files:** `universe.py`, `quality.py`, `vendor/pit-universe/` (`broad/snapshots/NIFTY50.csv`, `NIFTY100.csv` and `NIFTY500.csv`, `LICENSE`, `COMMIT` containing the pinned SHA), tests

**Produces:**
```python
class Universe:
    def __init__(self, snapshot_csv: Path): ...
    def members(self, t: date) -> list[str]           # ISINs, extras dropped; ValueError before 2015-01
    def symbol(self, isin: str) -> str
def eligible(store: Store, isins: Sequence[str], t: date) -> list[str]   # at least 253 closes up to t
@dataclass(frozen=True)
class QualityIssue: isin: str; day: date; kind: str; value: float
def check(isin: str, bars: pd.DataFrame) -> list[QualityIssue]
```

- [ ] Test: for every month from 2015-01 to 2026-11, `members()` returns exactly 50 ISINs from the NIFTY 50 file and exactly 500 from the NIFTY 500 file. The NIFTY 50 file has 95 distinct regular ISINs in all.
- [ ] Test: the 2021-12 snapshot has 501 rows; the extra one is TATAMTRDVR (`IN9155A01020`) and is not in `members(date(2021,12,31))`.
- [ ] Test: `members(date(2015,1,30))` uses the snapshot dated 2015-01-31, and `members(date(2014,12,31))` raises.
- [ ] Test: any row without an ISIN must be an extra; a regular row without one raises.
- [ ] Test: `eligible` drops a stock with 252 closes up to t and keeps one with 253.
- [ ] Test: closes of 100 then 50 give one `jump` issue. High below low, or a price ≤ 0, gives `bad_bar`.
- [ ] Implement `quant data verify`. It prints coverage, the share of member-months with prices, for the configured universe. **Stop and ask the user if coverage is below 98% for the NIFTY 50, or, in stage 2, below 98% for NIFTY 100 members or 95% for NIFTY 500 members**, listing the missing names, because missing failed companies bring survivorship bias back.
- [ ] Check whether Upstox prices are adjusted for splits, bonuses and dividends, using three known past events. Upstox staff have confirmed adjustment for a bonus issue but not for dividends [10]. Record the answer in `REPORT.md`. Commit.

### Task 4. Costs

**Files:** `costs.py`, `tests/test_costs.py`

**Produces:** `class Side(Enum): BUY, SELL` and `def delivery_charges(side: Side, value: float, cfg: Config) -> float` for one order, one stock, one day.

Rates go in config with the date they were checked: STT 0.1% on both sides, NSE transaction 0.00307%, SEBI ₹10 per crore, stamp duty 0.015% on buys, GST 18% on transaction and SEBI fees, and depository charge ₹15.34 per stock per sell day [9].

- [ ] Test: a buy plus a sell costs ₹17.56 for ₹1,000, ₹26.46 for ₹5,000, ₹37.59 for ₹10,000 and ₹237.82 for ₹1,00,000.
- [ ] Commit.

### Task 5. Features and labels

**Files:** `features.py`, `labels.py`, tests

**Produces:**
```python
FEATURES = ("mom_12_1","mom_6_1","rev_21","rev_5","rev_1","vol_126","high_52w","turnover_chg","liq_126")
HORIZONS = ("1d","1w","1m","1y")
def rank_scale(x: pd.Series) -> pd.Series
def features(store: Store, isins: Sequence[str], t: date) -> pd.DataFrame          # index ISIN, columns FEATURES, rank-scaled
def step_dates(horizon: str, days: Sequence[date]) -> list[date]
def label_end(horizon: str, t: date, days: Sequence[date]) -> date
def labels(store: Store, isins: Sequence[str], t: date, horizon: str, days: Sequence[date]) -> pd.Series  # demeaned
```

- [ ] Test: `rank_scale([3,1,2])` is `[0.5,-0.5,0]`, `rank_scale([1,1])` is `[0,0]`, and one value gives `[0]`.
- [ ] **Look-ahead test:** compute `features` on T, replace every bar after T with random values, compute again. The results must be identical.
- [ ] Test: `label_end("1y", 2019-01-31, ...)` is the last trading day of January 2020, and `label_end("1d", T)` is the next trading day.
- [ ] Test: on a two-stock fixture the labels are equal and opposite, and use `open(T+1)`, never `close(T)`.
- [ ] Commit.

### Task 6. The learning model

**Files:** `model.py`, `tests/test_model.py`

**Produces:**
```python
class OnlineRidge:
    def __init__(self, k: int, lambda_rel: float, decay: float): ...
    def update(self, X: np.ndarray, y: np.ndarray, batch_date: date) -> None   # ignores a batch_date already learned
    def weights(self) -> np.ndarray
    def last_batch(self) -> date | None
    def to_json(self) -> str
    @staticmethod
    def from_json(s: str) -> "OnlineRidge"
def decay_for(half_life_years: float, batches_per_year: int) -> float
```

- [ ] Test: one feature, `lambda_rel=1`, `decay=0.5`. After X=[1,2], y=[2,4] the weight is 1.0. After a second batch X=[1], y=[1] it is 0.857142857 (within 1e-9).
- [ ] Test: updating batch by batch equals one weighted fit on all batches, within 1e-9.
- [ ] Test: save, load and update gives the same weights as never saving.
- [ ] Test: updating twice with the same `batch_date` changes nothing.
- [ ] Commit.

### Task 7. Portfolio, ledger and backtest

**Files:** `portfolio.py`, `ledger.py`, `backtest.py`, tests

**Produces:**
```python
@dataclass(frozen=True)
class Target: isin: str; qty: int
@dataclass(frozen=True)
class Fill: isin: str; day: date; qty: int; price: float; charges: float; flag: str = ""   # qty < 0 is a sell
def build_targets(ranked: Sequence[tuple[str, float]], holdings: dict[str, int], prices: dict[str, float],
                  equity: float, exposure: float, cfg: Config) -> list[Target]
class Ledger:                          # Task 16 mirrors this class in C++
    def __init__(self, cash: float, cfg: Config): ...
    def rebalance(self, day: date, targets: dict[str, int], opens: dict[str, float]) -> list[Fill]
    def mark(self, closes: dict[str, float]) -> float           # returns equity
    def holdings(self) -> dict[str, int]
    def cash(self) -> float
Strategy = Callable[[date, dict[str, int], float], list[Target]]
@dataclass
class Result: equity: pd.Series; fills: list[Fill]
def run(store: Store, decision_days: Sequence[date], strategy: Strategy, cash: float, cfg: Config) -> Result
```

- [ ] Test: a holding at rank 20 is kept, one at rank 21 is sold.
- [ ] Test: a share priced above its slot is skipped, and the next rank is bought.
- [ ] Test: on a two-stock fixture, a buy fills at the next day's open × 1.001, never at the decision day's close.
- [ ] Test: cash never goes below zero. Buys are cut to fit after charges.
- [ ] Test: a held stock whose data ends is sold at its last close, with `flag="data_ended"`.
- [ ] Test: on every date, equity equals cash plus holdings at close, within 0.01.
- [ ] Commit.

### Task 8. S1, and Gate A

**Files:** S1 in `portfolio.py`, `pine/s1_trend.pine`, tests

- [ ] Implement S1 as a `Strategy` that decides daily and invests 95% of equity in NIFTYBEES.
- [ ] Save the Pine script below. The user runs it on `NSE:NIFTYBEES`, daily chart, and compares trades.
- [ ] Commit.

```pine
//@version=6
strategy("S1 NIFTY trend", overlay=true, initial_capital=100000,
     default_qty_type=strategy.percent_of_equity, default_qty_value=95,
     commission_type=strategy.commission.percent, commission_value=0.12)
len    = input.int(200, "Average length")
from   = input.time(timestamp("2015-01-01"), "Start")
upto   = input.time(timestamp("2021-12-31"), "End")
avg    = ta.sma(close, len)
active = time >= from and time <= upto
plot(avg)
if active and close > avg and strategy.position_size == 0
    strategy.entry("Long", strategy.long)
if strategy.position_size > 0 and (close < avg or not active)
    strategy.close("Long")
```

> **Gate A.** At least 10 consecutive S1 trades match TradingView on entry and exit dates, with prices within 0.2% before slippage. Explain every mismatch; dividend adjustment is a likely cause. Do not continue until this passes.

### Task 9. Metrics

**Files:** `metrics.py`, `tests/test_metrics.py`

**Produces:** `cagr`, `ann_vol`, `sharpe`, `max_drawdown`, `turnover`, and
```python
def rank_ic(scores: pd.Series, labels: pd.Series) -> float        # Spearman correlation
def ic_tstat(ics: Sequence[float]) -> float                        # mean / std * sqrt(n)
def deflated_sharpe(sr: float, sr_var: float, n_trials: int, n_obs: int, skew: float, kurtosis: float) -> float
```

The deflated Sharpe ratio is the probability that a result is real after allowing for how many variants were tried [11]. With `sr` per period and γ = 0.5772:

```
SR0 = sqrt(V) * ((1-γ) * Φ⁻¹(1 - 1/N) + γ * Φ⁻¹(1 - 1/(N*e)))      SR0 = 0 when N = 1
DSR = Φ( (SR - SR0) * sqrt(T-1) / sqrt(1 - skew*SR + (kurtosis-1)/4 * SR²) )
```

- [ ] Test: equity of 100, 120, 90, 130 has a maximum drawdown of 25%.
- [ ] Test: `deflated_sharpe(0.2, 0, 1, 61, 0, 3)` is 0.9375 within 0.0005.
- [ ] Test: `rank_ic` of identical orderings is 1, and of reversed orderings is −1.
- [ ] Commit.

### Task 10. Research on development data only

**Files:** `research.py`, tests

**Produces:**
```python
def walk_forward(store: Store, universe: Universe, horizon: str, half_life_years: float, lambda_rel: float,
                 start: date, end: date, cfg: Config) -> pd.DataFrame    # per step date: scores, labels, rank IC
```

- [ ] Test: in `walk_forward`, no batch is learned before its label end (log each update and assert `E <= t`).
- [ ] Test: frozen mode (stop learning after a given date) gives constant weights after that date.
- [ ] With `universe = "NIFTY50"`, for each horizon, run the 9 configurations: half-life of 2, 5 or infinite years, with `lambda_rel` of 0.01, 0.1 or 1, from 2015-01 to 2021-12. Log every run in `trials.csv`.
- [ ] Choose per horizon. For `1m`: best development Sharpe of S2 after costs. For `1d` and `1w`: best `ic_tstat` over non-overlapping step dates. For `1y`: best mean rank IC, noting that its samples overlap. Prefer a neighbour if the winner is an isolated spike.
- [ ] Write the choices in `REPORT.md`. Commit and tag `frozen-v1`.

### Task 11. Open the holdout once, and Gate B

- [ ] Run the frozen configurations from 2022-01 to 2026-11. Models keep learning, but no setting changes.
- [ ] For S2, compare after costs with: the index's total return (NIFTY 50 TRI in stage 1), all universe stocks at equal weight, a plain top 10 by `mom_12_1` under the same rules, and **the same model with learning frozen at the end of 2021**.
- [ ] For `1d` and `1w`, also backtest a top-10 portfolio rebalanced at that horizon's step dates, after costs, against the equal-weight universe.
- [ ] Write `research/REPORT.md` (every number, yearly returns, equity charts) and `research/gates.json` (each horizon's status).

The user downloads the index's total return series from niftyindices.com by hand.

> **Gate B for S2 and the `1m` horizon.** All must hold on the holdout:
> 1. S2 beats the index's total return and the plain momentum portfolio, after costs.
> 2. It still beats the index's total return when all costs are doubled.
> 3. Its maximum drawdown is no more than 5 percentage points worse than the index's.
> 4. Its deflated Sharpe is at least 0.90, counting every trial logged for that horizon, in both universes.
>
> **Other horizons.** `1d` and `1w` are `"passed"` only if holdout mean rank IC > 0 with `ic_tstat` ≥ 2 on non-overlapping step dates, **and** their top-10 portfolio beats the equal-weight universe after costs. `1y` can be at most `"weak evidence"` (mean IC > 0), because the holdout has only about 4 independent years. Anything else is `"failed: information only"`.
>
> **If S2 fails, it never trades real money.** That's a normal outcome, and the project is still worth showing. A new idea needs new unseen data, which means paper trading it from that day on.

These thresholds are this plan's judgement. Even a pass is not proof, since the holdout has only 59 months.

### Task 12. Daily rankings: day, week, month, year

**Files:** `rankings.py`, tests

**Produces:** `quant rank --date T`, run after 6 PM on each trading day. It brings each horizon's model in `state/models/<horizon>.json` up to date, then writes:

- `rankings/T.csv`, sorted by `rank_1m`: `symbol, isin, close, rank_1d, rank_1w, rank_1m, rank_1y, score_1d, score_1w, score_1m, score_1y`
- `rankings/T.json`:

```json
{
  "schema": 1, "data_date": "YYYY-MM-DD", "model": "frozen-v1",
  "horizons": {"1d": {"status": "failed: information only", "weights_as_of": "YYYY-MM-DD"},
               "1m": {"status": "passed", "weights_as_of": "YYYY-MM-DD"}},
  "stocks": [{"symbol": "EXAMPLE", "isin": "INE000A00000",
              "ranks": {"1d": 12, "1w": 40, "1m": 3, "1y": 77},
              "why": {"1m": {"mom_12_1": 0.012, "vol_126": -0.004}}}],
  "warnings": []
}
```

`why` is each feature's value times its weight, so it adds up exactly to the score. `status` comes from `research/gates.json`, or is `"untested"` before Task 11.

- [ ] Test: each `rank_*` column is a permutation of 1..N.
- [ ] Test: each horizon's `why` sums to its score within 1e-9.
- [ ] Test: data older than the latest trading day gives exit code 2 and no files.
- [ ] Test: running twice gives byte-identical files, and each model's `last_batch` is unchanged by the second run.
- [ ] Test: changing bars dated after T doesn't change the files for T.
- [ ] Commit.

### Task 13. Order file

**Files:** `signal.py`, tests

**Produces:** `quant signal --date T --equity X`, run on month-ends for S2 and daily for S1. It writes `signals/T.json`:

```json
{
  "schema": 1, "data_date": "YYYY-MM-DD", "valid_until": "YYYY-MM-DD",
  "strategy": "S1", "model": "frozen-v1", "exposure": 1.0,
  "orders": [{"symbol": "NIFTYBEES", "side": "BUY", "qty": 30, "reference_close": 280.0,
              "limit": 281.4, "rank": null, "why": null}],
  "warnings": ["Equity ₹10,000 is below ₹1,00,000: S2 is paper only, trading S1."]
}
```

Limit price is reference close × 1.005 for buys and × 0.995 for sells.

- [ ] Test: equity below `s2_min_equity` gives `"strategy": "S1"` and the warning. Equity at or above it gives S2 orders, if Gate B passed.
- [ ] Test: S2 orders are refused, with a warning, when `gates.json` says S2 failed.
- [ ] Test: stale data gives exit code 2 and no file. Running twice gives byte-identical files.
- [ ] Commit.

### Task 14. Paper trading, and Gate C

**Files:** `paper.py`, tests

- [ ] `quant paper step` applies the latest order file to a pretend account at real opening prices, at most once a day. Run S1 and S2 paper accounts side by side, whatever your real equity is.
- [ ] `quant report` compares paper results with a backtest over the same dates.
- [ ] `quant paper deposit --amount X --date T` (and `withdraw`) records money moving in or out. Test: a ₹2,000 deposit raises equity by ₹2,000 and leaves the time-weighted return unchanged.
- [ ] Test: replaying a past period day by day gives the same equity as the backtest, within 0.01. Commit.

> **Gate C.** Three monthly rebalances with no missed run, no manual fix, and paper equity within 0.5% of the backtest.
> Three months can show that the system works. They are far too short to show that the strategy makes money.

### Task 15. Stage 2: the NIFTY 500

Start only after Gate C passes on the NIFTY 50.

- [ ] Set `universe = "NIFTY500"`, run `quant data sync` and `quant data verify`, and meet the stage 2 coverage rule in Task 3.
- [ ] Rerun Task 10 on development data, with the same 9 configurations per horizon logged as new trials.
- [ ] Open the NIFTY 500 holdout once, and run Gate B against NIFTY 500 total return. The deflated Sharpe counts the NIFTY 50 trials too, because what you learned there shaped these choices.
- [ ] Test whether S2 still meets Gate B condition 2 with 0.3% slippage instead of 0.1% for stocks outside the NIFTY 100, since smaller companies cost more to trade. Record the answer.
- [ ] Paper trade the NIFTY 500 version through three monthly rebalances (Gate C) before it replaces the NIFTY 50 version. Commit.

### Task 16. The C++ engine

**Files:** `cpp/pyproject.toml` (scikit-build-core, pybind11), `cpp/CMakeLists.txt`, `cpp/include/engine.hpp`, `cpp/src/engine.cpp`, `cpp/src/bindings.cpp`, `tests/test_cpp_parity.py`. Modify: `backtest.py`.

**Produces:** a module `quant_engine` with `Ledger` and `delivery_charges` matching the Python interfaces in Tasks 4 and 7 (dates passed as ISO strings), and `run(..., engine: Literal["python", "cpp"] = "python")` in `backtest.py`.

- [ ] Test: `quant_engine.delivery_charges` gives the four Task 4 values.
- [ ] Test: the full development S1 and S2 backtests give identical fills and equity within 0.01 with both engines.
- [ ] Print the time per backtest for each engine in `REPORT.md`, even if C++ is barely faster. Speed isn't the point; matching exactly is.
- [ ] Commit.

### Task 17. Proposals and shadow models

**Files:** `shadow.py`, `research/proposals/TEMPLATE.md`, tests

**Produces:** `quant shadow add <proposal-id> --config <file>` registers a candidate model with today's date. `quant rank` also scores every active shadow into `state/shadows/<id>/`. `quant shadow report` compares each shadow with the live model, using only dates after its registration.

The proposal template asks for: the idea in one sentence, why it might work (with a source), the exact feature or setting change, how many development trials it will use, and what result would kill it.

- [ ] Test: `shadow report` uses no date before the shadow's registration date.
- [ ] Test: `quant research` refuses a run once the quarter's budget of 20 development trials, across all proposals, is used up, and logs the refusal.
- [ ] Test: a shadow never writes to `signals/` and never changes live model state.
- [ ] Commit.

**Promotion rule.** A shadow replaces a live model only when it has run for at least 6 months, beats the live model on mean rank IC (and, for `1m`, on S2 paper return after costs), and you approve it. Each promotion is a new tag (`frozen-v2` and so on) recorded in `REPORT.md`.

### Task 18. Bot roles and the daily job

**Files:** `.claude/agents/desk.md`, `.claude/agents/engine.md`, `.claude/agents/researcher.md`, `desk/BRIEF_TEMPLATE.md`, `ops/daily.sh`, `ops/com.quant.daily.plist`, tests

- [ ] Write the three role files from Part 10, each listing its allowed tools and the folders it may write to.
- [ ] `ops/daily.sh` runs `quant data sync`, `quant rank` and `quant paper step`, stopping at the first failure. The launchd file runs it at 6:30 PM IST on weekdays. It never sends orders.
- [ ] Test: with a `STOP` file present, `daily.sh` exits without running anything.
- [ ] Commit.

---

## Part 7. Prompts for Claude Code

**To start:**

> Read QUANT_PLAN.md fully. Follow Part 4 as strict rules. Do Task 1 only: write the tests first, show them failing, then implement. When they pass, commit and explain in simple words what you built and why. I am learning Python and C++, so point out one concept worth studying. Stop there.

**For each later task:**

> Do Task N from QUANT_PLAN.md, tests first. Do not start the next task. Stop and ask me if the plan and reality disagree.

**After Tasks 5, 7, 10 and 12:**

> Review this code only for looking ahead and survivorship bias. Try to break it: write a test that would catch a leak, and tell me what you found even if it is nothing.

**For the helper bot (Grok, Claude or any other), with the ranking or order file attached:**

> Explain this file in simple words. Tell me which horizons have status "passed" and which are information only. You may warn me about news, results dates or anything unusual, and you may suggest skipping an order. You must not add a stock, raise a quantity, or place an order. If `valid_until` has passed, tell me to ignore the file.

A chat bot can be confidently wrong, so it may only make the plan more careful, never bolder.

---

## Part 8. Going live, only after Gates A, B and C

1. **By hand first.** Read the order file and place the orders yourself in your broker's app. You need no order API and no static IP. **Below ₹1 lakh that means S1 only**, which is a few NIFTYBEES trades a year. Record your fill price against the reference price each time.
2. **Then semi-automatic.** The program prepares the orders and you type a confirmation. Zerodha's Personal API is free and can place orders, and its official Python client is `pykiteconnect` [4]. It has no market data [12], so prices still come from Upstox.
3. **Fully automatic last,** and only if it saves you something. For a few orders a month, it may not.

**When you use an order API**

- A static IP registered with the broker is required, at roughly ₹1,500 a year [13].
- Below 10 orders a second you don't need to register the strategy with the exchange.
- Plain market orders aren't allowed through the API. Use limit orders [13].
- Zerodha's access token expires each morning, so a fresh login is needed on trading days [12].
- A self-built algorithm may be used for yourself, your spouse, and dependent children and parents, not for others [14].
- **Do not sell or share signals or rankings** without advice. A provider of black-box algorithms must register as a SEBI Research Analyst [14].

**Market timing.** Since 3 August 2026, normal trading in F&O stocks, including all of the NIFTY 50, ends at 3:15 PM, followed by a closing auction [15]. Place orders between 9:20 and 10:30 AM.

**Kill switch.** Before every run, the program checks for a file named `STOP`. If it exists, nothing is sent. Also reject any order above 15% of equity, or any day with more than 25 orders.

**Tax.** Shares sold within 12 months are taxed at 20% plus cess. Longer holdings are taxed at 12.5% on gains above ₹1.25 lakh a year. Intraday and F&O profits are business income at your slab rate [16]. Confirm your own case with a chartered accountant.

---

## Part 9. Showing it to employers

- **Lead with the method:** "I built a Python research platform and a C++ execution engine for Indian equities, with point-in-time data, a locked holdout, multi-horizon online learning, tests for look-ahead leaks, and AI research agents held to a trial budget."
- **Show the failures.** Publish `trials.csv`, `gates.json` and the holdout result, even if it lost.
- **Show the horizon comparison.** Which horizons carry signal in Indian large caps, and does learning beat frozen? That's a real research question with your own answer.
- **Show the parity test** between the Python and C++ engines.
- **Keep out of the public repository:** price data, tokens, account details, current rankings and signals.
- **Be ready to explain:** ridge and why λ is relative, survivorship bias, overlapping labels, how costs change the result, and what the deflated Sharpe ratio does.

**Later upgrades, one at a time:** gradient-boosted trees as a challenger on new unseen data, sector limits, then the US or Europe. A new market needs a calendar, a cost table, dated index membership and a data source. Check India's overseas remittance rules first.

---

## Part 10. Bot departments

Your idea matches how quant firms split the work: a trading desk that acts on signals, developers who own the engine, and researchers who look for better signals. The rule that keeps it safe: **bots propose, the engine judges, you decide.**

| Department | Who | Reads | Writes | May not | Starts |
|---|---|---|---|---|---|
| Trading desk | Grok bot or a Claude agent (`desk.md`) | `rankings/`, `signals/`, paper reports | `desk/briefs/T.md`: what the files say, warnings, orders worth skipping | add a stock, raise a quantity, place an order, touch a broker app or website | after Task 12 |
| Engine | Claude Code with `engine.md` | everything | `src/`, `tests/`, `ops/`, tests first | change gates, holdout dates, `gates.json` or past rows of `trials.csv` | after Gate C, for daily runs and fixes |
| Research | one or more researcher agents (`researcher.md`) | `REPORT.md`, `trials.csv`, papers | `research/proposals/`, shadow configs | edit `src/`, open the holdout, exceed the trial budget | after Task 17 |
| You | | everything | approvals and real orders | | now |

**Why the research bots need limits.** A bot can try a hundred ideas a day. Test enough ideas on the same history and one will look brilliant by luck, which is exactly what the deflated Sharpe ratio and the locked holdout guard against. So research bots share a budget of 20 development trials a quarter, and an idea is promoted only after it beats the live model on data that didn't exist when it was proposed (Task 17).

**Why files, not chat.** Bots pass work to each other through files in this repository: proposals, briefs and reports. Every decision has a record, and Grok or Claude can fill any role.

**Grok bot can control your computer.** Never let it, or any bot, near your broker login, app or website. You place the orders.

**Build the engine before the bots.** Bots can only judge ideas against a working engine and honest gates. Without them, research bots produce confident guesses.

**Keep some research for yourself.** Write at least one proposal a month. The bots should speed up your learning, not replace it.

**Cost.** Every bot run uses paid model time. Start with one desk brief a day and one research run a week, and add more only when a bot has proved useful.

---

## Your next steps

1. Open an Upstox account and create an API app for data.
2. Make a free TradingView account and run the S1 Pine script on NIFTYBEES.
3. Install uv: `brew install uv`. Python 3.13 is already installed. CMake isn't needed until Task 16, where the build fetches it.
4. `cd ~/Desktop/Quant && claude`, then paste the first prompt from Part 7. Stay on the NIFTY 50 until Gate C passes.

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
