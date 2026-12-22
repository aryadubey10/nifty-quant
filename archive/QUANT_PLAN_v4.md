# NIFTY quant model: the idea and the build plan

Written 22 December 2026, version 4: version 3 with every fix from the review, and day rankings built only from complete past days. The last page lists what changed. Keep this file in `~/Desktop/Quant`, open Claude Code there, and paste the first prompt from Part 7.

- **Parts 1 to 3** are for you: the idea, what it can earn on your budget, and the choices made.
- **Parts 4 to 6** are for Claude Code: rules, design and tasks.
- **Part 7** has the prompts to paste. **Part 8** covers going live. **Part 9** covers showing it to employers. **Part 10** covers the bot departments.

---

## Part 1. Your idea, reframed

**In one line:** a program that studies years of Indian share prices and, every trading day, ranks stocks by how much each is expected to beat or trail the others **over the next day, week, month and year**. It starts with the NIFTY 50 while you learn, then grows to all of the NIFTY 500. Its buy and sell list can be acted on by you or by a helper bot.

It has four parts:

1. **The memory.** Clean daily prices from 2014 onward, plus a record of which companies were in the NIFTY 50 and NIFTY 500 each month.
2. **The brain.** One small model per time horizon (day, week, month, year). Each learns from its own results as they come in. This is the online batch learning you asked for.
3. **The judge.** A backtester that replays history with real costs and tells you honestly which horizons beat simply buying the index. A horizon that fails is still shown, labelled **"failed: information only"**.
4. **The hands.** A daily ranking file to read, and a monthly order file to act on. A bot such as Grok or Claude can explain them. Sending orders automatically comes last. Later, separate bots run a trading desk, the engine and the research (Part 10).

The judge matters most. Nearly anyone can make a model that looks brilliant on old data. What is rare, and what employers look for, is proof that the result was not luck or a mistake.

**"Gets better over time" is a hypothesis, not a given.** A model that keeps learning can also learn noise. So the plan compares each learning model with a frozen copy.

---

## Part 2. Learning first, and how the money grows

The aim is learning how markets, data, models and honest testing work. Real money is the practice field.

**Profits are reinvested automatically.** Every order is sized from the account's current equity, so gains buy more shares next time and the account compounds. Money you add is recorded as a deposit (Task 12), so reports separate your own deposits from what the strategy earned.

**Costs decide what a small account can trade.** At Zerodha rates [9], one buy and later sell of ₹1,000 costs ₹17.56 (1.76%), mostly a flat ₹15.34 depository charge. With ₹10,000 split across 10 stocks, that cost would eat most of what the strategy could earn. So a small real account trades only one ETF, NIFTYBEES, using S1 or simply holding it. S2 always runs on paper, and may trade real money only once the account reaches **₹1.2 lakh** and every gate has passed. If the account later falls below ₹80,000, it goes back to the ETF. The gap between the two numbers stops it flipping back and forth. The daily rankings are for learning at any size.

**What to expect from S1.** In a rough check on 2015 to 2021, S1 made 8.6% a year against 12.2% for holding NIFTYBEES, and its worst fall was 23% against 36% [19]. It made about 5 round trips a year and 11 of 37 made money. It buys a smoother ride, not more profit, so it must pass its own test (Task 9) before it touches real money.

**Safety rules for real money:**

- About 91% of individual F&O traders lost money in FY25 [1], and about 7 in 10 intraday share traders in FY23 [2]. Avoid options and intraday trading.
- Use only money you could lose completely. Never use rent, fees or borrowed money.
- Whole years can be negative. NSE's own momentum index once fell about 68% from its peak [3].

---

## Part 3. The choices, and why

| Question | Choice | Why |
|---|---|---|
| Language | **Python 3.12+ now, C++20 engine in Task 17** | Python has ready tools for data and models (pandas, numpy, scikit-learn), so research moves fast. Ranking 500 stocks a day needs no extra speed. Rebuilding the trading engine in C++, with a test that it matches the Python one exactly, mirrors how quant firms split the work and gives you real C++ to show. |
| Which stocks? | **Stage 1: NIFTY 50. Stage 2: all of the NIFTY 500.** Both use the members on each past date. | The NIFTY 50 had only 83 companies over the whole period (95 ISINs, because an ISIN can change), so data and debugging are quick while you learn. The NIFTY 500 covers about 92% of NSE's free-float market value [17]. The same code runs both, and one config setting switches between them. |
| Horizons | **Day, week, month, year, each with its own model** | Each horizon gets its own learning and its own honest test. |
| What trades real money? | **S1, or holding NIFTYBEES if S1 fails its test. S2 (monthly, 10 stocks) from ₹1.2 lakh, if it passes** | Costs on small positions, Part 2. |
| Long or short? | **Buy only, no borrowing, no F&O** | You can't lose more than you put in. |
| Model | **Online ridge regression** on 9 features, one per horizon | It updates exactly with each new batch, is hard to overfit, and explains every rank. Bigger models come later, if they earn it. |
| Price data | **Upstox API with an Analytics Token** | Free with an account, daily candles from January 2000 [5][6]. The token is read-only and lasts a year, so no daily login is needed [20]. |
| Index membership | **`marketcalls/india-index-pit-universe`**, pinned to commit `10bd1e25f93327b8b2d5f199ffcdc23bfe4c9b97` | MIT licence. Month-end NIFTY 50, 100 and 500 lists from January 2015 to November 2026, with ISINs and the DVR and demerger lines flagged [7][18]. It is an unofficial reconstruction, so Task 3 checks it. |
| TradingView | **For learning and for checking the engine** | A Pine strategy tests one chart at a time. It can't rank 50 or 500 stocks. |

**Why "on each past date" matters.** If you test on today's list, you pick only companies that survived and grew. The backtest looks great and is false. This is called survivorship bias, the most common beginner mistake.

**Why not scrape NSE's website.** Its terms prohibit automated collection and use of its data for simulation [8]. Use a broker's API, and read that broker's data terms, which this plan did not review.

### Two strategies

**S1, the trend baseline.** Hold the NIFTY 50 ETF NIFTYBEES when its close is above its 200-day average, otherwise hold cash. It runs in both TradingView and Python, which proves the engine is right. If it passes Gate B1, it's the real-money strategy for a small account. **S0** is the fallback: buy NIFTYBEES and hold it.

**S2, the stock model.** Each month-end, rank the universe with the 1-month model and hold the best 10.

### What trading costs

Zerodha delivery rates, checked September 2026 [9]. Brokerage is ₹0, but other charges apply. An equity ETF is cheaper than shares, because its securities transaction tax is 0.001% on the sale only [21].

| Buy and later sell | Shares | NIFTYBEES |
|---|---|---|
| ₹1,000 position | ₹17.56 (1.76%) | ₹15.57 (1.56%) |
| ₹10,000 position | ₹37.59 (0.38%) | ₹17.69 (0.18%) |
| ₹1,00,000 position | ₹237.82 (0.24%) | ₹38.82 (0.04%) |

---

## Part 4. Rules for Claude Code

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a Python package and CLI, `quant`, that syncs data, ranks the NIFTY 50 (stage 1) and later the NIFTY 500 (stage 2) daily on four horizons, backtests S1 and S2 honestly, learns as results arrive, and writes explainable ranking and order files. A C++ engine is added last.

**Architecture:** one package, `src/quant/`, with a thin CLI in `cli.py`. Backtest, paper and live modes share the same feature, model, portfolio and ledger code. Only the price source and the order destination differ. Task 17 adds a C++ ledger, `quant_engine`, that must match the Python ledger exactly. Tasks 18 and 19 add what the bot departments need, and stay closed until at least one horizon has passed in Task 16.

**Tech stack:** Python 3.12+ with uv, pandas, numpy, pyarrow (Parquet), scipy, requests, matplotlib, pytest. Task 17 adds C++20, pybind11 and scikit-build-core.

**Spec:** Parts 2, 3 and 5 of this file.

### Global constraints

1. **No looking ahead.** A decision after the close on day T uses only data dated T or earlier. Orders fill at the open of the next trading day.
2. **The holdout is locked.** Development data ends on 2021-12-31. The holdout is 2022-01-01 to 2026-11-30. It is opened exactly twice: once for S1 on NIFTYBEES alone (Task 9) and once for the NIFTY 500 models (Task 16). **The NIFTY 50 models are never tested on it.** Code must refuse to backtest or score holdout dates without `--open-holdout`, and log each use to `research/holdout_log.csv`. Live models may *learn* from holdout dates so that today's ranking is current, but until Task 16 nothing may show a return, rank IC or past ranking for those dates.
3. **Every experiment is logged** in `research/trials.csv`: time, git commit, horizon, config hash, metric name, value. Never delete rows.
4. **At most 9 configurations for each of `1d`, `1w` and `1m` per universe, and exactly 1 for `1y`** (Tasks 10 and 15), plus the research budget in Task 18. Do not add more to rescue a bad result.
5. **No live order code until Gate C passes.** No task in this file may call a broker's order endpoint.
6. **Secrets** come from environment variables (`UPSTOX_TOKEN`). `.env`, `data/`, `state/`, `signals/` and `rankings/` are in `.gitignore`. Never print a token.
7. **Never invent market data.** If a download fails, stop and say so. Made-up prices belong only in `tests/fixtures/`.
8. **Report honestly.** If a gate fails, write that down. Do not change the gate.
9. Dates are `datetime.date`, written as ISO `YYYY-MM-DD`, in Asia/Kolkata. Money is INR as `float`, compared in tests with `pytest.approx(abs=0.01)`.
10. Stocks are keyed by a permanent **company ID** (`cid`), never by ISIN or symbol, because both can change. The `cid` is the `current_symbol` in the first pinned snapshot, and never changes after that.
11. New dependencies beyond the tech stack need the user's approval.
12. **No bot gets broker credentials, or control of a broker app or website.** Bots read and write files in this repository only.

### Review focus

The failures most likely to cost money. Each has a named test.

| Failure | Expected behaviour | Test in |
|---|---|---|
| A normal day is mistaken for a month-end | Month-ends come from the exchange calendar, not from the latest bar | Task 1 |
| A company's ISIN changes | One continuous price series, and the holding is kept | Tasks 2, 3 |
| A split or bonus rewrites old prices | The full history is downloaded again and share counts are corrected | Tasks 2, 7 |
| The whole download fails | No order file, exit code 2, and the last good ranking stays, marked stale | Tasks 11, 13 |
| Today's bar is only half formed | It is refused. Rankings use complete days only | Task 11 |
| A held stock stops trading | Sold at its last close and flagged | Task 7 |
| A share costs more than its slot | Skip it and buy the next rank | Task 7 |
| A daily job runs twice | Same files, and no model learns the same batch twice | Task 11 |
| The account is near ₹1 lakh | No flipping between S1 and S2 | Task 13 |
| A research bot tries many ideas | Every trial is logged, a budget limits them, and nothing is promoted without results on new data | Task 18 |

### Folder layout

```
pyproject.toml  CLAUDE.md  README.md  .gitignore
config/default.toml                 all parameters
config/holidays.csv                 NSE trading holidays, typed in by hand each year
config/special_sessions.csv         weekend or holiday sessions, such as Muhurat
src/quant/
    config.py   calendar.py  store.py   upstox.py   ids.py      universe.py
    quality.py  costs.py     features.py labels.py  model.py    portfolio.py
    ledger.py   backtest.py  metrics.py research.py rankings.py accounts.py
    signal.py   paper.py     shadow.py  cli.py
tests/  tests/fixtures/
vendor/pit-universe/                pinned membership files and their LICENSE
pine/s1_trend.pine
research/trials.csv  research/holdout_log.csv  research/gates.json  research/REPORT.md
research/proposals/                 Task 18
.claude/agents/  ops/               daily job (Task 11), bot roles (Task 19)
cpp/                                Task 17 only
data/  state/  rankings/  signals/  desk/  not committed
```

---

## Part 5. Design details

**Trading calendar.** Up to the last stored NIFTYBEES bar, trading days are the dates on which it has a bar. **For every date after that bar, including yesterday if it is missing**, they are weekdays not in `config/holidays.csv`, plus the dates in `config/special_sessions.csv`. T is a month-end only if the *next* trading day falls in another month, and a week-end only if the next trading day falls in another ISO week. **The latest bar is never assumed to be the end of anything.** If the holiday file doesn't cover the next 40 days, the program stops and asks for it.

**Universe.** Config `universe` is `"NIFTY50"` (stage 1) or `"NIFTY500"` (stage 2). At each month-end T, take that index's snapshot rows whose date falls in T's calendar month, drop rows with `is_extra = True`, and keep stocks with at least 253 closes up to T. That list is used for every trading day of the following month. A stock with no bar on a given day is left out of that day's ranking. The pinned file ends in early December 2026, so it must be updated every month (Task 3). If T's month is missing, the latest snapshot may be used with a warning for up to 45 days. After that, no orders are written.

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

**Which prices each run uses.** Every ranking, including the day ranking, is built from *complete past days* only. The 1-day model reads up to 252 earlier days for each stock, so an empty or half-finished morning can't distort it.

| Run | Prices used | What it does |
|---|---|---|
| **Evening preview**, 6:30 PM on T | Stored days, plus T's finished bar from the Intraday API | Writes a ranking marked `preview`. Models don't learn, and no orders are written. |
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

**Label.** For `1w`, `1m` and `1y`: `y(T) = close(E) / open(T+1) − 1`. For `1d`: `y(T) = open(T+2) / open(T+1) − 1`, because a 1-day position is held overnight from one open to the next. (Open to close on the same day would be an intraday trade.) Then subtract the average across that day's universe. If a stock has no bar at E, use its last close before E and flag it. A label is used only after the close of E.

**Learning.** At each step date t, a horizon's model first adds, in date order, every batch whose label end E ≤ t that it hasn't learned yet. It then scores t. For each batch `X, y`:

```
A = d * A + XᵀX          b = d * b + Xᵀy
λ = λ_rel * trace(A) / k          (k = 9 features)
w = (A + λI)⁻¹ b
d = 0.5 ^ (1 / (half_life_years * batches_per_year))      d = 1 when the half-life is infinite
```

This gives the same weights as refitting on all past batches with older ones counting less. Only `A` and `b` are saved. Making λ relative to `trace(A)` lets one grid work for every horizon. `1y` is not searched: it uses an infinite half-life and `lambda_rel = 0.1`, because development data holds only about 4 independent years to score. On days that aren't step dates, a horizon scores with its latest weights. **Every horizon ranks every trading day.** Models learn only in the morning final run, from official bars.

**Portfolio (S2).** Hold 10 stocks at equal weight. Keep a holding while its 1m rank is 20 or better, otherwise replace it with the best-ranked stock not held. Buy whole shares. When NIFTYBEES closes below its 200-day average on T, invest 50% instead of 100%.

**Fills.** Buys at open × 1.001, sells at open × 0.999, plus all charges. The 0.1% is an assumption, to be replaced with measured slippage from live trading.

**When a limit is missed.** The buy limit is the reference close × 1.005 for the ETF and × 1.01 for shares. If the open is above it, the buy is skipped and tried again the next trading day with a new reference close, up to 3 days in all, then dropped until the next signal. The sell limit is the reference close × 0.995 for the ETF and × 0.99 for shares, but sells always complete on the same day: if the limit isn't met, re-price it. The backtest, paper account and real order files all follow this rule. In 2015 to 2021, about 1 in 11 S1 orders opened beyond 0.5% [19], so ignoring this would flatter the backtest. Gate A turns the rule off, because the Pine script has no limits.

**Splits and bonuses.** At each sync the last 30 days are downloaded again. If old closes changed, that stock's full history is replaced. The ledger has a `corporate_action` event that multiplies the share count and divides the average cost, so a 1:1 bonus never looks like a 50% loss.

**Dividends.** Task 3 finds out whether Upstox prices include dividends. If they do, S2 is compared with the index's total return. If not, it is compared with the index's price return. Both sides are always treated the same way.

**Safety limits.** At a 15% fall from the account's peak, halve the invested share. At 25%, stop buying until the user reviews. These are design choices, not proven optimal numbers. The backtest reports results with and without them.

**Which strategy the real account uses.** Checked at month-ends only. Move up to S2 at ₹1,20,000 (`s2_enter_equity`), move back below ₹80,000 (`s2_exit_equity`). S2 also needs Gates A, B2 and C to have passed. Otherwise use S1 if Gates A, B1 and C passed, or S0. The order file on a switch day lists every sell and buy needed.

**Order limits.** S2: no single buy above 15% of equity. S0 and S1: up to 96%, in NIFTYBEES only. At most 25 orders a day. Sells are never blocked by the size limit.

**Compounding and deposits.** Orders are sized from current equity, so profits are reinvested. Deposits and withdrawals are recorded separately, and returns are time-weighted, so added money never looks like profit.

---

## Part 6. Build tasks

For every task: write the tests first, run them and watch them fail, implement, run them and watch them pass, then commit. Test command: `uv run pytest -q`. Each task names its files and the interfaces later tasks rely on.

### Task 1. Project skeleton, config and calendar

**Files:** `pyproject.toml`, `CLAUDE.md`, `README.md`, `.gitignore`, `config/default.toml`, `config/holidays.csv`, `config/special_sessions.csv`, `src/quant/config.py`, `src/quant/calendar.py`, `src/quant/cli.py`, `tests/test_config.py`, `tests/test_calendar.py`

**Produces:**
```python
@dataclass(frozen=True)
class Config:            # every parameter named in Part 5, read with tomllib
    @staticmethod
    def load(path: Path) -> "Config": ...
    def hash(self) -> str: ...              # sha256 of canonical JSON
def parse_date(iso: str) -> date            # raises ValueError
class Calendar:
    def __init__(self, past_days: Sequence[date], holidays: Sequence[date], special: Sequence[date],
                 covered_until: date): ...
    def is_trading_day(self, d: date) -> bool
    def next_day(self, d: date, n: int = 1) -> date      # ValueError past covered_until
    def prev_day(self, d: date) -> date
    def is_week_end(self, d: date) -> bool
    def is_month_end(self, d: date) -> bool
    def days(self, start: date, end: date) -> list[date]
```

- [ ] Test: `parse_date("2026-02-30")` raises `ValueError`, and `parse_date("2026-12-22").isoformat() == "2026-12-22"`.
- [ ] Test: changing any one config value changes `hash()`.
- [ ] The user types NSE's 2026 and 2027 holidays and special sessions into the two CSV files, from NSE's own circular. The 2027 list was still tentative when this was written. **Never guess a holiday.**
- [ ] Test, with the past ending on Friday 2026-01-30 and Sunday 2026-02-01 a special session (NSE did trade that day): `is_month_end(2026-01-30)` is true and `next_day(2026-01-30)` is 2026-02-01.
- [ ] **Test for the live bug:** with the past ending on Tuesday 2026-02-03, `is_month_end(2026-02-03)` and `is_week_end(2026-02-03)` are both false.
- [ ] Test: with 2026-04-03 (Good Friday) a holiday, `is_week_end(2026-04-02)` is true.
- [ ] Test: with the last bar on Monday 2026-12-14 and no holidays listed that week, `is_trading_day(2026-12-15)` is true. Missing bars must never look like holidays.
- [ ] Test: `next_day` past `covered_until` raises and names the file to update.
- [ ] Copy "Global constraints" into `CLAUDE.md`. `uv run quant --help` runs. Commit.

### Task 2. Company IDs, price store and Upstox download

**Files:** `ids.py`, `store.py`, `upstox.py`, tests, `tests/fixtures/upstox_candles.json`

**Produces:**
```python
class CompanyIds:                           # built from the pinned snapshots and symbol_map.csv
    def cid(self, isin: str) -> str
    def isins(self, cid: str) -> list[str]            # oldest first
    def symbol(self, cid: str) -> str                 # for display
class Store:                                # one Parquet file per cid under data/bars/
    def __init__(self, root: Path): ...
    def upsert(self, cid: str, bars: pd.DataFrame) -> None    # columns: date, open, high, low, close, volume
    def replace(self, cid: str, bars: pd.DataFrame) -> None
    def bars(self, cid: str, start: date, end: date) -> pd.DataFrame
    def panel(self, cids: Sequence[str], start: date, end: date, field: str) -> pd.DataFrame   # dates × cids
def parse_candles(payload: dict) -> pd.DataFrame              # sorted ascending by date
def stitch(parts: Sequence[pd.DataFrame]) -> pd.DataFrame     # one company's ISINs, oldest first
def rewritten(old: pd.DataFrame, new: pd.DataFrame) -> float | None   # old close / new close, if history changed
```

**Endpoints**, with a Bearer token from `UPSTOX_TOKEN`, which should be an **Analytics Token** (free, read-only, valid for one year [20]):

- Finished days: `GET https://api.upstox.com/v3/historical-candle/{key}/days/1/{to}/{from}`, at most 10 years per request [6].
- Today, evening preview only: `GET https://api.upstox.com/v3/historical-candle/intraday/{key}/days/1` [23].

Limits are 50 a second, 500 a minute and 2,000 per 30 minutes. Keys look like `NSE_EQ|<ISIN>` and must be URL-encoded. Look up NIFTYBEES's key in Upstox's instrument file.

- [ ] Test: the fixture parses to the right number of bars, ascending.
- [ ] Test: upserting the same bars twice leaves one row per date.
- [ ] Test: an error response raises with the API's message and never returns an empty frame.
- [ ] Test: `cid("INE040A01026") == cid("INE040A01034") == "HDFCBANK"`, since HDFC Bank's ISIN changed on 2019-09-19.
- [ ] Test: `stitch` prefers the newest ISIN's bars where both exist, and leaves one row per date.
- [ ] Test: `rewritten` returns 2.0 when old closes are 100, 102 and new ones for the same dates are 50, 51. It returns `None` when they match within 0.05%.
- [ ] Implement `quant data sync`: every company ever in the configured index (83 for the NIFTY 50, 977 for the NIFTY 500) plus NIFTYBEES, from 2014-01-01, at most 1 request a second, resumable. Fetch every ISIN of a company and stitch them. If the join shows a jump above 25%, the older part probably isn't adjusted for a split: stop and ask the user to confirm the ratio, then rescale the older part. On later runs, download again from 30 days before the last stored bar. If history was rewritten, replace that company's whole history and write the ratio to `state/corporate_actions.csv` as `unconfirmed`.
- [ ] A ratio between 0.95 and 1.05 is treated as a dividend or rounding change and never alters share counts. For a larger one, the user checks the company's exchange notice and marks the row `confirmed`.
- [ ] Commit.

### Task 3. Universe and data checks

**Files:** `universe.py`, `quality.py`, `vendor/pit-universe/` (`broad/snapshots/NIFTY50.csv`, `NIFTY100.csv` and `NIFTY500.csv`, `LICENSE`, `COMMIT` containing the pinned SHA), tests

**Produces:**
```python
class Universe:
    def __init__(self, snapshot_csv: Path, ids: CompanyIds): ...
    def members(self, t: date) -> list[str]           # cids, extras dropped; ValueError before 2015-01
def eligible(store: Store, cids: Sequence[str], t: date) -> list[str]   # at least 253 closes up to t
@dataclass(frozen=True)
class QualityIssue: cid: str; day: date; kind: str; value: float
def check(cid: str, bars: pd.DataFrame) -> list[QualityIssue]
```

- [ ] Test: for every month from 2015-01 to 2026-11, `members()` returns exactly 50 companies from the NIFTY 50 file and exactly 500 from the NIFTY 500 file. Over the whole period the NIFTY 50 file has 83 companies with 95 ISINs, and the NIFTY 500 file has 977 companies with 1,088 ISINs, not counting extras.
- [ ] Test: the 2021-12 snapshot has 501 rows; the extra one is TATAMTRDVR (`IN9155A01020`) and is not in `members(date(2021,12,31))`.
- [ ] Test: `members(date(2015,1,30))` uses the snapshot dated 2015-01-31, and `members(date(2014,12,31))` raises.
- [ ] Test: any row without an ISIN must be an extra; a regular row without one raises.
- [ ] Test: `eligible` drops a stock with 252 closes up to t and keeps one with 253.
- [ ] Test: closes of 100 then 50 give one `jump` issue. High below low, or a price ≤ 0, gives `bad_bar`.
- [ ] Test: HDFC Bank has one continuous series, with no gap or jump between 2019-09-19 and 2019-09-20.
- [ ] Implement `quant universe update --commit <sha>`, run monthly. It refuses the new files if any earlier month's members changed, unless the user approves the listed differences. Existing `cid` values never change, even if a symbol does.
- [ ] Implement `quant data verify`. It prints coverage, the share of member-months with prices, for the configured universe. **Stop and ask the user if coverage is below 98% for the NIFTY 50, or, in stage 2, below 98% for NIFTY 100 members or 95% for NIFTY 500 members**, listing the missing names, because missing failed companies bring survivorship bias back.
- [ ] Check whether Upstox prices are adjusted for splits, bonuses and dividends, using three known past events. Upstox staff have confirmed adjustment for a bonus issue but not for dividends [10]. Record the answer in `REPORT.md`, and set `prices_include_dividends` in config. Commit.

### Task 4. Costs

**Files:** `costs.py`, `tests/test_costs.py`

**Produces:** `class Side(Enum): BUY, SELL`, `class Kind(Enum): STOCK, EQUITY_ETF` and `def delivery_charges(side: Side, kind: Kind, value: float, cfg: Config) -> float` for one order, one stock, one day.

Rates go in config with the date they were checked: STT 0.1% on both sides for shares and 0.001% on sells only for equity ETFs [21], NSE transaction 0.00307%, SEBI ₹10 per crore, stamp duty 0.015% on buys, GST 18% on transaction and SEBI fees, and depository charge ₹15.34 per stock per sell day [9].

- [ ] Test, shares: a buy plus a sell costs ₹17.56 for ₹1,000, ₹26.46 for ₹5,000, ₹37.59 for ₹10,000 and ₹237.82 for ₹1,00,000.
- [ ] Test, equity ETF: a buy plus a sell costs ₹15.57 for ₹1,000, ₹17.69 for ₹10,000 and ₹38.82 for ₹1,00,000.
- [ ] Commit.

### Task 5. Features and labels

**Files:** `features.py`, `labels.py`, tests

**Produces:**
```python
FEATURES = ("mom_12_1","mom_6_1","rev_21","rev_5","rev_1","vol_126","high_52w","turnover_chg","liq_126")
HORIZONS = ("1d","1w","1m","1y")
def rank_scale(x: pd.Series) -> pd.Series
def features(store: Store, cids: Sequence[str], t: date) -> pd.DataFrame           # index cid, columns FEATURES, rank-scaled
def feature_panel(store: Store, universe: Universe, days: Sequence[date]) -> dict[str, pd.DataFrame]   # one dates × cids table per feature
def step_dates(horizon: str, cal: Calendar, start: date, end: date) -> list[date]
def label_end(horizon: str, t: date, cal: Calendar) -> tuple[date, Literal["open", "close"]]
def labels(store: Store, cids: Sequence[str], t: date, horizon: str, cal: Calendar) -> pd.Series  # demeaned
```

- [ ] Test: `rank_scale([3,1,2])` is `[0.5,-0.5,0]`, `rank_scale([1,1])` is `[0,0]`, and one value gives `[0]`.
- [ ] **Look-ahead test:** compute `features` on T, replace every bar after T with random values, compute again. The results must be identical.
- [ ] Test: `label_end("1y", 2019-01-31, cal)` is the close of the last trading day of January 2020, and `label_end("1d", T, cal)` is the **open** two trading days after T.
- [ ] Test: a stock with opens of 100 on T+1 and 110 on T+2 has a 1-day return of 10% before averaging, whatever its close on T+1.
- [ ] Test: on a two-stock fixture the labels are equal and opposite, and use `open(T+1)`, never `close(T)`.
- [ ] Test: `feature_panel` gives the same values as `features` for 20 random days, within 1e-12. Save the panel to Parquet so that every configuration shares it.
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
class Target: cid: str; qty: int
@dataclass(frozen=True)
class Fill: cid: str; day: date; qty: int; price: float; charges: float; flag: str = ""   # qty < 0 is a sell
def build_targets(ranked: Sequence[tuple[str, float]], holdings: dict[str, int], prices: dict[str, float],
                  equity: float, exposure: float, cfg: Config) -> list[Target]
class Ledger:                          # Task 17 mirrors this class in C++
    def __init__(self, cash: float, cfg: Config): ...
    def rebalance(self, day: date, targets: dict[str, int], opens: dict[str, float],
                  buy_limits: dict[str, float] | None = None) -> list[Fill]     # None turns limits off
    def corporate_action(self, cid: str, day: date, ratio: float) -> None      # shares × ratio, rounded down
    def mark(self, closes: dict[str, float]) -> float           # returns equity
    def holdings(self) -> dict[str, int]
    def cash(self) -> float
Strategy = Callable[[date, dict[str, int], float], list[Target]]
@dataclass
class Result: equity: pd.Series; fills: list[Fill]
def run(store: Store, decision_days: Sequence[date], strategy: Strategy, cash: float, cfg: Config,
        use_limits: bool = True) -> Result
```

- [ ] Test: a holding at rank 20 is kept, one at rank 21 is sold.
- [ ] Test: a share priced above its slot is skipped, and the next rank is bought.
- [ ] Test: on a two-stock fixture, a buy fills at the next day's open × 1.001, never at the decision day's close.
- [ ] Test: with a buy limit of 101, an open of 102 gives no fill and an open of 100 does. A skipped buy is retried for at most 3 trading days in all. A sell always fills on its day.
- [ ] Test: holding 10 shares at 100, `corporate_action(ratio=2)` followed by a close of 50 leaves equity unchanged with 20 shares. A fraction of a share is paid as cash at the next close.
- [ ] Test: a company whose ISIN changes is still held, and is not flagged `data_ended`.
- [ ] Test: cash never goes below zero. Buys are cut to fit after charges.
- [ ] Test: a held stock whose data ends is sold at its last close, with `flag="data_ended"`.
- [ ] Test: on every date, equity equals cash plus holdings at close, within 0.01.
- [ ] Commit.

### Task 8. Metrics

**Files:** `metrics.py`, `tests/test_metrics.py`

**Produces:** `cagr`, `ann_vol`, `sharpe` (above the risk-free rate), `max_drawdown`, `turnover`, and
```python
def rank_ic(scores: pd.Series, labels: pd.Series) -> float        # Spearman correlation
def ic_tstat(ics: Sequence[float]) -> float                        # mean / std * sqrt(n)
def active_returns(strategy: pd.Series, index: pd.Series) -> pd.Series     # monthly strategy return − index return
def after_tax(fills: Sequence[Fill], cfg: Config) -> dict[str, float]        # tax per financial year
def deflated_sharpe(sr: float, sr_var: float, n_trials: int, n_obs: int, skew: float, kurtosis: float) -> float
```

The deflated Sharpe ratio is the probability that a result is real after allowing for how many variants were tried [11]. **For S2, `sr` is the monthly mean of `active_returns` divided by its standard deviation.** Using plain returns would reward S2 for a rising market. With γ = 0.5772:

```
SR0 = sqrt(V) * ((1-γ) * Φ⁻¹(1 - 1/N) + γ * Φ⁻¹(1 - 1/(N*e)))      SR0 = 0 when N = 1
DSR = Φ( (SR - SR0) * sqrt(T-1) / sqrt(1 - skew*SR + (kurtosis-1)/4 * SR²) )
```

- [ ] Test: equity of 100, 120, 90, 130 has a maximum drawdown of 25%.
- [ ] Test: `deflated_sharpe(0.2, 0, 1, 61, 0, 3)` is 0.9375 within 0.0005.
- [ ] Test: a strategy identical to the index has active returns of 0.
- [ ] Test, `after_tax`: 100 shares bought at 100 and sold at 150 within a year give ₹1,040 of tax. A ₹2,00,000 gain held over a year gives ₹9,750. Match sells to the oldest buys first, let losses reduce gains in the same year, and label the result an estimate.
- [ ] Test: `rank_ic` of identical orderings is 1, and of reversed orderings is −1.
- [ ] Commit.

### Task 9. S1, Gate A and Gate B1

**Files:** S1 in `portfolio.py`, `pine/s1_trend.pine`, tests

- [ ] Implement S1 as a `Strategy` that decides daily and invests 95% of equity in NIFTYBEES. Implement S0: buy NIFTYBEES once with 95% and hold.
- [ ] For Gate A, run with `use_limits=False`. The Pine commission leaves out the flat ₹15.34 depository charge, so compare dates and prices, not profit.
- [ ] Save the Pine script below. The user runs it on `NSE:NIFTYBEES`, daily chart, and compares trades.
- [ ] Commit.

```pine
//@version=6
strategy("S1 NIFTY trend", overlay=true, initial_capital=100000,
     default_qty_type=strategy.percent_of_equity, default_qty_value=95,
     commission_type=strategy.commission.percent, commission_value=0.012)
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

- [ ] After Gate A, run S1 and S0 on development data and write the result in `REPORT.md`.
- [ ] Then open the holdout **for S1 only**: one run, with no settings to choose. Log it.

> **Gate B1, for S1.** On the holdout, after costs and with limits on, S1 must have both a smaller maximum drawdown and a higher Sharpe than S0. Sharpe is measured above `risk_free_annual` in config (6%, an assumption to update from RBI's Treasury bill rate). Cash earns nothing.
> **If it fails, a small real account uses S0.** S1 stays on paper.

### Task 10. Research on the NIFTY 50, development data only

**Files:** `research.py`, tests

**Produces:**
```python
def walk_forward(panel: dict[str, pd.DataFrame], universe: Universe, horizon: str, half_life_years: float, lambda_rel: float,
                 start: date, end: date, cfg: Config) -> pd.DataFrame    # per step date: scores, labels, rank IC
```

- [ ] Test: in `walk_forward`, no batch is learned before its label end (log each update and assert `E <= t`).
- [ ] Test: frozen mode (stop learning after a given date) gives constant weights after that date.
- [ ] With `universe = "NIFTY50"`, for `1d`, `1w` and `1m`, run the 9 configurations: half-life of 2, 5 or infinite years, with `lambda_rel` of 0.01, 0.1 or 1, from 2015-01 to 2021-12. For `1y`, run only the fixed setting. Log every run in `trials.csv`.
- [ ] Choose per horizon. For `1m`: best development Sharpe of S2's active returns, after costs. For `1d` and `1w`: best `ic_tstat` over non-overlapping step dates. Prefer a neighbour if the winner is an isolated spike.
- [ ] Write the choices in `REPORT.md`. Commit and tag `practice-n50`.
- [ ] **Do not open the holdout.** These models are for practice and for paper trading. Their status everywhere is `"untested"`.

### Task 11. Daily rankings and the daily job

**Files:** `rankings.py`, `ops/daily.sh`, `ops/com.quant.daily.plist`, tests

**Produces:** `quant rank --mode preview|final`, following "Which prices each run uses" in Part 5.

- `preview` refuses to run before 6 PM or on a day with no trading. It uses T's bar from the Intraday API for this ranking only and saves it apart from `data/bars/`. It writes `rankings/preview/T.*`.
- `final` uses official bars only. It brings each horizon's model in `state/models/<horizon>.json` up to date, then writes the files below and logs how far the preview's closes and ranks differed.

T is always the last completed trading day according to the **exchange calendar**, not the last stored bar. Dates in the holdout are refused until Task 16.

- `rankings/T.csv`, sorted by `rank_1m`: `symbol, isin, close, rank_1d, rank_1w, rank_1m, rank_1y, score_1d, score_1w, score_1m, score_1y`
- `rankings/T.json`:

```json
{
  "schema": 1, "mode": "final", "data_date": "YYYY-MM-DD", "data_age_days": 0, "model": "practice-n50",
  "horizons": {"1d": {"status": "failed: information only", "weights_as_of": "YYYY-MM-DD"},
               "1m": {"status": "passed", "weights_as_of": "YYYY-MM-DD"}},
  "stocks": [{"symbol": "EXAMPLE", "isin": "INE000A00000",
              "ranks": {"1d": 12, "1w": 40, "1m": 3, "1y": 77},
              "why": {"1m": {"mom_12_1": 0.012, "vol_126": -0.004}}}],
  "warnings": []
}
```

`why` is each feature's value times its weight, so it adds up exactly to the score. `status` comes from `research/gates.json`, or is `"untested"` before Task 16. `data_age_days` counts trading days between the data and the last completed day.

- [ ] Test: each `rank_*` column is a permutation of 1..N.
- [ ] Test: each horizon's `why` sums to its score within 1e-9.
- [ ] Test: when *every* download fails, including NIFTYBEES, the run is still detected as stale. It exits with code 2, writes no new ranking, and `rankings/latest.json` shows the last good ranking marked `stale: information only`, with `data_age_days` of 1 or more.
- [ ] Test: a bar for a day still in progress is refused, in both modes.
- [ ] Test: a stock with no bar on T is left out and listed in `warnings`. Its price is never copied forward. If more than 5% of the universe is missing, the run is stale.
- [ ] Test: `preview` changes no file in `state/models/` or `data/bars/`.
- [ ] Test: running twice gives byte-identical files, and each model's `last_batch` is unchanged by the second run.
- [ ] Test: changing bars dated after T doesn't change the files for T.
- [ ] `ops/daily.sh evening` runs the preview. `ops/daily.sh morning` runs `quant data sync`, then `quant rank --mode final`. From Task 14 on, `quant paper step` runs between them and `quant signal` runs last. It stops at the first failure, except that it retries missing data at 8:00 and 8:30. launchd starts them at 6:30 PM and 7:30 AM on weekdays, with the Mac's time zone set to India. Neither ever sends orders.
- [ ] Test: with a `STOP` file present, `daily.sh` exits without running anything.
- [ ] Commit.

### Task 12. Real account record

**Files:** `accounts.py`, tests

**Produces:** commands that record what you really did, saved in `state/real_ledger.csv` and never edited in place:
```
quant real deposit  --amount X --date T        (and withdraw)
quant real fill     --symbol S --side BUY|SELL --qty N --price P --date T [--reference R]
quant real status   prints holdings, cash, equity, peak, drawdown and average slippage
```
```python
@dataclass(frozen=True)
class AccountState: cash: float; holdings: dict[str, int]; equity: float; peak: float; drawdown: float; strategy: str
def load_account(name: Literal["real", "paper_s1", "paper_s2"], store: Store, asof: date) -> AccountState
```

- [ ] Test: a deposit of ₹10,000 and a fill of 30 NIFTYBEES at ₹280 leave ₹1,600 less charges in cash, and 30 units held.
- [ ] Test: a fill that would make cash or a holding negative is refused with a clear message.
- [ ] Test: a deposit raises equity but not the time-weighted return, and it doesn't count as a new peak. The drawdown is measured on the time-weighted series.
- [ ] Test: a `confirmed` corporate action changes the share count once, however many times it is replayed.
- [ ] Commit.

### Task 13. Order files

**Files:** `signal.py`, tests

**Produces:** `quant signal --account real|paper_s1|paper_s2`, run in the morning after the final ranking. S2 is decided at month-ends, S1 daily. Holdings and equity come from `load_account`, never from typing. It writes `signals/<account>/T.json`:

```json
{
  "schema": 1, "account": "real", "data_date": "YYYY-MM-DD", "valid_until": "YYYY-MM-DD",
  "strategy": "S1", "model": null, "exposure": 1.0, "equity": 10000.0,
  "orders": [{"symbol": "NIFTYBEES", "side": "BUY", "qty": 33, "reference_close": 280.0,
              "limit": 281.4, "attempt": 1, "rank": null, "why": null}],
  "warnings": ["Equity ₹10,000 is below ₹1,20,000: S2 is paper only."]
}
```

`valid_until` is the trading day the file is written for. The strategy choice, limits and order sizes follow Part 5. **The equity rule and the gates apply only to `real`.** Paper accounts always write their own strategy's orders.

- [ ] Test: `real` with ₹50,000 gets S1 if Gates A, B1 and C passed. If only B1 failed, it gets S0. If A or C hasn't passed, it gets no orders and a warning.
- [ ] Test, no flipping: with every gate passed, at month-ends with equity of 1,00,000, then 1,25,000, then 95,000, then 79,000, the strategy is S1, S2, S2, S1. Between month-ends it never changes.
- [ ] Test: on a switch, the file sells everything the old strategy held and buys the new targets.
- [ ] Test: `paper_s2` writes S2 orders whatever its equity or gate status.
- [ ] Test: a 95% NIFTYBEES buy is allowed for S1. A 16% buy of one share for S2 is refused. A sell of a holding that has grown to 18% is allowed.
- [ ] Test: stale data gives exit code 2 and no file. Running twice gives byte-identical files.
- [ ] Commit.

### Task 14. Paper trading, and Gate C

**Files:** `paper.py`, tests

- [ ] `quant paper step` applies each paper account's own order file at real opening prices, once per trading day, with the limit rule from Part 5. `paper_s1` starts with ₹10,000 and `paper_s2` with ₹1,20,000.
- [ ] Each morning, in this order: fill yesterday's orders at yesterday's open, mark the accounts at yesterday's close, rank, then write today's orders.
- [ ] `quant report` compares both accounts with a backtest over the same dates, and shows estimated tax.
- [ ] Test: replaying a past development period day by day gives the same equity as the backtest, within 0.01, including skipped and retried buys.
- [ ] Test: a stock with a confirmed 1:1 bonus during the replay doesn't change equity on that day.
- [ ] Commit.

> **Gate C.** Three monthly rebalances with no missed trading day, no manual fix, and paper equity within 0.5% of the backtest, for both accounts. Confirming a split is not a manual fix.
> Three months can show that the system works. They are far too short to show that a strategy makes money.

After this gate, a small real account may start with S1 or S0 (Part 8).

### Task 15. Stage 2: the NIFTY 500, development data only

You may start this while Gate C is still running.

- [ ] Set `universe = "NIFTY500"`, run `quant data sync` and `quant data verify`, and meet the stage 2 coverage rule in Task 3.
- [ ] Rerun Task 10 on development data, with the same configurations logged as new trials. Use 0.3% slippage instead of 0.1% for stocks outside the NIFTY 100, since smaller companies cost more to trade.
- [ ] Choose one configuration per horizon, write it in `REPORT.md`, commit and tag `frozen-v1`. Nothing may change after this tag.

### Task 16. Open the holdout once, and Gate B2

- [ ] Run `frozen-v1` on the NIFTY 500 from 2022-01 to 2026-11. Models keep learning, but no setting changes.
- [ ] For S2, compare after costs with: the NIFTY 500 index (total or price return, by the dividend rule in Part 5), all universe stocks at equal weight, a plain top 10 by `mom_12_1` under the same rules, and **the same model with learning frozen at the end of 2021**. Start with ₹1,20,000, and repeat with ₹10,00,000 to show the effect of small slots.
- [ ] For `1d` and `1w`, also backtest a top-10 portfolio rebalanced at that horizon's step dates, after costs, against the equal-weight universe.
- [ ] Write `research/REPORT.md` (every number, yearly returns, equity charts, estimated tax) and `research/gates.json` (each horizon's status).

The user downloads the index series from niftyindices.com by hand.

> **Gate B2, for S2 and the `1m` horizon.** All must hold on the holdout:
> 1. S2 beats the index and the plain momentum portfolio, after costs.
> 2. It still beats the index when all costs are doubled.
> 3. Its maximum drawdown is no more than 5 percentage points worse than the index's.
> 4. The deflated Sharpe of its **monthly return over the index** is at least 0.90, counting every `1m` trial logged in both universes.
>
> Number 4 is hard on purpose. With 59 months, S2 needs a yearly Sharpe of about 0.6 over the index to reach 0.90, even before counting trials.
>
> **Other horizons.** `1d` and `1w` are `"passed"` only if holdout mean rank IC > 0 with `ic_tstat` ≥ 2 on non-overlapping step dates, **and** their top-10 portfolio beats the equal-weight universe after costs. `1y` can be at most `"weak evidence"` (mean IC > 0), because the holdout has only about 4 independent years. Anything else is `"failed: information only"`.
>
> **If S2 fails, it never trades real money.** That's a normal outcome, and the project is still worth showing. A new idea needs new unseen data, which means paper trading it from that day on.

These thresholds are this plan's judgement. Even a pass is not proof, since the holdout has only 59 months.

- [ ] Switch `paper_s2` to `frozen-v1`. Whatever the result, the NIFTY 500 version needs its own three monthly rebalances under Gate C before real money.

### Task 17. The C++ engine

**Files:** `cpp/pyproject.toml` (scikit-build-core, pybind11), `cpp/CMakeLists.txt`, `cpp/include/engine.hpp`, `cpp/src/engine.cpp`, `cpp/src/bindings.cpp`, `tests/test_cpp_parity.py`. Modify: `backtest.py`.

**Produces:** a module `quant_engine` with `Ledger` and `delivery_charges` matching the Python interfaces in Tasks 4 and 7, including limits and `corporate_action` (dates passed as ISO strings), and `run(..., engine: Literal["python", "cpp"] = "python")` in `backtest.py`.

- [ ] Test: `quant_engine.delivery_charges` gives all seven Task 4 values.
- [ ] Test: the full development S1 and S2 backtests give identical fills and equity within 0.01 with both engines.
- [ ] Print the time per backtest for each engine in `REPORT.md`, even if C++ is barely faster. Speed isn't the point; matching exactly is.
- [ ] Commit.

### Task 18. Proposals and shadow models

Start Tasks 18 and 19 only if at least one horizon has passed in `gates.json`. Until then there is nothing worth improving with bots.

**Files:** `shadow.py`, `research/proposals/TEMPLATE.md`, tests

**Produces:** `quant shadow add <proposal-id> --config <file>` registers a candidate model with today's date. `quant rank` also scores every active shadow into `state/shadows/<id>/`. `quant shadow report` compares each shadow with the live model, using only dates after its registration.

The proposal template asks for: the idea in one sentence, why it might work (with a source), the exact feature or setting change, how many development trials it will use, and what result would kill it.

- [ ] Test: `shadow report` uses no date before the shadow's registration date.
- [ ] Test: `quant research` refuses a run once the quarter's budget of 20 development trials, across all proposals, is used up, and logs the refusal.
- [ ] Test: promotion is refused before the minimum period, for `1y`, and when the paired t-statistic is below 2.
- [ ] Test: a shadow never writes to `signals/` and never changes live model state.
- [ ] Commit.

**Promotion rule.** A shadow replaces a live model only when it has run for at least **6 months for `1d`, 12 for `1w` or 24 for `1m`**, its rank IC beats the live model's with a t-statistic of at least 2 on the paired difference (and, for `1m`, on S2 paper return after costs), and you approve it. Each promotion is a new tag (`frozen-v2` and so on) recorded in `REPORT.md`. `1y` can't be promoted this way, because one result takes a year. Six months would give a `1m` shadow only about six results, which is mostly luck.

### Task 19. Bot roles

**Files:** `.claude/agents/desk.md`, `.claude/agents/engine.md`, `.claude/agents/researcher.md`, `desk/BRIEF_TEMPLATE.md`

- [ ] Write the three role files from Part 10, each listing its allowed tools and the folders it may write to.
- [ ] Commit.

---

## Part 7. Prompts for Claude Code

**To start:**

> Read QUANT_PLAN.md fully. Follow Part 4 as strict rules. Do Task 1 only: write the tests first, show them failing, then implement. When they pass, commit and explain in simple words what you built and why. I am learning Python and C++, so point out one concept worth studying. Stop there.

**For each later task:**

> Do Task N from QUANT_PLAN.md, tests first. Do not start the next task. Stop and ask me if the plan and reality disagree.

**After Tasks 5, 7, 10, 11 and 14:**

> Review this code only for looking ahead and survivorship bias. Try to break it: write a test that would catch a leak, and tell me what you found even if it is nothing.

**For the helper bot (Grok, Claude or any other), with the ranking or order file attached:**

> Explain this file in simple words. Tell me the data date, whether it is a preview or final, which horizons have status "passed", and which are untested or information only. You may warn me about news, results dates or anything unusual, and you may suggest skipping an order. You must not add a stock, raise a quantity, or place an order. If `valid_until` has passed, tell me to ignore the file.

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

**Market timing.** Since 3 August 2026, normal trading in F&O stocks, including all of the NIFTY 50, ends at 3:15 PM, followed by a closing auction [15]. Place orders between 9:20 and 10:30 AM. If a buy hasn't filled by 10:30, cancel it; the program tries again the next day. If a sell hasn't filled, re-price it and finish it that day.

**Kill switch.** Before every run, the program checks for a file named `STOP`. If it exists, nothing is sent. The order limits in Part 5 also apply.

**Tax.** Shares sold within 12 months are taxed at 20% plus cess. Longer holdings are taxed at 12.5% on gains above ₹1.25 lakh a year. Intraday and F&O profits are business income at your slab rate [16]. S1 sells often, so most of its gains are taxed at the higher short-term rate, while S0 can wait for the lower one. Confirm your own case with a chartered accountant.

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
| Trading desk | Grok bot or a Claude agent (`desk.md`) | `rankings/`, `signals/`, paper reports | `desk/briefs/T.md`: what the files say, warnings, orders worth skipping | add a stock, raise a quantity, place an order, touch a broker app or website | after Task 19 |
| Engine | Claude Code with `engine.md` | everything | `src/`, `tests/`, `ops/`, tests first | change gates, holdout dates, `gates.json` or past rows of `trials.csv` | after Task 19 |
| Research | one or more researcher agents (`researcher.md`) | `REPORT.md`, `trials.csv`, papers | `research/proposals/`, shadow configs | edit `src/`, open the holdout, exceed the trial budget | after Task 19 |
| You | | everything | approvals and real orders | | now |

**Why the research bots need limits.** A bot can try a hundred ideas a day. Test enough ideas on the same history and one will look brilliant by luck, which is exactly what the deflated Sharpe ratio and the locked holdout guard against. So research bots share a budget of 20 development trials a quarter, and an idea is promoted only after it beats the live model on data that didn't exist when it was proposed (Task 18).

**Why files, not chat.** Bots pass work to each other through files in this repository: proposals, briefs and reports. Every decision has a record, and Grok or Claude can fill any role.

**Grok bot can control your computer.** Never let it, or any bot, near your broker login, app or website. You place the orders.

**The bots come last.** Start them only after at least one horizon has passed in Task 16. For job applications, the C++ engine is worth more than the bots. Bots can only judge ideas against a working engine and honest gates. Without them, research bots produce confident guesses.

**Keep some research for yourself.** Write at least one proposal a month. The bots should speed up your learning, not replace it.

**Cost.** Every bot run uses paid model time. Start with one desk brief a day and one research run a week, and add more only when a bot has proved useful.

---

## Your next steps

1. Open an Upstox account and generate an **Analytics Token** on its Developer Apps page. Keep it in `.env` and never paste it into a chat.
2. Get NSE's official 2027 holiday circular for `config/holidays.csv`.
3. Make a free TradingView account and run the S1 Pine script on NIFTYBEES.
4. Install uv: `brew install uv`. Python 3.13 is already installed. CMake isn't needed until Task 17, where the build fetches it.
5. Save this file as `QUANT_PLAN.md` in `~/Desktop/Quant`, replacing version 3.
6. `cd ~/Desktop/Quant && claude`, then paste the first prompt from Part 7. Stay on the NIFTY 50 until Task 14 is built.

---

## What changed from version 3

| Review item | Where it is now |
|---|---|
| A1 Evening data and token | Part 5 "Which prices each run uses", Tasks 2 and 11 |
| A2 False month-ends and hidden stale data | Part 5 calendar, Tasks 1 and 11 |
| A3 ISIN is not permanent | Constraint 10, Tasks 2, 3 and 7 |
| A4 The 15% rule blocked S1 | Part 5 order limits, Task 13 |
| A5 S1 was never tested | Gate B1 in Task 9 |
| A6 ETF costs | Part 3, Task 4, Pine script |
| A7 S2 had no paper orders | Tasks 13 and 14 |
| A8 No record of real holdings | Task 12 |
| A9 1-day label | Part 5, Task 5 |
| A10 Splits and bonuses | Part 5, Tasks 2, 7 and 14 |
| B1 Holdout saved for the NIFTY 500 | Constraint 2, Tasks 10, 15 and 16 |
| B2 Sharpe over the index | Task 8, Gate B2 |
| B3 Longer shadow periods | Task 18 |
| B4 One fixed 1-year setting | Part 5, Task 10 |
| B5 No flipping near ₹1 lakh | Part 5, Task 13 |
| B6 Missed limit orders | Part 5, Tasks 7 and 14 |
| B7 Features calculated once | Task 5 |
| B8 Dividends treated alike | Part 5, Tasks 3 and 16 |
| B9 Bots last | Tasks 18 and 19, Part 10 |
| B10 After-tax returns | Tasks 8, 14 and 16 |
| Your idea: past days fill the day ranking | Part 5 "Which prices each run uses", Task 11 |
| New: membership file ends in December 2026 | Part 5 universe, `quant universe update` in Task 3 |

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
19. Rough S1 check, 2015 to 2021 only, on community NIFTYBEES prices with ₹10,000, 0.1% slippage and ETF charges. Not a substitute for Task 9. Prices: https://github.com/BennyThadikaran/eod2_data
20. Upstox Analytics Token: https://upstox.com/developer/api-documentation/analytics-token/
21. Zerodha on STT for ETFs: https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/stt-etfs
22. Upstox staff on when daily candles appear: https://community.upstox.com/t/historical-data-api-missing-current-day-candle-after-market-close/14005
23. Upstox intraday candle API: https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data
