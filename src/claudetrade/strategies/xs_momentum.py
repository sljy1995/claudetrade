"""S005: cross-sectional momentum across equity markets.

Pre-registration: ``research/ideas/S005.md``. At each decision date, score each market by its
total return from t − lookback to t − skip trading days (PIT, known at ``as_of``) and hold
the top ``n`` at equal weight, fully invested.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore


def momentum_scores(r: pd.DataFrame, lookback: int, skip: int) -> pd.Series:
    """Total return of daily returns r_{t-lookback+1} .. r_{t-skip} for each column, i.e.
    P[t-skip] / P[t-lookback] - 1 (needs lookback + 1 rows)."""
    out = {}
    for c in r.columns:
        x = r[c].dropna()
        if len(x) < lookback + 1:
            continue
        win = x.iloc[-lookback : len(x) - skip] if skip else x.iloc[-lookback:]
        out[c] = float(np.prod(1 + win.to_numpy()) - 1)
    return pd.Series(out, dtype=float)


def top_n(scores: pd.Series, n: int) -> list[str]:
    """Highest ``n`` scores; ties broken by id."""
    s = scores.sort_index(kind="mergesort").sort_values(ascending=False, kind="mergesort")
    return list(s.index[:n])


@dataclass
class CrossSectionalMomentum:
    ids: list[str]
    lookback: int = 252
    skip: int = 21
    n: int = 6

    def __post_init__(self):
        if not 0 <= self.skip < self.lookback:
            raise ValueError("need 0 <= skip < lookback")
        self.last_scores = pd.Series(dtype=float)

    def target(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        local = as_of.tz_convert("America/New_York").tz_localize(None).normalize()
        start = local - pd.Timedelta(days=int(self.lookback * 1.6) + 30)
        r = pit.total_returns(as_of, self.ids, start=start)
        if r.empty:
            return pd.Series(dtype=float)
        s = momentum_scores(r, self.lookback, self.skip)
        self.last_scores = s
        if len(s) < self.n:
            return pd.Series(dtype=float)
        held = top_n(s, self.n)
        return pd.Series(1.0 / len(held), index=held)
