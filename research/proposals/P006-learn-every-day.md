# P006: learn from every trading day

- **Idea, in one sentence:** Teach the month and week models from every trading day, as soon as that day's result is complete, instead of only from month-ends and week-ends.
- **Why it might work, with a source:** Month-ends are 1 day in 21, so the month model ignores 95% of the days it has seen, and its newest lesson can be almost two months old. Learning daily also means the weights don't depend on which day a month happened to end. The gain should be small, because lessons that start a day apart share 20 of their 21 days: Boudoukh, Israel and Richardson found that overlapping long-horizon returns add "only marginal benefit" ([Financial Analysts Journal, 2019](https://rpc.cfainstitute.org/research/financial-analysts-journal/2018/0015198x-2018-1547056)).
- **Exact change:** `--set model.1m.learn=daily`, and `--horizon 1w --set model.1w.learn=daily`
- **Trials it will use:** 2
- **What I expect:** Hardly any change. Month rank IC within 0.01 of the present 0.046, and S2 within 1.5 points of 12.5% a year.
- **What would kill it:** On the same month-ends, a month rank IC below 0.036, or S2 below 11.5% a year after costs. For the week model, a rank IC below 0.028 (now 0.033). This is a "does no harm" test, because the reason for the change is that the model should use every finished day. If the numbers come out better, that is not proof that it is better.

Written on 22 December 2026, before the run.

## Result

_Filled in after the run._
