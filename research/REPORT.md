# Research report

All numbers here come from development data only (2015 to 2021). The locked years, 2022-01-01 to 2026-10-31, have not been opened. Every run is in `trials.csv`. Run on 22 December 2026 with community prices, which exclude dividends.

## The short answer

**Nothing here has beaten simply holding NIFTYBEES yet.** S1 and S2 fell less in the 2020 crash, and earned less overall.

| Same money, same days: 31 Jan 2017 to 31 Dec 2021, ₹1,20,000 | A year | Worst fall | Sharpe | Trades |
|---|---|---|---|---|
| S0, hold NIFTYBEES | **16.2%** | 35% | 0.68 | 0 |
| NIFTY 50 index, prices only | 15.5% | 38% | 0.57 | |
| S2, the month model, ten shares | 12.5% | 20% | 0.53 | 252 |
| S2 with the safety rules on | 11.5% | 20% | 0.47 | 263 |
| Every member equally, no costs | 12.5% | 42% | 0.43 | |
| S1, 200-day trend | 12.3% | 20% | 0.60 | 15 |
| S2's rules with plain 12-month momentum | 10.4% | 21% | 0.34 | 94 |

S2 starts in 2017 because its model first needs 24 months of learning. Over the longer period from the end of 2014, with ₹10,000, **S1 made 5.8% a year against 11.7% for S0**, with a worst fall of 23% against 35%. It made 34 round trips and 7 of them made money. Sharpe is measured above 6% a year.

To see this table again: `quant research compare`.

## Does the model know anything?

Rank IC is how well the ranking matched what happened next: 0 is guessing and 1 is perfect. A t-statistic above 2 is unlikely to be luck when only one thing was tried. Here nine settings were tried for each of the first three horizons.

| Horizon | Chosen setting | Rank IC | t | Top ten beat the average by | New names each time |
|---|---|---|---|---|---|
| Day | infinite half-life, λ 1.0 | 0.034 | 6.7 | 0.018% a day | 50% |
| Week | infinite half-life, λ 1.0 | 0.033 | 2.7 | 0.04% a week | 65% |
| Month | infinite half-life, λ 0.01 | 0.046 | 1.8 | 0.31% a month | 66% |
| Year | fixed: infinite, λ 0.1 | −0.001 | 0.0 | | |

**The day ranking is the clearest signal, and it can't be traded.** Its top ten beat the average by about 0.02% a day, but half of the list changes every day, and swapping one ₹12,000 position costs about 0.5%. Costs are more than ten times the gain.

**The month ranking earns about what it costs.** 0.31% a month, before costs, isn't distinguishable from luck (t = 0.9).

**The year ranking knows nothing** on this data.

All nine month settings lagged the index after costs. An infinite half-life won on every horizon, so **learning that forgets the past did not help**. That is an answer to one of the project's own questions, on this data.

## Five tests of borrowed ideas

| Proposal | From | Result against plain S2 (12.5% a year, 20% worst fall) | Decision |
|---|---|---|---|
| P001 stop at −6%, trail after +12% | Grok bots | 9.2% a year, **12% worst fall**, 372 trades | Off. It is a real trade: a smoother ride for less profit. |
| P002 candle-shape features, day | Kronos | Rank IC 0.034, no change | Off |
| P003 candle-shape features, month | Kronos | 9.9% a year, rank IC 0.041 | Off |
| P004 bear veto at three objections | Grok bots | 11.4% a year, 20% worst fall | Off. The bear still writes its reasons. |
| P005 scout flags | Grok bots | Flagged risers beat the rest by 0.06% over five days (t = 0.4), fallers lagged by 0.13% (t = −0.7) | Information only. A flag is not a buy signal. |

Five of this quarter's 20 trials are used.

## Corrections to earlier work

Version 4 of the plan said S1 made 8.6% a year in a rough check. **That was too high.** The NIFTYBEES price file has more than 90 days in 2014 to 2021 whose first trade was far from every other price that day, such as 67.00 on 29 November 2016 between closes of 83.25 and 83.40. A few tiny orders set those prices, and nobody could have bought a normal amount there. The engine now replaces them by the day's close (`quality.py`). On the same data and rules S1 makes 9.3% a year with those prices left in, and 5.8% without them.

## What is not known

- Whether any of this holds in 2022 to 2026. That is what the locked years are for.
- Whether prices from Upstox give the same results (Task 2).
- How Kronos does. Its adapter runs, but the trained weights have not been tried (Task 10).
- The real slippage. 0.1% is an assumption.
