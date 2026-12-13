"""FRED / ALFRED macro series with full vintage history.

ALFRED returns every vintage of every observation with its ``realtime_start`` (the date
that value was first published). Using it means a backtest sees GDP, payrolls, CPI etc.
as first reported, not as later revised.
"""

from __future__ import annotations

import os

import pandas as pd
import requests

from claudetrade.data.schema import OBSERVATION_COLUMNS, end_of_day_utc

SOURCE = "alfred"
API = "https://api.stlouisfed.org/fred/series/observations"


def security_id(series_id: str) -> str:
    return f"MACRO:{series_id}"


def from_alfred_json(series_id: str, payload: dict) -> pd.DataFrame:
    obs = pd.DataFrame(payload["observations"])
    obs = obs[obs["value"] != "."]  # FRED's missing-value marker
    out = pd.DataFrame(
        {
            "security_id": security_id(series_id),
            "field": "value",
            "effective_at": pd.to_datetime(obs["date"]),
            "value": pd.to_numeric(obs["value"]),
            # Release time of day is not given; treat as known only at the end of that day.
            "available_at": pd.to_datetime(obs["realtime_start"]).map(end_of_day_utc),
            "source": SOURCE,
        }
    )
    return out[OBSERVATION_COLUMNS].reset_index(drop=True)


def from_market_json(series_id: str, payload: dict, lag_days: int = 1) -> pd.DataFrame:
    """Daily market quotes (T-bill yields, Moody's spreads, curve slopes). These are not
    revised, and ALFRED only keeps their vintages from 2005/2014, so the current series is
    used with availability set to the end of ``lag_days`` business days after the
    observation date (the quote itself is known at that day's close)."""
    obs = pd.DataFrame(payload["observations"])
    obs = obs[obs["value"] != "."]
    eff = pd.to_datetime(obs["date"])
    avail = (eff + pd.offsets.BDay(lag_days)).map(end_of_day_utc)
    out = pd.DataFrame(
        {
            "security_id": security_id(series_id),
            "field": "value",
            "effective_at": eff,
            "value": pd.to_numeric(obs["value"]),
            "available_at": avail,
            "source": "fred_market",
        }
    )
    return out[OBSERVATION_COLUMNS].reset_index(drop=True)


def _get(params: dict) -> dict:
    r = requests.get(API, params=params, timeout=60)
    if not r.ok:
        # Never let the URL (which carries the API key) reach logs or tracebacks.
        try:
            msg = r.json().get("error_message", "")
        except ValueError:
            msg = r.text[:200]
        raise RuntimeError(f"FRED {params.get('series_id')}: HTTP {r.status_code} {msg}")
    return r.json()


def fetch(
    series_ids: list[str], api_key: str | None = None, market: bool = False
) -> pd.DataFrame:
    """Vintage (first-release-aware) history by default; ``market=True`` for daily market
    quotes that have no meaningful vintages (see ``from_market_json``)."""
    key = api_key or os.environ.get("FRED_API_KEY")
    if not key:
        raise RuntimeError("FRED_API_KEY is not set. Add it as an environment secret.")
    frames = []
    for sid in series_ids:
        params = {"series_id": sid, "api_key": key, "file_type": "json"}
        if market:
            frames.append(from_market_json(sid, _get(params)))
        else:
            params.update(realtime_start="1776-07-04", realtime_end="9999-12-31")
            frames.append(from_alfred_json(sid, _get(params)))
    return pd.concat(frames, ignore_index=True)
