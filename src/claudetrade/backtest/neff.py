"""Trial-count bookkeeping for the Deflated Sharpe Ratio (RESEARCH.md §3).

Owner rule of 2026-12-15: N = N_eff from clustering the active returns of every logged
development grid trial at |ρ| > 0.7. Each strategy's active return is its CAPM residual
net of cash against the market it pre-registered. That mapping lives here, in one place,
so every new strategy's report counts earlier trials the same way.
"""

from __future__ import annotations

import json

import pandas as pd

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
}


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
