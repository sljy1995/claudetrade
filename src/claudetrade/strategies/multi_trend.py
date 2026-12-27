"""S004: trend timing across many equity markets.

Pre-registration: ``research/ideas/S004.md``. Each market gets a slot (equal or inverse-vol);
a slot is invested when that market's own trend is up and held in cash (T-bills) when it is
down. Every input is read through ``PITStore`` at ``as_of`` = end of the decision day.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore

SIGNALS = ("sma", "tsmom", "all_on")
WEIGHTINGS = ("equal", "invvol")
CASH_ID = "MACRO:DTB3"


def trend_up(
    r: pd.Series, signal: str, sma: int = 200, lookback: int = 252, cash_daily=None
) -> bool:
    """Trend state of one market from its daily total returns (ending at the decision date).
    Not enough history → True (stay invested)."""
    r = r.dropna()
    if signal == "all_on":
        return True
    if signal == "sma":
        if len(r) < sma:
            return True
        level = (1 + r).cumprod()
        return bool(level.iloc[-1] > level.iloc[-sma:].mean())
    if signal == "tsmom":
        if len(r) < lookback:
            return True
        x = r.iloc[-lookback:]
        ret = float(np.prod(1 + x.to_numpy()) - 1)
        hurdle = 0.0
        if cash_daily is not None:
            c = cash_daily.reindex(x.index).ffill().fillna(0.0)
            hurdle = float(np.prod(1 + c.to_numpy()) - 1)
        return ret > hurdle
    raise ValueError(f"signal must be one of {SIGNALS}")


def slot_weights(r: pd.DataFrame, ids: list[str], weighting: str, vol_window: int = 252):
    if weighting == "equal":
        return pd.Series(1.0 / len(ids), index=ids)
    if weighting == "invvol":
        v = r[ids].iloc[-vol_window:].std(ddof=1)
        inv = 1.0 / v.replace(0.0, np.nan)
        inv = inv.fillna(inv.mean()) if inv.notna().any() else pd.Series(1.0, index=ids)
        return inv / inv.sum()
    raise ValueError(f"weighting must be one of {WEIGHTINGS}")


@dataclass
class MultiMarketTrend:
    ids: list[str]
    signal: str = "sma"
    weighting: str = "equal"
    sma: int = 200
    lookback: int = 252
    vol_window: int = 252
    periods_per_year: int = 252  # cash hurdle accrual (365 for crypto calendar days)
    # bars of history before a market is eligible (default 21 keeps the original > 20 rule);
    # tsmom also waits for ``lookback`` bars when min_history > 21 (crypto, S008)
    min_history: int = 21

    def __post_init__(self):
        if self.signal not in SIGNALS:
            raise ValueError(f"signal must be one of {SIGNALS}")
        if self.weighting not in WEIGHTINGS:
            raise ValueError(f"weighting must be one of {WEIGHTINGS}")
        self.last_state: dict[str, bool] = {}

    def _cash_daily(self, as_of, pit: PITStore) -> pd.Series | None:
        if self.signal != "tsmom":
            return None
        o = pit.get_observations(as_of, fields=["value"], ids=[CASH_ID])
        if o.empty:
            return None
        s = (
            o.set_index("effective_at")["value"].sort_index().astype(float)
            / 100.0
            / self.periods_per_year
        )
        return s.shift(1).dropna()  # rate applied on day d known before d (as the engine)

    def target(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        need = max(self.sma, self.lookback, self.vol_window)
        local = as_of.tz_convert("America/New_York").tz_localize(None).normalize()
        start = local - pd.Timedelta(days=int(need * 1.6) + 30)
        r = pit.total_returns(as_of, self.ids, start=start)
        if r.empty:
            return pd.Series(dtype=float)
        need_hist = self.min_history
        if self.min_history > 21 and self.signal == "tsmom":
            need_hist = max(self.min_history, self.lookback)
        ids = [i for i in self.ids if i in r and r[i].notna().sum() >= need_hist]
        if not ids:
            return pd.Series(dtype=float)
        w = slot_weights(r, ids, self.weighting, self.vol_window)
        cash = self._cash_daily(as_of, pit)
        if cash is not None:
            idx = pd.DatetimeIndex(cash.index)
            cash.index = (idx.tz_convert(None) if idx.tz is not None else idx).normalize()
        state = {i: trend_up(r[i], self.signal, self.sma, self.lookback, cash) for i in ids}
        self.last_state = state
        return w[[i for i in ids if state[i]]]
