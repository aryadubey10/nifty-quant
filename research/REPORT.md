# Research report

All numbers here come from development data only (2015 to 2021). The locked years, 2022-01-01 to 2026-10-31, have not been opened. Every run is in `trials.csv`. Run on 22 December 2026 with community prices, which exclude dividends. S2's numbers were redone that evening, after two changes: the model now learns from every day, and a fault in the volumes was corrected (see *Corrections*).

## The short answer

**Nothing here has beaten simply holding NIFTYBEES yet.** S2 now earns about the same with half the worst fall, but it is behind after tax. S1 earned less.

| Same money, same days: 31 Jan 2017 to 31 Dec 2021, ₹1,20,000 | A year | Worst fall | Sharpe | Trades |
|---|---|---|---|---|
| S2, the month model, ten shares | 16.8% | 19% | 0.83 | 196 |
| S2 with the safety rules on | 16.2% | 19% | 0.80 | 202 |
| S0, hold NIFTYBEES | 16.2% | 35% | 0.68 | 0 |
| NIFTY 50 index, prices only | 15.5% | 38% | 0.57 | |
| Every member equally, no costs | 12.5% | 42% | 0.43 | |
| S1, 200-day trend | 12.3% | 20% | 0.60 | 15 |
| S2's rules with plain 12-month momentum | 10.4% | 21% | 0.34 | 94 |

**Why S2's 16.8% is not a win:**

- **It is within luck.** Month by month against holding, the likely range runs from 6 points a year worse to 5 points better.
- **Tax turns it around.** If everything were sold on the last day, S2 would have paid about ₹28,500 in tax and holding about ₹800. That leaves 14.1% a year against 16.1%. S2 sells within a year, so its gains are taxed at the higher short-term rate, year after year.
- **Its settings were chosen on these same years,** which flatters it. The locked years are the fair test.

S2 starts in 2017 because its model first needs 24 months of learning. Over the longer period from the end of 2014, with ₹10,000, **S1 made 5.8% a year against 11.7% for S0**, with a worst fall of 23% against 35%. It made 34 round trips and 7 of them made money. Sharpe is measured above 6% a year.

To see this table again: `quant research compare`.

## Does the model know anything?

Rank IC is how well the ranking matched what happened next: 0 is guessing and 1 is perfect. A t-statistic above 2 is unlikely to be luck when only one thing was tried. Here nine settings were tried for each of the first three horizons, and then learning every day (P006).

| Horizon | Chosen setting | Rank IC | t | Top ten beat the average by | New names each time |
|---|---|---|---|---|---|
| Day | infinite half-life, λ 1.0 | 0.034 | 6.7 | 0.020% a day | 51% |
| Week | infinite half-life, λ 1.0, learns every day | 0.031 | 2.5 | 0.07% a week | 56% |
| Month | infinite half-life, λ 0.01, learns every day | 0.072 | 2.3 | 0.55% a month | 59% |
| Year | fixed: infinite, λ 0.1, learns at month-ends | −0.003 | −0.1 | | |

**The day ranking is the clearest signal, and it can't be traded.** Its top ten beat the average by about 0.02% a day, but half of the list changes every day, and swapping one ₹12,000 position costs about 0.5%. Costs are more than ten times the gain.

**The month ranking is the most useful one.** Its top ten beat the average by 0.55% a month before costs, though that still isn't distinguishable from luck (t = 1.3).

**The year ranking knows nothing** on this data.

All nine month settings lagged the index after costs, when the model still learned only from month-ends. An infinite half-life won on every horizon, so **learning that forgets the past did not help**. That is an answer to one of the project's own questions, on this data.

## Learning every day, and deciding every day

Two ideas from the user, each written down before it was run.

| Proposal | Question | 2017 to 2021, corrected prices | Decision |
|---|---|---|---|
| P006 | Should the model learn from every trading day, not only from month-ends? | **16.8% a year against 11.5%.** Month rank IC 0.072 against 0.046, better in all five years. Week rank IC 0.031 against 0.032 | On |
| P007 | Should S2 also choose its shares every day? | **5.4% a year against 16.8%.** 828 trades against 196, charges ₹33,000 against ₹9,200 | Off |

**Learn often, trade rarely.** The better ranking is probably real (t = 2.1 on the paired difference). How much of the extra profit is real is less clear. On the prices as they were when the trial was logged, S2 rose from 12.5% to 16.1%, with t = 1.2. On corrected prices it rose from 11.5% to 16.8%, with t = 2.1.

**No leak was found.** With every real price after a day scrambled, that day's scores did not change in any of 30 checks. With the day itself scrambled, they changed in all 30.

**The newest days that can't be learned from.** A month-long result needs 21 trading days, so the month model is always 21 trading days behind, the week model 5 and the day model 2. `quant learned` lists the exact days.

## Five tests of borrowed ideas

These were run before P006, so they are compared with S2 as it was then.

| Proposal | From | Result against plain S2 (12.5% a year, 20% worst fall) | Decision |
|---|---|---|---|
| P001 stop at −6%, trail after +12% | Grok bots | 9.2% a year, **12% worst fall**, 372 trades | Off. It is a real trade: a smoother ride for less profit. |
| P002 candle-shape features, day | Kronos | Rank IC 0.034, no change | Off |
| P003 candle-shape features, month | Kronos | 9.9% a year, rank IC 0.041 | Off |
| P004 bear veto at three objections | Grok bots | 11.4% a year, 20% worst fall | Off. The bear still writes its reasons. |
| P005 scout flags | Grok bots | Flagged risers beat the rest by 0.06% over five days (t = 0.4), fallers lagged by 0.13% (t = −0.7) | Information only. A flag is not a buy signal. |

Eight of this quarter's 20 trials are used, P006 (two) and P007 included.

## Corrections to earlier work

Version 4 of the plan said S1 made 8.6% a year in a rough check. **That was too high.** The NIFTYBEES price file has more than 90 days in 2014 to 2021 whose first trade was far from every other price that day, such as 67.00 on 29 November 2016 between closes of 83.25 and 83.40. A few tiny orders set those prices, and nobody could have bought a normal amount there. The engine now replaces them by the day's close (`quality.py`). On the same data and rules S1 makes 9.3% a year with those prices left in, and 5.8% without them.

**Volumes before four bonus issues were wrong.** The free files correct old prices for a bonus but not old volumes, and `config/corporate_events.csv` had no row for BSE (March 2022, May 2025), Trent (June 2026) and Tech Mahindra (30 November 2026). A bonus rescales everything before it, so Tech Mahindra's traded value was half its true size in every year since 2014. Upstox's volumes showed it, and public notices confirmed it. Correcting that one company moved S2's yearly return by about a point: the old way of learning fell from 12.5% to 11.5%, and the new one rose from 16.1% to 16.8%. The rank ICs hardly moved. **So a difference of a point a year between two versions of S2 means nothing.** Bonuses of BEL, BHEL and DIVISLAB in 2015 and 2017 are also missing. They don't affect the NIFTY 50, and matter once the NIFTY 500 is used.

## Upstox against the free files

Checked on 22 December 2026 for all 83 companies.

- **Closing prices of all 50 present members agree to the paisa** over the past year. Upstox shows a finished day the next morning.
- **Upstox has nothing for companies that no longer exist:** HDFC Ltd, CAIRN and IDFC. It also refuses 18 old ISINs of companies that still trade, but their present ISINs cover the whole past.
- **It doesn't correct for demergers** (ITC, Tata Motors, Hindustan Unilever, Vedanta). For some companies its prices before about February 2024 also look adjusted for large dividends.

So the history stays with the free files, and Upstox adds only the newest days (`source = "community+upstox"`). Dividends are left out on both sides of every comparison, as before.

## What is not known

- Whether any of this holds in 2022 to 2026. That is what the locked years are for.
- How Kronos does. Its adapter runs, but the trained weights have not been tried (Task 10).
- The real slippage. 0.1% is an assumption.

## Commit IDs in the trial log

Before this repository was published, the author's email address was replaced in every commit, which gave each commit a new ID. The code did not change. In `trials.csv`, `aba6c63` is now `b722b21` (P006), and `a30732e` is now `b467945` (P007).
