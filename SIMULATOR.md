# The simulator

`simulator.html` replays the past month with real NSE prices and made-up money. It shows every buy and sell on the chart, and what each one made or lost. Open it by double-clicking. It needs no internet and no installation.

![The simulator, on invented prices](docs/demo.png)

The picture and the [online demo](https://aryadubey10.github.io/nifty-quant/) use invented companies and prices.

## What the past month showed

The plan's own settings (S2, ten shares, ₹1,20,000), from the decision on 23 November 2026 to 22 December 2026:

| | |
|---|---|
| Account | ₹1,21,242, up ₹1,242 (**+1.04%**) after costs |
| The same money left in NIFTYBEES | **+0.35%** |
| Finished trades | None yet |
| Still held | 10 shares, together +₹1,242. Best BSE +₹1,472, worst ONGC −₹349 |
| Charges paid | ₹132 |
| Deepest fall from a peak | 2.6% |

So the strategy did a little better than holding the index. **A month can't tell you whether a strategy works.** This one holds 20 trading days and no finished trade. If you start on 2 November instead, the same strategy lost 2.0% while NIFTYBEES gained 9.2%. Use the simulator to see how the engine behaves, not to pick settings.

## Reading the screen

**Under the title.** The days shown, and how many days the month model had learned from by the last of them. The newest 21 trading days are never in that count, because their month isn't over, so nobody knows yet whether the model's choice was right.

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
| First decision | 23 Nov 2026 | The buys happen at the next morning's opening price |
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

- Set *Decide every* to day. On 2015 to 2021 that cost more than half of the yearly return (P007). Then set *Rank by the next* to day too: the day model has the clearest signal, and costs still eat it.
- Set *Costs* to 0, then 1, then 2.
- Switch on *Use stops* and look at which trades end earlier.

**If a change looks good,** press *Copy as command*. It gives you the line that tests the same settings on 2015 to 2021 and logs the result, which is the honest way to find out. Write the proposal first (`research/proposals/TEMPLATE.md`).

## Keeping it up to date

```bash
uv run quant data update           # free prices, plus Upstox's newest days. Without a token: import-community
uv run quant sim build --today     # after 6 PM. In the morning, leave out --today
open simulator.html
```

`--today` uses today's closing prices without saving them. The free prices alone are refreshed about once a week. The starting date moves with them, so the page always opens on the latest month.

**Other periods.** Any window on or after 2 November 2026 works, and so does any window between January 2017 and December 2021:

```bash
uv run quant sim build --start 2020-02-03 --end 2020-04-30 --out crash.html
```

In that file, choose 3 February 2020 as the first decision to see the 2020 crash. S2 lost 10.3% and NIFTYBEES 16.3%.

**January 2022 to October 2026 is refused.** Those years are locked for the final exam in the plan (Part 4). Looking at results there, even once and only out of curiosity, would spoil the one fair test left.

**A link to a certain view.** Add settings after `#`, for example `simulator.html#strategy=S1&theme=dark` or `simulator.html#company=TCS&day=2026-12-04`.

## What it can't show

- **It uses one price a day for trading.** Orders fill at the opening price plus slippage. Real orders may do better or worse.
- **Dividends are left out,** for the strategy and for NIFTYBEES.
- **It isn't live.** It uses finished days only. A day that is still going on is never used.
- **Prices come from a volunteer's copy of NSE's daily files,** with the newest days from Upstox. The copy isn't official. For the past year, both sources agree to the paisa on closing prices, and no unexplained jumps are left in the NIFTY 50 prices.
- **Don't publish the file.** It contains NSE price data, and the price files carry no licence.

## For developers

`quant sim build` runs `src/quant/simexport.py`. It puts the prices, the saved scores for each day, the desk's lines and the files in `sim/` into one HTML page. `sim/engine.js` repeats `src/quant/engine.py`, so change both together. `tests/test_simulator.py` runs 12 different settings through both and compares every fill and the final value. It needs Node.js.
