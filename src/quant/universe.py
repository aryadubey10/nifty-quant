"""Who was in the index, month by month."""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date
from pathlib import Path


class Universe:
    def __init__(self, snapshot_csv: Path | str, max_age_days: int = 45):
        self.name = Path(snapshot_csv).stem
        self._max_age = max_age_days
        months: dict[tuple[int, int], list[str]] = defaultdict(list)
        self._dates: dict[tuple[int, int], date] = {}
        with open(snapshot_csv, newline="") as f:
            for r in csv.DictReader(f):
                if r["is_extra"] == "True":
                    continue
                if not r["isin"]:
                    raise ValueError(f"{r['symbol']} on {r['date']} has no ISIN and is not an extra line")
                d = date.fromisoformat(r["date"])
                months[(d.year, d.month)].append(r["current_symbol"])
                self._dates[(d.year, d.month)] = d
        self._months = {k: sorted(set(v)) for k, v in months.items()}
        self.first, self.last = min(self._months), max(self._months)

    def members(self, t: date) -> list[str]:
        """Members in the snapshot for t's month. Extras such as DVR lines are left out."""
        key = (t.year, t.month)
        if key in self._months:
            return list(self._months[key])
        if key < self.first:
            raise ValueError(f"membership starts in {self.first[0]}-{self.first[1]:02d}")
        age = (t - self._dates[self.last]).days
        if age > self._max_age:
            raise ValueError(f"the newest membership list is {age} days old. Run `quant universe update`.")
        return list(self._months[self.last])

    def everyone(self) -> list[str]:
        return sorted({c for m in self._months.values() for c in m})

    def months(self) -> list[tuple[int, int]]:
        return sorted(self._months)


def compare(old_csv: Path | str, new_csv: Path | str) -> list[str]:
    """Differences in months both files cover. An update must not rewrite the past silently."""
    old, new = Universe(old_csv), Universe(new_csv)
    out = []
    for key in old.months():
        if key == old.last:          # the newest month may have been a part month
            continue
        a, b = set(old._months[key]), set(new._months.get(key, []))
        if a != b:
            out.append(f"{key[0]}-{key[1]:02d}: gone {sorted(a - b)}, new {sorted(b - a)}")
    return out
