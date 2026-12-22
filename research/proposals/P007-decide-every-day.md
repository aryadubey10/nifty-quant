# P007: let S2 decide every day

- **Idea, in one sentence:** S2 chooses its shares again after every close, not only at month-ends, with the same month model and the same rule of keeping a share while it ranks 20 or better.
- **Why it might work, with a source:** A share whose rank collapses is sold the next morning, not up to a month later. Against it: each swap of a ₹12,000 position costs about 0.5%. Novy-Marx and Velikov found that few strategies that swap more than half their holdings a month still earn anything after costs, and that being stricter about buying than about keeping is the best way to cut costs, which is what "keep while ranked 20" does ([NBER 20721](https://www.nber.org/papers/w20721)).
- **Exact change:** `--set portfolio.decide=day`, on top of whatever P006 decides
- **Trials it will use:** 1
- **What I expect:** Two to four times as many trades, and 1 to 3 points a year less than deciding at month-ends.
- **What would kill it:** It must beat the month-end version by at least 1 point a year after costs, with a worst fall no more than 2 points deeper. Otherwise month-ends stay the plan's choice. Deciding daily can still be watched on paper.

Written on 22 December 2026, before the run.

## Result

Run on 22 December 2026, on 2015 to 2021, with the every-day learning of P006.

| | Deciding at month-ends | Deciding every day |
|---|---|---|
| S2, a year | **16.1%** | 7.5% |
| S2, worst fall | 19% | 22% |
| S2, trades | 195 | 821 |
| S2, charges on ₹1,20,000 | ₹9,131 | ₹33,882 |

**Killed.** It had to win by 1 point a year and lost by more than 8. I expected a loss of 1 to 3 points, so trading often is even more costly than I thought. The direction was right: four times the trades, nearly four times the charges. On corrected prices (see P006) it is 5.4% against 16.8%. Month-ends stay the plan's choice. `portfolio.decide=day` still works in the simulator and on paper, to watch the cost of impatience.
