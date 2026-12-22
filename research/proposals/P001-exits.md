# P001: stop loss and trailing stop

- **Idea, in one sentence:** Sell a share 6% below its cost, or 6% below its highest close once it has gained 12%.
- **Why it might work, with a source:** The “Grok bots” post used −6% and a trail after +12%. Cutting losses early may limit the damage from one bad share.
- **Exact change:** `--set exits.enabled=true`
- **Trials it used:** 1
- **What was expected, and what would kill it:** not written down before the run, so nothing is claimed here. From P006 on, fill this in first.

## Result, 22 December 2026

9.2% a year against 12.5%. Worst fall 12% against 20%. 372 trades against 252. **Off by default**, because the plan's aim is to beat holding the index, and this moves further from it. Switch it on in the simulator to see how it behaves.
