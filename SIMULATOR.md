# The simulator

`simulator.html` replays the past month with real NSE prices and made-up money. It shows every buy and sell on the chart, and what each one made or lost. Open it by double-clicking. It needs no internet and no installation.

![The simulator](docs/simulator.png)

## What the past month showed

The plan's own settings (S2, ten shares, ₹1,20,000), from the decision on 18 November 2026 to 18 December 2026:

| | |
|---|---|
| Account | ₹1,20,254, up ₹254 (**+0.21%**) after costs |
| The same money left in NIFTYBEES | **+2.20%** |
| Finished trades | 2, both profits: TECHM +₹1,071, BSE +₹745 |
| Still held | 10 shares, together −₹1,562. Best HINDALCO +₹574, worst TATASTEEL −₹998 |
| Charges paid | ₹217 |
| Deepest fall from a peak | 3.2% |

So the strategy made a little money and did worse than holding the index. **A month can't tell you whether a strategy works.** This one holds 21 trading days and 2 finished trades. If you start on 2 November instead, the same strategy lost 0.2% while NIFTYBEES gained 10.7%. Use the simulator to see how the engine behaves, not to pick settings.

## Reading the screen

**Top row.** Account value, profit or loss, what NIFTYBEES did on the same days, money from finished trades, profit or loss on shares still held, and charges.

**Price chart.** Pick a company, or click any trade to jump to it.

| You see | It means |
|---|---|
| Hollow candle | The day closed above its open |
| Solid candle | The day closed below its open |
| Black arrow up | A buy, with the number of shares and the price |
| Green arrow down and green line | Sold at a profit, with the amount in rupees and percent |
| Red arrow down and red line | Sold at a loss |
| Circle and dashed line | Still held, with the profit or loss so far |
| Grey background | The days being tested. Earlier days are there for context |

The coloured lines above it can be switched on and off: SMA 20, 50 and 200, EMA 20, Bollinger bands, volume, RSI and MACD. Drag to move and scroll to zoom, as on TradingView. The chart is TradingView's own open-source library.

**Replay.** Press Play to watch the month unfold a day at a time, or drag the slider. The space bar plays and pauses, and the arrow keys move one day. Everything on the page shows only what was known on that day.

**Account value.** The strategy against the same money in NIFTYBEES. Dots mark days on which trades were closed.

**Where the money was made and lost.** One bar for each trade, sorted from best to worst. Striped bars are still held.

**Trades.** Every trade with dates, prices, costs, profit and why it ended. Click a heading to sort. Save it as a CSV file for a spreadsheet. Buys that were missed because the price opened above the limit are listed below the table.

**The longer picture.** The three strategies from 2017 to 2021. This is the chart that matters for judging them, and changing the settings doesn't change it.

**Desk tab.** What each role said after that day's close: the scout, the filter, the model, the bear, the risk rules and the clerk.

**Analysis tab.** For the chosen company: a count of buy and sell votes from moving averages, RSI, MACD and others, similar to TradingView's technical rating, then the model's ranks and the bear's objections. **The strategy doesn't use the vote count.**

**The badge at the top right.** The page runs its own copy of the engine. "✓ Matches the Python engine" means it repeated the plan's settings and got the same number of trades and the same final value, to the paisa. If it ever says "Differs", don't trust the page.

## Settings

Every change reruns the test at once. **Start from** loads a ready-made set, and **Reset** goes back to the plan.

| Setting | Plan's value | What it does |
|---|---|---|
| Strategy | S2 | S2 buys the best-ranked shares. S1 holds NIFTYBEES while it is above its average. S0 just holds NIFTYBEES |
| Rank by the next | month | Which model picks the shares: day, week, month or year |
| Decide every | month-end | How often S2 chooses again: month-end, week-end or every day |
| Starting money | ₹1,20,000 | With a small amount, expensive shares don't fit their slot and are skipped |
| First decision | 18 Nov 2026 | The buys happen at the next morning's opening price |
| How many | 10 | Shares held at once |
| Keep while ranked | 20 | A share is kept until its rank is worse than this |
| Most new names at once | 10 | A lower number means less trading (from Kronos) |
| Resize when off by | 25% | How far a holding may drift from its slot before it is adjusted |
| Use stops | off | Sell by rule between decisions (from the Grok bots) |
| Stop loss | 6% | Below the average cost |
| Trail after a gain of | 12% | When the stop starts following the price up |
| Trailing stop | 6% | Below the highest close |
| Trend average | 200 days | For S1's rule and for S2's safety cut |
| Invested when below it | 50% | S2's share in the market when NIFTYBEES is below its average |
| Skip at this many serious objections | 0 (never) | The bear's veto (from the Grok bots) |
| Cut back after big falls | on | Half invested after a 15% fall, no buying after 25% |
| Slippage | 0.1% | How much worse than the opening price you trade |
| Costs, times normal | 1 | 0 shows what costs take. 2 is a stress test |
| Use limit prices | on | Skip a buy that opens too far above the last close |
| Limit above close | 1% | How far that is, for shares |

**Things worth trying**

- Set *Decide every* to day and *Rank by the next* to day. The day model has the clearest signal, and costs still eat it.
- Set *Costs* to 0, then 1, then 2.
- Switch on *Use stops* and look at which trades end earlier.

**If a change looks good,** press *Copy as command*. It gives you the line that tests the same settings on 2015 to 2021 and logs the result, which is the honest way to find out. Write the proposal first (`research/proposals/TEMPLATE.md`).

## Keeping it up to date

```bash
uv run quant data import-community
uv run quant sim build
open simulator.html
```

The free prices are refreshed about once a week. The starting date moves with them, so the page always opens on the latest month.

**Other periods.** Any window on or after 2 November 2026 works, and so does any window between January 2017 and December 2021:

```bash
uv run quant sim build --start 2020-02-03 --end 2020-04-30 --out crash.html
```

In that file, choose 3 February 2020 as the first decision to see the 2020 crash. S2 lost 14.8% and NIFTYBEES 16.3%.

**January 2022 to October 2026 is refused.** Those years are locked for the final exam in the plan (Part 4). Looking at results there, even once and only out of curiosity, would spoil the one fair test left.

**A link to a certain view.** Add settings after `#`, for example `simulator.html#strategy=S1&theme=dark` or `simulator.html#company=TCS&day=2026-12-04`.

## What it can't show

- **It uses one price a day for trading.** Orders fill at the opening price plus slippage. Real orders may do better or worse.
- **Dividends are left out,** for the strategy and for NIFTYBEES.
- **It isn't live.** It uses finished days up to the newest price file. Today's prices are never used.
- **Prices come from a volunteer's copy of NSE's daily files.** It isn't official. No unexplained jumps are left in the NIFTY 50 prices, and Task 2 of the plan compares them with Upstox's.
- **Don't publish the file.** It contains NSE price data, and the price files carry no licence.

## For developers

`quant sim build` runs `src/quant/simexport.py`. It puts the prices, the saved scores for each day, the desk's lines and the files in `sim/` into one HTML page. `sim/engine.js` repeats `src/quant/engine.py`, so change both together. `tests/test_simulator.py` runs 12 different settings through both and compares every fill and the final value. It needs Node.js.
