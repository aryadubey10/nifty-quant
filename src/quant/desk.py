"""The desk: what each bot has to say about one day, worked out in code.

The "Grok bots" post ran six chat bots in a group chat. Here every line that contains a
number comes from this file, so nothing can be made up. Claude Code or Grok then adds the
one thing code can't do, which is reading the news (`why.md`), and may only suggest
skipping an order.
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from .bear import Bear, Objection
from .config import Config
from .files import write_json, write_text
from .scout import Scan, scan
from .store import Market


@dataclass(frozen=True)
class Line:
    who: str        # Scout, Filter, Model, Bear, Risk or Clerk
    text: str


@dataclass(frozen=True)
class DeskDay:
    scan: Scan
    bears: dict[str, list[Objection]]
    chat: list[Line]


def rupees(x: float) -> str:
    return f"₹{x / 1e7:,.0f} crore" if x >= 1e7 else f"₹{x:,.0f}"


def desk_day(m: Market, i: int, members: Sequence[str], scores: pd.Series, errors: pd.Series, bear: Bear,
             cfg: Config) -> DeskDay:
    found = scan(m, i, members, cfg)
    top = sorted(scores.index, key=lambda c: (-scores[c], c))[:cfg.portfolio.n_hold]
    bears = {c: bear.objections(i, c, members, scores.get(c), errors.get(c)) for c in scores.index}
    chat = [Line("Scout", _scout_line(found)), Line("Filter", " → ".join(f"{n} {k}" for k, n in found.funnel) + ".")]
    if top:
        chat.append(Line("Model", f"Best month scores: {', '.join(top[:5])}. "
                                  f"{sum(abs(scores[c]) > errors[c] for c in scores.index)} of {len(scores)} scores are "
                                  "bigger than their own error."))
        worst = max(top, key=lambda c: (sum(o.serious for o in bears[c]), bears[c][0].nearness))
        chat.append(Line("Bear", f"{worst}: " + "; ".join(o.text for o in bears[worst][:3]) + "."))
    up = m.last_close[i, m.col["NIFTYBEES"]] > bear.sma200[i, m.col["NIFTYBEES"]]
    chat.append(Line("Risk", "NIFTYBEES is above its 200-day average, so S2 may be fully invested." if up else
                     f"NIFTYBEES is below its 200-day average, so S2 invests {cfg.portfolio.regime_exposure:.0%}."))
    return DeskDay(found, bears, chat)


def _scout_line(s: Scan) -> str:
    if not s.flags:
        return "Nothing unusual today."
    parts = [f"{f.cid} {f.move:+.1%} on {f.volume_ratio:.1f}x its normal volume ({rupees(f.value)})" for f in s.flags[:4]]
    more = f", and {len(s.flags) - 4} more" if len(s.flags) > 4 else ""
    return "; ".join(parts) + more + "."


def brief(day: date, d: DeskDay, ranks: pd.DataFrame, orders: list[dict], warnings: list[str], status: str) -> str:
    """The morning brief, as Markdown."""
    out = [f"# Brief for {day}", "", f"The 1-month ranking is **{status}**. This is a report, not advice.", "", "## Scout", "",
           _scout_line(d.scan), "", "| Check | Left |", "|---|---|", *[f"| {k} | {n} |" for k, n in d.scan.funnel], "",
           "## Ten best month ranks, and the case against each", "", "| Rank | Company | Close | Three objections |",
           "|---|---|---|---|"]
    for r in ranks.head(10).itertuples():
        why = "<br>".join(("**Serious:** " if o.serious else "Watch: ") + o.text for o in d.bears[r.symbol][:3])
        out.append(f"| {r.rank_1m} | {r.symbol} | {r.close:,.2f} | {why} |")
    out += ["", "## Paper orders", ""]
    out += [f"- {o['side']} {o['qty']} {o['symbol']}, limit {o['limit']:,.1f} (attempt {o['attempt']})" for o in orders] or ["None."]
    if warnings:
        out += ["", "## Warnings", "", *[f"- {w}" for w in warnings]]
    return "\n".join([*out, ""])


def write_desk(root: Path, day: date, d: DeskDay, ranks: pd.DataFrame, orders: list[dict], warnings: list[str],
               status: str) -> Path:
    folder = root / f"desk/{day}"
    write_text(folder / "brief.md", brief(day, d, ranks, orders, warnings, status))
    write_text(folder / "chat.jsonl", "".join(json.dumps({"who": x.who, "text": x.text}, ensure_ascii=False) + "\n" for x in d.chat))
    ask = [f.cid for f in d.scan.flags] + [o["symbol"] for o in orders if o["side"] == "BUY"]
    write_json(folder / "why_request.json", {
        "day": day.isoformat(), "companies": list(dict.fromkeys(ask)),
        "question": "What public news explains the unusual move, or could make this buy a mistake?",
        "rules": ["Give a link and a date for every claim.", "Write 'nothing found' when you find nothing.",
                  "You may suggest skipping an order. You may not add a share or raise a quantity."],
        "write_to": f"desk/{day}/why.md"})
    return folder / "brief.md"
