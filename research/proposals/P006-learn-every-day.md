# P006: learn from every trading day

- **Idea, in one sentence:** Teach the month and week models from every trading day, as soon as that day's result is complete, instead of only from month-ends and week-ends.
- **Why it might work, with a source:** Month-ends are 1 day in 21, so the month model ignores 95% of the days it has seen, and its newest lesson can be almost two months old. Learning daily also means the weights don't depend on which day a month happened to end. The gain should be small, because lessons that start a day apart share 20 of their 21 days: Boudoukh, Israel and Richardson found that overlapping long-horizon returns add "only marginal benefit" ([Financial Analysts Journal, 2019](https://rpc.cfainstitute.org/research/financial-analysts-journal/2018/0015198x-2018-1547056)).
- **Exact change:** `--set model.1m.learn=daily`, and `--horizon 1w --set model.1w.learn=daily`
- **Trials it will use:** 2
- **What I expect:** Hardly any change. Month rank IC within 0.01 of the present 0.046, and S2 within 1.5 points of 12.5% a year.
- **What would kill it:** On the same month-ends, a month rank IC below 0.036, or S2 below 11.5% a year after costs. For the week model, a rank IC below 0.028 (now 0.033). This is a "does no harm" test, because the reason for the change is that the model should use every finished day. If the numbers come out better, that is not proof that it is better.

Written on 22 December 2026, before the run.

## Result

Run on 22 December 2026, on 2015 to 2021.

| | Month-ends only | Every day |
|---|---|---|
| Month rank IC, the same 59 month-ends | 0.046 (t = 1.8) | **0.072** (t = 2.3) |
| S2, a year | 12.5% | **16.1%** |
| S2, worst fall | 20% | 19% |
| S2, Sharpe | 0.53 | 0.78 |
| S2, trades | 252 | 195 |
| Week rank IC, 257 week-ends | 0.033 (t = 2.7) | 0.032 (t = 2.5) |

**Passed. The month and week models now learn every day.** Both cleared the "does no harm" test above.

**The prediction was wrong.** I expected hardly any change, and the month model got clearly better. So I checked for the two usual reasons:

- **A leak?** No. On real prices, scrambling everything after a day changed that day's scores in 0 of 30 checks, and scrambling the day itself changed them in 30 of 30.
- **Luck?** The ranking was better in all five years, and the paired difference has t = 2.2, so that part is probably real. **The extra profit may well be luck.** S2 did better in only 29 of 59 months (t = 1.2), the five best months hold all of the gain, and the likely range of the yearly gain runs from −1% to +7%.

**On corrected prices.** The same evening a fault was found: Tech Mahindra's traded value was half its true size in every year (`REPORT.md`, *Corrections*). Repeating both runs with `quant research compare`, which logs no new trial, gives 11.5% a year for the old way and **16.8%** for learning every day (t = 2.1 on the monthly difference). The rank ICs are the same as above. The decision stands, and these are the numbers used from now on.

S2 now ties with holding NIFTYBEES (16.2% a year, worst fall 35%). It has not beaten it. The year model still learns from month-ends, because the plan allows it one setting only.
