# P002: candle shapes, day model

- **Idea, in one sentence:** Add four features that describe whole candles: where the close sits in the day's range, body, opening gap and range.
- **Why it might work, with a source:** Kronos reads all of open, high, low, close and volume, not only the close.
- **Exact change:** `--horizon 1d --set model.features=candle13`
- **Trials it used:** 1
- **What was expected, and what would kill it:** not written down before the run, so nothing is claimed here. From P006 on, fill this in first.

## Result, 22 December 2026

Rank IC 0.0343 against 0.0345. **Killed.**
