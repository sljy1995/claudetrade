"""S001: risk-adjusted cross-sectional momentum with an optional trend gate.

Pre-registration: ``research/ideas/S001.md``. Every input is read through ``PITStore`` with
``as_of`` = end of the decision day, so nothing after the decision close is visible.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore
from claudetrade.data.universe import Universe

SKIP = 21  # most recent month skipped (short-term reversal)
VOL_WINDOW = 63  # weighting vol
SMA_WINDOW = 200  # trend gate
NAME_CAP = 0.10
SECTOR_CAP = 0.30


def _calendar_lookback(trading_days: int) -> pd.Timedelta:
    return pd.Timedelta(days=int(trading_days * 1.5) + 15)


def momentum_scores(r: pd.DataFrame, lookback: int, risk_adjusted: bool = True) -> pd.Series:
    """Score per name from a daily total-return frame ending at the decision day.

    Window: the ``lookback`` days ending ``SKIP`` days before the last row. Names need a
    complete window (no missing returns) to be scored.
    """
    if len(r) < lookback + SKIP:
        return pd.Series(dtype=float)
    win = r.iloc[-(lookback + SKIP) : -SKIP] if SKIP else r.iloc[-lookback:]
    ok = win.notna().all()
    win = win.loc[:, ok]
    if win.empty:
        return pd.Series(dtype=float)
    total = (1 + win).prod() - 1
    if not risk_adjusted:
        return total
    vol = win.std(ddof=1) * np.sqrt(252)
    return (total / vol.replace(0, np.nan)).dropna()


def cap_weights(w: pd.Series, groups: pd.Series | None, name_cap: float, group_cap: float):
    """Apply a per-name cap and a per-group cap, redistributing excess pro rata to names
    with room. Whatever cannot be placed stays in cash (sum ≤ 1)."""
    w = w.copy().astype(float)
    for _ in range(100):
        changed = False
        over = w > name_cap + 1e-12
        if over.any():
            w[over] = name_cap
            changed = True
        if groups is not None:
            g = groups.reindex(w.index).fillna("Unknown")
            gs = w.groupby(g).sum()
            for grp in gs[gs > group_cap + 1e-12].index:
                m = g == grp
                w[m] *= group_cap / w[m].sum()
                changed = True
        deficit = 1.0 - w.sum()
        if deficit > 1e-9:
            room = pd.Series(name_cap, index=w.index) - w
            if groups is not None:
                g = groups.reindex(w.index).fillna("Unknown")
                groom = group_cap - w.groupby(g).sum()
                room = np.minimum(room, g.map(groom).clip(lower=0))
            room = room.clip(lower=0)
            if room.sum() > 1e-9:
                add = np.minimum(room, w / w.sum() * deficit if w.sum() > 0 else room)
                if add.sum() > 1e-9:
                    w = w + add
                    changed = True
        if not changed:
            break
    return w


@dataclass
class RiskAdjustedMomentum:
    universe: Universe
    lookback: int = 252
    top_q: float = 0.2
    gate: bool = False
    sectors: dict[str, str] = field(default_factory=dict)
    risk_adjusted: bool = True  # False → plain momentum (factor proxy)
    inverse_vol: bool = True  # False → equal weight
    caps: bool = True

    def _returns(self, as_of: pd.Timestamp, pit: PITStore) -> pd.DataFrame:
        need = max(self.lookback + SKIP + 5, SMA_WINDOW + 5, VOL_WINDOW + 5)
        local = as_of.tz_convert("America/New_York").tz_localize(None).normalize()
        members = self.universe.members(as_of)
        r = pit.total_returns(as_of, members, start=local - _calendar_lookback(need))
        return r

    def target(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        r = self._returns(as_of, pit)
        if r.empty:
            return pd.Series(dtype=float)
        # only names that traded on the decision day
        r = r.loc[:, r.iloc[-1].notna()]
        if self.gate and not self.trend_on(r):
            return pd.Series(dtype=float)
        scores = momentum_scores(r, self.lookback, self.risk_adjusted)
        if scores.empty:
            return pd.Series(dtype=float)
        n = int(np.ceil(self.top_q * len(scores)))
        chosen = scores.sort_values(ascending=False).index[:n]
        if self.inverse_vol:
            vol = r[chosen].iloc[-VOL_WINDOW:].std(ddof=1)
            inv = 1 / vol.replace(0, np.nan)
            w = (inv / inv.sum()).dropna()
        else:
            w = pd.Series(1.0 / len(chosen), index=chosen)
        if self.caps:
            groups = pd.Series(self.sectors) if self.sectors else None
            w = cap_weights(w, groups, NAME_CAP, SECTOR_CAP)
        return w[w > 0]

    @staticmethod
    def trend_on(r: pd.DataFrame) -> bool:
        """Equal-weight index of names with returns each day, vs its 200-day SMA."""
        ew = r.mean(axis=1, skipna=True).fillna(0.0)
        level = (1 + ew).cumprod()
        if len(level) < SMA_WINDOW:
            return True  # not enough history to judge; no timing signal
        return bool(level.iloc[-1] >= level.iloc[-SMA_WINDOW:].mean())
