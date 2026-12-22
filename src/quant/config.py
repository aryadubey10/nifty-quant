"""Settings. `Config` is read-only; use `with_values` to get a changed copy."""
from __future__ import annotations

import copy
import hashlib
import json
import tomllib
from datetime import date
from pathlib import Path
from types import SimpleNamespace


def parse_date(iso: str) -> date:
    return date.fromisoformat(iso)


class Config:
    def __init__(self, raw: dict):
        self._raw = copy.deepcopy(raw)
        for name, section in self._raw.items():
            setattr(self, name, SimpleNamespace(**section))

    @staticmethod
    def load(path: Path | str = "config/default.toml") -> "Config":
        return Config(tomllib.loads(Path(path).read_text()))

    def with_values(self, changes: dict[str, object]) -> "Config":
        """`cfg.with_values({"portfolio.n_hold": 5})`. Unknown names raise KeyError."""
        raw = copy.deepcopy(self._raw)
        for dotted, value in changes.items():
            *path, leaf = dotted.split(".")
            node = raw
            for part in path:
                node = node[part]
            if leaf not in node:
                raise KeyError(dotted)
            node[leaf] = value
        return Config(raw)

    def put_back(self, old: dict) -> "Config":
        """These settings with every value that `old` names put back. A setting newer than `old` stays as it is now."""
        def over(now: dict, then: dict) -> dict:
            return {k: over(v, then[k]) if isinstance(v, dict) and k in then else then.get(k, v) for k, v in now.items()}
        return Config(over(self._raw, old))

    def model_params(self, horizon: str) -> dict:
        return dict(self._raw["model"][horizon])

    def to_dict(self) -> dict:
        return copy.deepcopy(self._raw)

    def hash(self) -> str:
        text = json.dumps(self._raw, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()

    @property
    def dev_end(self) -> date:
        return parse_date(self.data.dev_end)

    @property
    def holdout(self) -> tuple[date, date]:
        return parse_date(self.data.holdout_start), parse_date(self.data.holdout_end)
