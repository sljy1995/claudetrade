"""S007: short-term reversal across sector and country ETFs.

Pre-registration: ``research/ideas/S007.md``. At each (weekly) decision date t, score each
ETF by its vol-scaled recent loss, score = −R / (σ·√L), where R is the total return from
t − L − 1 to t − 1 trading days (the last day is skipped) and σ is the standard deviation
of daily returns over the ``vol_window`` days ending at t. Hold the ``n`` highest scores
(largest vol-adjusted losers) at equal weight, fully invested.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore


def reversal_scores(r: pd.DataFrame, lookback: int, vol_window: int = 63, skip: int = 1):
    """−R/(σ√L) per column, from daily returns r (rows up to and including t).

    R compounds r over rows [−(lookback + skip), −skip); σ uses the last vol_window rows.
    A column needs max(vol_window, lookback + skip) + 1 non-missing rows."""
    need = max(vol_window, lookback + skip) + 1
    out = {}
    for c in r.columns:
        x = r[c].dropna().to_numpy()
        if len(x) < need:
            continue
        win = x[len(x) - lookback - skip : len(x) - skip]
        sig = float(np.std(x[-vol_window:], ddof=1))
        if not np.isfinite(sig) or sig <= 0:
            continue
        out[c] = -(float(np.prod(1 + win)) - 1) / (sig * np.sqrt(lookback))
    return pd.Series(out, dtype=float)


def top_n(scores: pd.Series, n: int) -> list[str]:
    """Highest ``n`` scores; ties broken by id."""
    s = scores.sort_index(kind="mergesort").sort_values(ascending=False, kind="mergesort")
    return list(s.index[:n])


@dataclass
class ShortTermReversal:
    ids: list[str]
    lookback: int = 5
    n: int = 5
    vol_window: int = 63
    skip: int = 1

    def __post_init__(self):
        if self.lookback < 1 or self.skip < 0 or self.vol_window < 2 or self.n < 1:
            raise ValueError("need lookback >= 1, skip >= 0, vol_window >= 2, n >= 1")
        self.last_scores = pd.Series(dtype=float)

    def target(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        local = as_of.tz_convert("America/New_York").tz_localize(None).normalize()
        span = max(self.vol_window, self.lookback + self.skip) + 1
        start = local - pd.Timedelta(days=int(span * 1.6) + 30)
        r = pit.total_returns(as_of, self.ids, start=start)
        if r.empty:
            return pd.Series(dtype=float)
        s = reversal_scores(r, self.lookback, self.vol_window, self.skip)
        self.last_scores = s
        if len(s) < self.n:
            return pd.Series(dtype=float)
        held = top_n(s, self.n)
        return pd.Series(1.0 / len(held), index=held)
