"""S002: trend-timing overlay with macro confirmation.

Pre-registration: ``research/ideas/S002.md``. Risk off (all cash) when the instrument's
total-return index is below its moving average **and** the macro confirmation says
conditions are deteriorating; otherwise fully invested. Every input is read through
``PITStore`` at ``as_of`` = end of the decision day.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore

UNRATE = "MACRO:UNRATE"
CREDIT = "MACRO:BAA10Y"
UNRATE_WINDOW = 12  # months
CREDIT_WINDOW = 252  # trading days
MACROS = ("none", "unrate", "credit")


def price_bad(level: pd.Series, sma: int) -> bool | None:
    """True if the last level is below the mean of the last ``sma`` levels (incl. today).
    None if there is not enough history to judge."""
    level = level.dropna()
    if len(level) < sma:
        return None
    return bool(level.iloc[-1] < level.iloc[-sma:].mean())


def macro_bad(values: pd.Series, window: int) -> bool | None:
    """True if the latest value is above the mean of the last ``window`` values."""
    values = values.dropna()
    if len(values) < window:
        return None
    return bool(values.iloc[-1] > values.iloc[-window:].mean())


@dataclass
class TrendTiming:
    """Long ``instruments`` (fixed weights summing to ≤ 1) when risk on, cash when off.

    ``signal_id`` is the security whose total-return index drives the price trend. If
    ``signal_ids`` is given instead, the trend is on their equal-weight index (used for the
    secondary EW-universe overlay)."""

    weights: dict[str, float]
    signal_id: str | None = "YF:SPY"
    sma: int = 200
    macro: str = "none"
    signal_ids: list[str] | None = None

    def __post_init__(self):
        if self.macro not in MACROS:
            raise ValueError(f"macro must be one of {MACROS}")
        self.last_state: dict = {}

    def _level(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        local = as_of.tz_convert("America/New_York").tz_localize(None).normalize()
        start = local - pd.Timedelta(days=int(self.sma * 1.5) + 30)
        ids = self.signal_ids if self.signal_ids is not None else [self.signal_id]
        r = pit.total_returns(as_of, ids, start=start)
        if r.empty:
            return pd.Series(dtype=float)
        ew = r.mean(axis=1, skipna=True).dropna()
        return (1 + ew).cumprod()

    def _macro_bad(self, as_of: pd.Timestamp, pit: PITStore) -> bool | None:
        if self.macro == "none":
            return True
        sid, window = (UNRATE, UNRATE_WINDOW) if self.macro == "unrate" else (CREDIT, CREDIT_WINDOW)
        o = pit.get_observations(as_of, fields=["value"], ids=[sid])
        return macro_bad(o.set_index("effective_at")["value"].sort_index(), window)

    def risk_off(self, as_of: pd.Timestamp, pit: PITStore) -> bool:
        pb = price_bad(self._level(as_of, pit), self.sma)
        if not pb:  # None (no history yet) or trend intact → stay invested
            self.last_state = {"price_bad": pb, "macro_bad": None, "risk_off": False}
            return False
        mb = self._macro_bad(as_of, pit)
        off = bool(mb)  # missing macro history → no confirmation → stay invested
        self.last_state = {"price_bad": pb, "macro_bad": mb, "risk_off": off}
        return off

    def target(self, as_of: pd.Timestamp, pit: PITStore) -> pd.Series:
        if self.risk_off(as_of, pit):
            return pd.Series(dtype=float)
        return pd.Series(self.weights, dtype=float)


def cash_rate_series(pit: PITStore, as_of: pd.Timestamp, sid: str = "MACRO:DTB3") -> pd.Series:
    """Daily annual cash yield (decimal) indexed by trading date, using the previous
    observation (so the rate applied on day d was known before d's open)."""
    o = pit.get_observations(as_of, fields=["value"], ids=[sid])
    s = o.set_index("effective_at")["value"].sort_index() / 100.0
    return s.shift(1).dropna().astype(np.float64)
