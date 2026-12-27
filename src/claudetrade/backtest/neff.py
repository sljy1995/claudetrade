"""Trial-count bookkeeping for the Deflated Sharpe Ratio (RESEARCH.md §3).

Owner rule of 2026-12-15: N = N_eff from clustering the active returns of every logged
development grid trial at |ρ| > 0.7. Each strategy's active return is its CAPM residual
net of cash against the market it pre-registered. That mapping lives here, in one place,
so every new strategy's report counts earlier trials the same way.

Strategies on different calendars (US equity sessions vs crypto calendar days, S008) are
compared through ``active_residuals`` + ``weekly_active_matrix``, which sum each residual to
Friday-ending weeks before clustering; ``prior_active_matrix`` is the daily path.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from claudetrade.backtest import metrics as M
from claudetrade.backtest.s003 import beta_active

# strategy -> params -> (benchmark name in trials.jsonl, benchmark params or None for "{}")
BENCHMARKS = {
    "S001": lambda p: ("BENCH_EW_universe", {}),
    "S002": lambda p: ("BENCH_SPY_cash", {"freq": "M"}),
    "S003": lambda p: ("BENCH_EW_sectors", {"freq": "M"}),
    "S004": lambda p: ("BENCH_S004_all_on", {"signal": "all_on", "weighting": p["weighting"]}),
    "S005": lambda p: ("BENCH_EW_countries", {"freq": "M"}),
    "S006": lambda p: ("BENCH_EW_sectors_S006", {"freq": "M"}),
    "S007": lambda p: ("BENCH_EW_26etfs", {"freq": "M"}),
    "S008": lambda p: ("BENCH_S008_hold", {"signal": "all_on", "weighting": "equal"}),
}
# Bars per year of each strategy's calendar (cash per bar = annual rate / bars); default 252.
CALENDAR = {"S008": 365}


def latest(rows, strategy, tag, params=None) -> dict:
    """Most recent ok record per params for a strategy/tag (params filter optional)."""
    out = {}
    for r in rows:
        if r["strategy"] == strategy and r.get("tag") == tag and r["status"] == "ok":
            if params is not None and r["params"] != params:
                continue
            out[json.dumps(r["params"], sort_keys=True)] = r
    return out


def series(rec) -> pd.Series:
    """Median daily return across the rebalance-offset columns of one trial."""
    return pd.read_parquet(rec["returns_path"]).median(axis=1)


def prior_active_matrix(rows, cash: pd.Series, strategies=None) -> pd.DataFrame:
    """CAPM-residual active returns of every grid trial of the given (default: all
    registered) strategies, one column per trial, named "<strategy>:<params json>"."""
    cols = {}
    for s in strategies or BENCHMARKS:
        for k, rec in latest(rows, s, "grid").items():
            name, bp = BENCHMARKS[s](json.loads(k))
            b = list(latest(rows, name, "benchmark", bp).values())
            if not b:
                raise LookupError(f"benchmark {name} {bp} for {s} not in trials log")
            r, m = series(rec), series(b[-1])
            idx = r.index.intersection(m.index)
            cols[f"{s}:{k}"] = beta_active(r[idx], m[idx], cash)[0]
    return pd.DataFrame(cols)


class UnmappedStrategyError(RuntimeError):
    pass


def load_trials(path: str | Path = "research/trials.jsonl") -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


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
        if s not in BENCHMARKS:
            if require:
                raise UnmappedStrategyError(f"{s} has grid trials but no entry in BENCHMARKS")
            continue
        per = CALENDAR.get(s, 252)
        for k, rec in latest(rows, s, "grid").items():
            bench, bparams = BENCHMARKS[s](rec["params"])
            b = list(latest(rows, bench, "benchmark", bparams).values())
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
