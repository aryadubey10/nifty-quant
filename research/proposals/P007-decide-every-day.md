# P007: let S2 decide every day

- **Idea, in one sentence:** S2 chooses its shares again after every close, not only at month-ends, with the same month model and the same rule of keeping a share while it ranks 20 or better.
- **Why it might work, with a source:** A share whose rank collapses is sold the next morning, not up to a month later. Against it: each swap of a ₹12,000 position costs about 0.5%. Novy-Marx and Velikov found that few strategies that swap more than half their holdings a month still earn anything after costs, and that being stricter about buying than about keeping is the best way to cut costs, which is what "keep while ranked 20" does ([NBER 20721](https://www.nber.org/papers/w20721)).
- **Exact change:** `--set portfolio.decide=day`, on top of whatever P006 decides
- **Trials it will use:** 1
- **What I expect:** Two to four times as many trades, and 1 to 3 points a year less than deciding at month-ends.
- **What would kill it:** It must beat the month-end version by at least 1 point a year after costs, with a worst fall no more than 2 points deeper. Otherwise month-ends stay the plan's choice. Deciding daily can still be watched on paper.

Written on 22 December 2026, before the run.

## Result

_Filled in after the run._
