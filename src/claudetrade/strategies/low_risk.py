"""S003: low-risk sector allocation (betting against beta across sector ETFs).

Pre-registration: ``research/ideas/S003.md``. At each decision date, rank the universe by a
risk measure computed from point-in-time total returns known at ``as_of`` and hold the
``k`` lowest-risk names at equal weight, fully invested.

- ``vol``: stdev of the last ``vol_window`` daily total returns.
- ``beta``: Frazzini–Pedersen style, β = ρ · σ_i / σ_m, with σ from the last
  ``vol_window`` daily returns, ρ from overlapping 3-day log returns over the last
  ``corr_window`` days (at least ``min_history``), shrunk toward 1:
  β ← shrink · β + (1 − shrink).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore

MEASURES = ("vol", "beta")


def risk_scores(
    r: pd.DataFrame,
    ids: list[str],
    measure: str,
    market_id: str = "YF:SPY",
    vol_window: int = 252,
    corr_window: int = 756,
    min_history: int = 252,
    shrink: float = 0.6,
) -> pd.Series:
    """Risk measure per eligible id from a wide daily total-return frame ending at the
    decision date. Ids with fewer than ``min_history`` returns are left out."""
    if measure not in MEASURES:
        raise ValueError(f"measure must be one of {MEASURES}")
    out = {}
    m = r[market_id].dropna() if measure == "beta" else None
    for sid in ids:
        if sid not in r:
            continue
        x = r[sid].dropna()
        if len(x) < min_history:
            continue
        sig = float(x.iloc[-vol_window:].std(ddof=1))
        if measure == "vol":
            out[sid] = sig
            continue
        j = pd.concat([x, m], axis=1, join="inner").dropna()
        if len(j) < min_history:
            continue
        lr3 = np.log1p(j).rolling(3).sum().dropna().iloc[-corr_window:]
        rho = float(lr3.iloc[:, 0].corr(lr3.iloc[:, 1]))
        sig_m = float(j.iloc[-vol_window:, 1].std(ddof=1))
        sig_i = float(j.iloc[-vol_window:, 0].std(ddof=1))
        beta = rho * sig_i / sig_m if sig_m > 0 else np.nan
        out[sid] = shrink * beta + (1 - shrink)
    return pd.Series(out, dtype=float).dropna()


def pick_lowest(scores: pd.Series, k: int) -> list[str]:
    """The ``k`` lowest scores; ties broken by id."""
    s = scores.sort_index(kind="mergesort").sort_values(kind="mergesort")
    return list(s.index[:k])


@dataclass
class LowRiskSectors:
    ids: list[str]
    measure: str = "vol"
    k: int = 3
    vol_window: int = 252
    corr_window: int = 756
    min_history: int = 252
    shrink: float = 0.6
    market_id: str = "YF:SPY"

    def __post_init__(self):
        if self.measure not in MEASURES:
            raise ValueError(f"measure must be one of {MEASURES}")
        self.last_scores = pd.Series(dtype=float)

    def scores(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        need = max(
            self.vol_window, self.min_history, self.corr_window if self.measure == "beta" else 0
        )
        local = as_of.tz_convert("America/New_York").tz_localize(None).normalize()
        start = local - pd.Timedelta(days=int(need * 1.5) + 30)
        ids = list(self.ids) + ([self.market_id] if self.measure == "beta" else [])
        r = pit.total_returns(as_of, sorted(set(ids)), start=start)
        if r.empty:
            return pd.Series(dtype=float)
        return risk_scores(
            r,
            self.ids,
            self.measure,
            self.market_id,
            self.vol_window,
            self.corr_window,
            self.min_history,
            self.shrink,
        )

    def target(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        s = self.scores(as_of, pit)
        self.last_scores = s
        if len(s) < self.k:
            return pd.Series(dtype=float)
        held = pick_lowest(s, self.k)
        return pd.Series(1.0 / len(held), index=held)
