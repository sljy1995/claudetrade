"""S006: macro-sensitivity sector rotation.

Pre-registration: ``research/ideas/S006.md``. At each decision date, from data known at
``as_of``: estimate each sector's sensitivity (trailing weekly OLS of its return minus the
equal-weight sector return on changes in the 10y yield, the Baa spread and log oil), score
it by the relative return those sensitivities imply if the factors' recent M-week trends
continue, and hold the top ``k`` at equal weight. ``signal="momentum"`` is the
pre-registered confound proxy: top ``k`` by total return over the same M weeks.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore

FACTORS = {"MACRO:DGS10": "dy10", "MACRO:BAA10Y": "dspread", "MACRO:DCOILWTICO": "dlogoil"}
OIL_FLOOR = 1.0
MIN_WEEKS = 52  # sensitivities use up to `window` completed weeks, at least this many


def weekly_last(s: pd.Series, t: pd.Timestamp) -> pd.Series:
    """Last observation of each Friday-ending week, completed weeks only (label <= t)."""
    w = s.dropna().resample("W-FRI").last().dropna()
    return w[w.index <= t]


def factor_changes(levels: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=levels.index)
    out["dy10"] = levels["MACRO:DGS10"].diff()
    out["dspread"] = levels["MACRO:BAA10Y"].diff()
    out["dlogoil"] = np.log(levels["MACRO:DCOILWTICO"].clip(lower=OIL_FLOOR)).diff()
    return out


def sensitivities(rel: pd.DataFrame, f: pd.DataFrame, window: int) -> pd.DataFrame:
    """OLS betas (rows: sector, columns: factor) of relative weekly returns on factor
    changes over the last ``window`` common weeks (at least MIN_WEEKS)."""
    j = rel.join(f, how="inner").dropna()
    j = j.iloc[-window:]
    if len(j) < MIN_WEEKS:
        return pd.DataFrame()
    X = np.column_stack([np.ones(len(j)), j[f.columns].to_numpy()])
    B, *_ = np.linalg.lstsq(X, j[rel.columns].to_numpy(), rcond=None)
    return pd.DataFrame(B[1:].T, index=rel.columns, columns=f.columns)


def top_k(scores: pd.Series, k: int) -> list[str]:
    s = scores.sort_index(kind="mergesort").sort_values(ascending=False, kind="mergesort")
    return list(s.index[:k])


@dataclass
class MacroSensitivityRotation:
    ids: list[str]
    trend_weeks: int = 26
    k: int = 4
    window: int = 156
    signal: str = "macro"  # or "momentum" (confound proxy)

    def __post_init__(self):
        if self.signal not in ("macro", "momentum"):
            raise ValueError("signal must be 'macro' or 'momentum'")
        self.last_scores = pd.Series(dtype=float)

    def scores(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        t = as_of.tz_convert("America/New_York").tz_localize(None).normalize()
        weeks = self.window + self.trend_weeks + 10
        start = t - pd.Timedelta(weeks=weeks)
        r = pit.total_returns(as_of, self.ids, start=start)
        if r.empty:
            return pd.Series(dtype=float)
        idx = pd.DataFrame({c: weekly_last((1 + r[c].fillna(0.0)).cumprod(), t) for c in r})
        wr = idx.pct_change().iloc[1:]
        if self.signal == "momentum":
            if len(wr) < self.trend_weeks:
                return pd.Series(dtype=float)
            return (1 + wr.iloc[-self.trend_weeks :]).prod() - 1
        o = pit.get_observations(as_of, fields=["value"], ids=list(FACTORS))
        if o.empty:
            return pd.Series(dtype=float)
        lv = o.pivot_table(index="effective_at", columns="security_id", values="value")
        lv.index = pd.DatetimeIndex(lv.index)
        lv = lv[lv.index >= start - pd.Timedelta(weeks=2)]
        if any(c not in lv for c in FACTORS):
            return pd.Series(dtype=float)
        lw = pd.DataFrame({c: weekly_last(lv[c], t) for c in FACTORS})
        f = factor_changes(lw).iloc[1:]
        rel = wr.sub(wr.mean(axis=1), axis=0)
        beta = sensitivities(rel, f, self.window)
        if beta.empty or len(f) < self.trend_weeks:
            return pd.Series(dtype=float)
        trend = f.iloc[-self.trend_weeks :].mean()
        return beta.mul(trend, axis=1).sum(axis=1)

    def target(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        s = self.scores(as_of, pit).dropna()
        self.last_scores = s
        if len(s) < self.k:
            return pd.Series(dtype=float)
        held = top_k(s, self.k)
        return pd.Series(1.0 / len(held), index=held)
