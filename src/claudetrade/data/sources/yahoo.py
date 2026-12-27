"""Yahoo Finance via yfinance. **Prototype data only**: no delisted securities (so every
result built on it is SURVIVORSHIP_BIASED) and occasional adjustment errors.

yfinance's ``Close`` (with ``auto_adjust=False``) is split-adjusted but not dividend-
adjusted, and its dividends are split-adjusted too. Back-adjusted levels embed future
information (splits not yet known), so we reconstruct **raw** as-traded prices and store
splits and dividends as separate actions; returns are then rebuilt point in time.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from claudetrade.data.schema import ACTION_COLUMNS, BAR_COLUMNS, eod_available_at

SOURCE = "yahoo"
FLAGS = {"SURVIVORSHIP_BIASED"}


def security_id(ticker: str) -> str:
    # Yahoo has no permanent identifier; tickers can be reused. Replace when a vendor
    # with permanent IDs is added.
    return f"YF:{ticker.upper()}"


def _is_clean_ratio(s: float, max_den: int = 10, tol: float = 1e-3) -> bool:
    """True for ordinary split ratios such as 2, 3/2, 1/10; False for the arbitrary
    price ratios Yahoo uses to encode spin-offs (e.g. DHR 2016-07-05: 1.319)."""
    for x in (s, 1.0 / s):
        for q in range(1, max_den + 1):
            if abs(x * q - round(x * q)) <= tol * q and round(x * q) >= 1:
                return True
    return False


def spinoff_double_counts(
    close: pd.Series, splits: pd.Series, divs: pd.Series, max_yield: float = 0.10
) -> list:
    """Ex-dates where Yahoo encodes one spin-off twice: as a price-ratio "split" *and* as a
    cash "dividend" equal to the spun-off shares' value. Counting both inflates that day's
    total return by the spin-off's value (DHR/Fortive 2016: a fake +39%).

    Flagged when a split and a dividend share an ex-date and either the split ratio is not
    an ordinary ratio or the dividend exceeds ``max_yield`` of the previous close. Yahoo's
    other spin-off encodings (split only, e.g. ABT/AbbVie 2013; dividend only, e.g.
    MDLZ/Kraft 2012) are value-consistent and left alone.
    """
    out = []
    prev = close.shift(1)
    for d in splits.index[(splits != 1.0) & (divs.reindex(splits.index).fillna(0.0) > 0)]:
        s = float(splits.loc[d])
        # prev close and dividend are both on the same (split-adjusted) basis here
        y = float(divs.loc[d]) / float(prev.loc[d]) if prev.loc[d] > 0 else np.inf
        if not _is_clean_ratio(s) or y > max_yield:
            out.append(d)
    return out


def from_yfinance_history(ticker: str, hist: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Convert one ticker's ``Ticker.history(auto_adjust=False, actions=True)`` frame into
    (bars, actions) tables with raw prices."""
    h = hist.copy()
    idx = pd.DatetimeIndex(h.index)
    h.index = (
        (idx.tz_convert("America/New_York") if idx.tz is not None else idx)
        .tz_localize(None)
        .normalize()
    )
    h = h[~h.index.duplicated(keep="last")].sort_index()

    splits = h.get("Stock Splits", pd.Series(0.0, index=h.index)).fillna(0.0)
    splits = splits.where(splits > 0, 1.0)
    # Factor converting split-adjusted values on date t to raw: product of ratios of all
    # splits with ex-date strictly after t.
    future = splits[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)
    raw_factor = future.to_numpy()

    sid = security_id(ticker)
    bars = pd.DataFrame(
        {
            "security_id": sid,
            "date": h.index,
            "open": h["Open"].to_numpy() * raw_factor,
            "high": h["High"].to_numpy() * raw_factor,
            "low": h["Low"].to_numpy() * raw_factor,
            "close": h["Close"].to_numpy() * raw_factor,
            "volume": h["Volume"].to_numpy() / raw_factor,
        }
    )
    bars = bars.dropna(subset=["open", "high", "low", "close"])
    bars["available_at"] = bars["date"].map(eod_available_at)
    bars["source"] = SOURCE

    actions = []
    for d, s in splits[splits != 1.0].items():
        actions.append((sid, d, "split", float(s)))
    divs = h.get("Dividends", pd.Series(0.0, index=h.index)).fillna(0.0)
    for d in spinoff_double_counts(h["Close"], splits, divs):
        divs.loc[d] = 0.0  # keep Yahoo's price-ratio "split"; the dividend double-counts
    for d, v in divs[divs > 0].items():
        actions.append((sid, d, "dividend", float(v) * float(future.loc[d])))
    act = pd.DataFrame(actions, columns=["security_id", "ex_date", "kind", "value"])
    # Conservative: an action is usable from its ex-date's open at the earliest; we use
    # the ex-date close, consistent with EOD bars.
    act["available_at"] = (
        pd.to_datetime(act["ex_date"]).map(eod_available_at)
        if len(act)
        else pd.Series(dtype="datetime64[ns, UTC]")
    )
    act["source"] = SOURCE
    bars["volume"] = np.round(bars["volume"]).astype("int64")
    return bars[BAR_COLUMNS].reset_index(drop=True), act[ACTION_COLUMNS].reset_index(drop=True)


def crypto_available_at(d) -> pd.Timestamp:
    """A crypto bar for UTC day ``d`` closes at 00:00 UTC on d+1; usable 15 minutes later."""
    return pd.Timestamp(pd.Timestamp(d).date(), tz="UTC") + pd.Timedelta(days=1, minutes=15)


def from_yfinance_crypto_history(
    ticker: str, hist: pd.DataFrame, last_complete: pd.Timestamp | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Convert a crypto ``Ticker.history`` frame (UTC daily bars, volume in quote currency)
    into (bars, actions). Unlike equities, bars are labelled by **UTC** date, not New York
    date: converting a 00:00 UTC timestamp to New York would label day D's bar as D-1 and
    make it look available ~28 hours before its close. Volume is converted to coin units.
    Bars after ``last_complete`` (default: yesterday UTC) are dropped: today's bar is still
    forming. Coins have no splits or dividends, so actions are empty."""
    h = hist.copy()
    idx = pd.DatetimeIndex(h.index)
    if idx.tz is None:
        raise ValueError(f"{ticker}: crypto history must be tz-aware (UTC)")
    h.index = idx.tz_convert("UTC").tz_localize(None).normalize()
    h = h[~h.index.duplicated(keep="last")].sort_index()
    if last_complete is None:
        last_complete = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(
            days=1
        )
    h = h[h.index <= pd.Timestamp(last_complete)]
    bars = pd.DataFrame(
        {
            "security_id": security_id(ticker),
            "date": h.index,
            "open": h["Open"].to_numpy(),
            "high": h["High"].to_numpy(),
            "low": h["Low"].to_numpy(),
            "close": h["Close"].to_numpy(),
            "volume": (h["Volume"] / h["Close"]).to_numpy(),
        }
    )
    bars = bars.dropna(subset=["open", "high", "low", "close"])
    bars["available_at"] = bars["date"].map(crypto_available_at)
    bars["source"] = SOURCE
    bars["volume"] = np.round(bars["volume"].fillna(0.0)).astype("int64")
    act = pd.DataFrame({c: [] for c in ACTION_COLUMNS})
    act["available_at"] = pd.to_datetime(act["available_at"], utc=True)
    act["ex_date"] = pd.to_datetime(act["ex_date"])
    act["value"] = act["value"].astype(float)
    return bars[BAR_COLUMNS].reset_index(drop=True), act[ACTION_COLUMNS]


def fetch(
    tickers: list[str], start: str, end: str | None = None, crypto: bool = False
) -> tuple[pd.DataFrame, pd.DataFrame]:
    import time

    import yfinance as yf

    all_bars, all_actions, failed = [], [], []
    for t in tickers:
        hist = pd.DataFrame()
        for attempt in range(4):  # Yahoo rate-limits bursts; back off and retry
            try:
                hist = yf.Ticker(t).history(start=start, end=end, auto_adjust=False, actions=True)
            except Exception:  # noqa: BLE001 - yfinance raises assorted errors on throttling
                hist = pd.DataFrame()
            if not hist.empty:
                break
            time.sleep(2**attempt)
        if hist.empty:
            failed.append(t)
            continue
        if crypto:
            last = pd.Timestamp(end) - pd.Timedelta(days=1) if end else None
            b, a = from_yfinance_crypto_history(t, hist, last)
        else:
            b, a = from_yfinance_history(t, hist)
        all_bars.append(b)
        all_actions.append(a)
    if failed:
        # Fail closed: a silently missing name changes the universe.
        raise RuntimeError(f"No data returned for {failed}")
    return pd.concat(all_bars, ignore_index=True), pd.concat(all_actions, ignore_index=True)
