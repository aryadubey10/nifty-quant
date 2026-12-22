"""Online ridge regression. It learns one batch at a time and never needs the old data again."""
from __future__ import annotations

import json
from datetime import date

import numpy as np


def decay_for(half_life_years: float, batches_per_year: int) -> float:
    """0 (or less) means an infinite half-life: every past batch counts the same."""
    return 1.0 if half_life_years <= 0 else 0.5 ** (1 / (half_life_years * batches_per_year))


class OnlineRidge:
    def __init__(self, k: int, lambda_rel: float, decay: float):
        self.k, self.lambda_rel, self.decay = k, float(lambda_rel), float(decay)
        self.A, self.b = np.zeros((k, k)), np.zeros(k)
        self.yy, self.n, self.batches = 0.0, 0.0, 0
        self._last: date | None = None

    def update(self, X: np.ndarray, y: np.ndarray, batch_date: date) -> None:
        """Learn one batch. A batch that is not newer than the last one is ignored."""
        if self._last is not None and batch_date <= self._last:
            return
        X, y = np.asarray(X, float), np.asarray(y, float)
        self.A = self.decay * self.A + X.T @ X
        self.b = self.decay * self.b + X.T @ y
        self.yy = self.decay * self.yy + float(y @ y)
        self.n = self.decay * self.n + len(y)
        self.batches += 1
        self._last = batch_date

    def _penalised(self) -> np.ndarray:
        lam = self.lambda_rel * np.trace(self.A) / self.k
        return self.A + max(lam, 1e-12) * np.eye(self.k)

    def weights(self) -> np.ndarray:
        return np.linalg.solve(self._penalised(), self.b)

    def score_error(self, X: np.ndarray) -> np.ndarray:
        """How unsure each score is (one standard error). Kronos gets this by drawing many
        possible futures; ridge regression has a formula for it."""
        w = self.weights()
        rss = max(self.yy - 2 * w @ self.b + w @ self.A @ w, 0.0)
        noise = rss / max(self.n - self.k, 1.0)
        S = np.linalg.solve(self._penalised(), np.asarray(X, float).T)
        return np.sqrt(np.maximum(noise * np.einsum("ij,ji->i", np.asarray(X, float), S), 0.0))

    def last_batch(self) -> date | None:
        return self._last

    def to_json(self) -> str:
        return json.dumps({"k": self.k, "lambda_rel": self.lambda_rel, "decay": self.decay, "A": self.A.tolist(),
                           "b": self.b.tolist(), "yy": self.yy, "n": self.n, "batches": self.batches,
                           "last": self._last.isoformat() if self._last else None})

    @staticmethod
    def from_json(text: str) -> "OnlineRidge":
        d = json.loads(text)
        m = OnlineRidge(d["k"], d["lambda_rel"], d["decay"])
        m.A, m.b = np.array(d["A"]), np.array(d["b"])
        m.yy, m.n, m.batches = d["yy"], d["n"], d["batches"]
        m._last = date.fromisoformat(d["last"]) if d["last"] else None
        return m
