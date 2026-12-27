"""Effective number of trials (N_eff) across all strategies, in one place.

RESEARCH.md §3 (owner rule, 2026-12-15): the DSR's N is N_eff from clustering the CAPM-
residual active returns of **every** grid trial logged so far, each against its strategy's
pre-registered market, at ρ > 0.7. Earlier runners each kept their own copy of the
strategy → market mapping (S006 critic finding 4). This module is the single mapping, and
it fails loudly when a strategy with grid trials has no entry, so a new runner can't
silently drop earlier strategies.

Strategies trade on different calendars (US equity sessions vs crypto calendar days), so
``weekly_active_matrix`` sums each residual to Friday-ending weeks before clustering.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from claudetrade.backtest import metrics as M

# strategy → (benchmark strategy name in trials.jsonl, params of the benchmark run for a
# grid trial with params p)
MARKETS: dict[str, tuple[str, Callable[[dict], dict]]] = {
    "S001": ("BENCH_EW_universe", lambda p: {}),
    "S002": ("BENCH_SPY_cash", lambda p: {"freq": "M"}),
    "S003": ("BENCH_EW_sectors", lambda p: {"freq": "M"}),
    "S004": ("BENCH_S004_all_on", lambda p: {"signal": "all_on", "weighting": p["weighting"]}),
    "S005": ("BENCH_EW_countries", lambda p: {"freq": "M"}),
    "S006": ("BENCH_EW_sectors_S006", lambda p: {"freq": "M"}),
    "S008": ("BENCH_S008_hold", lambda p: {"signal": "all_on", "weighting": "equal"}),
}
# Annualisation / cash accrual per bar for each strategy's calendar.
CALENDAR = {"S008": 365}


class UnmappedStrategyError(RuntimeError):
    pass


def load_trials(path: str | Path = "research/trials.jsonl") -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def latest(rows, strategy: str, tag: str, params: dict | None = None) -> dict[str, dict]:
    """Last ok run per params key (later runs of the same params replace earlier ones)."""
    out = {}
    for r in rows:
        if r["strategy"] == strategy and r.get("tag") == tag and r["status"] == "ok":
            if params is not None and r["params"] != params:
                continue
            out[json.dumps(r["params"], sort_keys=True)] = r
    return out


def series(rec: dict) -> pd.Series:
    return pd.read_parquet(rec["returns_path"]).median(axis=1)


def grid_strategies(rows) -> list[str]:
    return sorted(
        {
            r["strategy"]
            for r in rows
            if r.get("tag") == "grid" and r["status"] == "ok" and r["strategy"].startswith("S")
        }
    )


def residual(r: pd.Series, mkt: pd.Series, cash: pd.Series) -> pd.Series:
    """CAPM residual a = (r − c) − β̂ (m − c), β̂ by OLS over the common sample."""
    idx = r.index.intersection(mkt.index)
    c = cash.reindex(idx).ffill().fillna(0.0)
    y, x = r[idx] - c, mkt[idx] - c
    beta = float(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1))
    return y - beta * x


def active_residuals(
    rows, cash_rate: pd.Series, exclude: tuple[str, ...] = (), require: bool = True
) -> dict[str, pd.Series]:
    """CAPM-residual active return of every grid trial, keyed ``"<strategy>:<params>"``.

    ``cash_rate`` is the annual cash yield (decimal) by date; each strategy's cash per bar is
    that rate over its calendar's bars per year. Raises ``UnmappedStrategyError`` if a
    strategy with grid trials has no market (``require``) or its benchmark run is missing.
    """
    out = {}
    for s in grid_strategies(rows):
        if s in exclude:
            continue
        if s not in MARKETS:
            if require:
                raise UnmappedStrategyError(f"{s} has grid trials but no market in neff.MARKETS")
            continue
        bench, bparams = MARKETS[s]
        per = CALENDAR.get(s, 252)
        for k, rec in latest(rows, s, "grid").items():
            b = list(latest(rows, bench, "benchmark", bparams(rec["params"])).values())
            if not b:
                raise UnmappedStrategyError(f"{s}: no {bench} benchmark run for {k}")
            r, m = series(rec), series(b[-1])
            out[f"{s}:{k}"] = residual(r, m, cash_rate / per)
    return out


def weekly_active_matrix(resid: dict[str, pd.Series]) -> pd.DataFrame:
    """Residuals summed to Friday-ending weeks, restricted to weeks every trial covers."""
    w = {k: v.groupby(pd.DatetimeIndex(v.index).to_period("W-FRI")).sum() for k, v in resid.items()}
    return pd.DataFrame(w).dropna()


def n_eff(resid: dict[str, pd.Series], threshold: float = 0.7) -> tuple[int, dict]:
    """N_eff on weekly residuals, plus detail (other thresholds, daily-intersection value)."""
    W = weekly_active_matrix(resid)
    D = pd.DataFrame(resid).dropna()
    detail = {
        "total_grid_trials": W.shape[1],
        "weeks": W.shape[0],
        "by_threshold_weekly": {t: M.effective_trials(W, t) for t in (0.5, 0.7, 0.9)},
        "daily_intersection": M.effective_trials(D, threshold) if len(D) > 30 else None,
        "daily_intersection_days": len(D),
    }
    return M.effective_trials(W, threshold), detail
