"""S004 trend timing across 18 country equity markets: grid run and development report.

uv run python -m claudetrade.backtest.run --strategy S004 --split development   (grid)
uv run python -m claudetrade.backtest.s004 report                              (report)

Pre-registration: ``research/ideas/S004.md``. Development data only; the holdout is not
read here (every series is cut at the development end date).
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from claudetrade.backtest import metrics as M
from claudetrade.backtest.costs import CostModel
from claudetrade.backtest.engine import Engine
from claudetrade.backtest.run import CV, git_commit, holdout_cfg, run_config, trading_dates
from claudetrade.backtest.s003 import _load_trials, _yearly, beta_active
from claudetrade.data.pit import PITStore
from claudetrade.data.schema import eod_available_at
from claudetrade.data.snapshots import SnapshotStore
from claudetrade.strategies.multi_trend import MultiMarketTrend
from claudetrade.strategies.trend_timing import cash_rate_series

SEED = 17
SPY = "YF:SPY"
COUNTRIES = [
    f"YF:{t}"
    for t in [
        "EWA",
        "EWC",
        "EWD",
        "EWG",
        "EWH",
        "EWI",
        "EWJ",
        "EWK",
        "EWL",
        "EWM",
        "EWN",
        "EWO",
        "EWP",
        "EWQ",
        "EWS",
        "EWU",
        "EWW",
    ]
]
MARKETS = [*COUNTRIES, SPY]
SNAPSHOTS = {
    "bars": (
        "yahoo_country_etfs",
        "f3ae88666a5b69fc8eeeddf978b28121d959e42744973c45bc96cb53a8dcc892",
    ),
    "actions": (
        "yahoo_country_etfs",
        "4dc65c819d6e84c3b7894c965f63def4094ed35c4c9c062074d00aeed338bfb1",
    ),
    "market": ("fred_market", "e55307e939db3617b1702a0d20dd97566bfed0b39b01b96749046c1a27123217"),
}
SNAPSHOT_TAG = "yahoo_country_etfs@f3ae8866;fred_market@e55307e9"
DIMS = ("signal", "weighting")
OUT = Path("research/reports/S004")
# pre-registered market for each earlier strategy's active return (N_eff clustering)
PRIOR_MARKETS = {
    "S001": ("BENCH_EW_universe", {}),
    "S002": ("BENCH_SPY_cash", {"freq": "M"}),
    "S003": ("BENCH_EW_sectors", {"freq": "M"}),
}


def load_pit(root: str = "data/snapshots") -> PITStore:
    st = SnapshotStore(root)
    return PITStore(
        st.read("bars", *SNAPSHOTS["bars"]),
        st.read("actions", *SNAPSHOTS["actions"]),
        st.read("observations", *SNAPSHOTS["market"]),
        {k: f"{n}@{h}" for k, (n, h) in SNAPSHOTS.items()},
        set(),  # fixed set of ETFs listed in 1996, all still trading
    )


def grid() -> list[dict]:
    return [
        {"signal": s, "weighting": w}
        for s, w in itertools.product(("sma", "tsmom"), ("equal", "invvol"))
    ]


def factory(params: dict, ids=None):
    ids = list(ids or MARKETS)
    kw = {"signal": params["signal"], "weighting": params["weighting"]}
    if "wmult" in params:
        kw["sma"] = int(round(200 * params["wmult"]))
        kw["lookback"] = int(round(252 * params["wmult"]))
    return lambda: MultiMarketTrend(ids, **kw)


def _setup():
    cfg = holdout_cfg()["development"]
    pit = load_pit()
    dates = trading_dates(pit, cfg["start"], cfg["end"])
    rate = cash_rate_series(pit, eod_available_at(dates[-1]))
    return pit, dates, rate


def _run(pit, dates, rate, params, tag="grid", costs=None, delay=0, ids=None, name="S004"):
    ids = list(ids or MARKETS)
    return run_config(
        name,
        params,
        pit,
        dates,
        factory(params, ids),
        costs or CostModel(),
        tag=tag,
        delay=delay,
        engine_kw={
            "rebalance": "M",
            "cash_rate": rate,
            "rebalance_offset": int(params.get("offset", 0)),
        },
        ids=ids,
        snapshot=SNAPSHOT_TAG,
    )


def _exposure(pit, dates, rate, params, ids=None):
    """Average gross exposure from one continuous run over development."""
    ids = list(ids or MARKETS)
    res = Engine(pit, rebalance="M", cash_rate=rate).run(
        factory(params, ids)(), dates[0], dates[-1], ids=ids
    )
    return float(res.daily["gross"].mean()), res


def run_grid():
    pit, dates, rate = _setup()
    for p in grid():
        r = _run(pit, dates, rate, p)
        print(p, json.dumps({k: round(v, 3) for k, v in M.summary(r).items()}))


def _latest(rows, strategy, tag, params=None):
    out = {}
    for r in rows:
        if r["strategy"] == strategy and r.get("tag") == tag and r["status"] == "ok":
            if params is not None and r["params"] != params:
                continue
            out[json.dumps(r["params"], sort_keys=True)] = r
    return out


def _series(rec) -> pd.Series:
    return pd.read_parquet(rec["returns_path"]).median(axis=1)


def _tiebreak(k):
    p = json.loads(k)
    return (("sma", "tsmom").index(p["signal"]), ("equal", "invvol").index(p["weighting"]))


def prior_active_matrix(rows, cash: pd.Series) -> pd.DataFrame:
    """CAPM-residual active returns of every earlier grid trial vs its pre-registered market,
    for N_eff clustering (RESEARCH.md §3, owner rule of 2026-12-15)."""
    cols = {}
    for s, (bench, bparams) in PRIOR_MARKETS.items():
        b = list(_latest(rows, bench, "benchmark", bparams or None).values())
        if not b:
            continue
        m = _series(b[-1])
        for k, rec in _latest(rows, s, "grid").items():
            r = _series(rec)
            idx = r.index.intersection(m.index)
            cols[f"{s}:{k}"] = beta_active(r[idx], m[idx], cash)[0]
    return pd.DataFrame(cols)


def report():
    commit = git_commit()
    pit, dates, rate = _setup()
    cash = (rate / 252).reindex(dates).ffill().fillna(0.0)
    rows = _load_trials()
    latest = _latest(rows, "S004", "grid")
    keys = list(latest)
    T = pd.DataFrame({k: _series(latest[k]) for k in keys})

    # fully invested benchmarks (same weighting, all markets on)
    bench = {
        w: _run(
            pit,
            dates,
            rate,
            {"signal": "all_on", "weighting": w},
            tag="benchmark",
            name="BENCH_S004_all_on",
        )
        for w in ("equal", "invvol")
    }
    cont = {k: _exposure(pit, dates, rate, json.loads(k)) for k in keys}
    expo = {k: cont[k][0] for k in keys}

    def static(k_or_params, e):
        p = json.loads(k_or_params) if isinstance(k_or_params, str) else k_or_params
        return e * bench[p["weighting"]] + (1 - e) * cash

    A = pd.DataFrame({k: T[k] - static(k, expo[k]) for k in keys})
    X = T.sub(cash, axis=0)

    # N for DSR: N_eff on CAPM-residual active returns of all grid trials S001–S004
    prior = prior_active_matrix(rows, cash)
    own = pd.DataFrame(
        {f"S004:{k}": beta_active(T[k], bench[json.loads(k)["weighting"]], cash)[0] for k in keys}
    )
    allA = pd.concat([prior, own], axis=1).dropna()
    n_eff = M.effective_trials(allA)
    n_eff_detail = {
        "total_grid_trials": allA.shape[1],
        "by_threshold": {t: M.effective_trials(allA, t) for t in (0.5, 0.7, 0.9)},
    }

    sr_x, sr_a = X.apply(M.sharpe), A.apply(M.sharpe)
    se1 = float(np.median([M.sharpe_se(X[k]) for k in keys]))
    se1a = float(np.median([M.sharpe_se(A[k]) for k in keys]))
    var_x = max(float(sr_x.var(ddof=1)), se1**2)
    var_a = max(float(sr_a.var(ddof=1)), se1a**2)
    dsr_x = {k: M.deflated_sharpe_ratio(X[k], n_eff, var_x) for k in keys}
    dsr_a = {k: M.deflated_sharpe_ratio(A[k], n_eff, var_a) for k in keys}
    dsr_a_rawN = {k: M.deflated_sharpe_ratio(A[k], allA.shape[1], var_a) for k in keys}
    pbo_a16 = M.pbo(A, n_blocks=16)["pbo"]
    pbo_a_s = {s: M.pbo(A, n_blocks=s)["pbo"] for s in range(8, 21, 2)}
    pbo_x16 = M.pbo(X, n_blocks=16)["pbo"]

    # selection
    order = sorted(keys, key=lambda k: (-round(dsr_a[k], 2), _tiebreak(k)))
    nb_runs, stability, chosen = {}, {}, None
    for k in order:
        p = json.loads(k)
        nb = []
        for kk in keys:
            q = json.loads(kk)
            if sum(p[d] != q[d] for d in DIMS) == 1:
                nb.append(float(sr_a[kk]))
        for wm in (0.75, 1.25):
            q = {**p, "wmult": wm}
            qk = json.dumps(q, sort_keys=True)
            if qk not in nb_runs:
                rr = _run(pit, dates, rate, q, tag="robustness")
                e = _exposure(pit, dates, rate, q)[0]
                nb_runs[qk] = M.sharpe(rr - static(q, e))
            nb.append(nb_runs[qk])
        stability[k] = {
            "ratio": float(np.median(nb) / sr_a[k]) if sr_a[k] > 0 else 0.0,
            "neighbours_active_sr": nb,
        }
        if stability[k]["ratio"] >= 0.70:
            chosen = k
            break
    stable_found = chosen is not None
    if chosen is None:
        print("No configuration is stable: kill criterion 7")
        chosen = order[0]
    params = json.loads(chosen)
    r, a, x, e = T[chosen], A[chosen], X[chosen], expo[chosen]
    stat = static(chosen, e)
    B = bench[params["weighting"]]

    # robustness
    rob = {}
    for mult in (1.5, 2.0):
        rob[f"costs_x{mult}"] = _run(
            pit, dates, rate, params, tag="robustness", costs=CostModel().scaled(mult)
        )
    rob["delay_+1"] = _run(pit, dates, rate, params, tag="robustness", delay=1)
    for off in range(1, 6):
        rob[f"offset_{off}"] = _run(pit, dates, rate, {**params, "offset": off}, tag="robustness")
    rob_stats = {
        kname: {
            "sharpe_x": M.sharpe(v - cash),
            "active_sharpe": M.sharpe(v - stat),
            "active_dsr": M.deflated_sharpe_ratio(v - stat, n_eff, var_a),
            "cagr": M.cagr(v),
        }
        for kname, v in rob.items()
    }
    offs = [float(sr_a[chosen])] + [rob_stats[f"offset_{o}"]["active_sharpe"] for o in range(1, 6)]

    # breadth: each market timed alone vs its own exposure-matched buy-and-hold
    breadth = {}
    for m in MARKETS:
        p1 = {"signal": params["signal"], "weighting": "equal", "single": m}
        rs = _run(pit, dates, rate, p1, tag="robustness", ids=[m])
        bh = _run(
            pit,
            dates,
            rate,
            {"signal": "all_on", "weighting": "equal", "single": m},
            tag="benchmark",
            ids=[m],
            name="BENCH_S004_all_on",
        )
        em = _exposure(pit, dates, rate, p1, ids=[m])[0]
        am = rs - (em * bh + (1 - em) * cash)
        breadth[m] = {
            "active_sr": M.sharpe(am),
            "exposure": em,
            "sr_x": M.sharpe(rs - cash),
            "bh_sr_x": M.sharpe(bh - cash),
            "max_dd": M.max_drawdown(rs),
            "bh_max_dd": M.max_drawdown(bh),
        }
    n_pos = sum(v["active_sr"] > 0 for v in breadth.values())

    # leave-one-market-out
    lomo = {}
    for m in MARKETS:
        ids = [i for i in MARKETS if i != m]
        p1 = {**params, "drop": m}
        rs = _run(pit, dates, rate, p1, tag="robustness", ids=ids)
        bs = _run(
            pit,
            dates,
            rate,
            {"signal": "all_on", "weighting": params["weighting"], "drop": m},
            tag="benchmark",
            ids=ids,
            name="BENCH_S004_all_on",
        )
        em = _exposure(pit, dates, rate, p1, ids=ids)[0]
        lomo[m] = {"active_sr": M.sharpe(rs - (em * bs + (1 - em) * cash)), "exposure": em}

    # concentration in time
    ya = _yearly(a)
    top_year = int(ya.idxmax())
    top_year_share = float(ya.max() / ya.sum()) if ya.sum() > 0 else float("inf")
    loyo = {}
    for y in ya.index:
        g = a[a.index.year != y]
        s_, se = M.sharpe(g), M.sharpe_se(g)
        loyo[int(y)] = {"sr": s_, "se": se, "z": s_ / se if se > 0 else 0.0}
    loyo_min = min(loyo.items(), key=lambda kv: kv[1]["z"])

    # regimes
    vol = B.rolling(63).std().shift(1)
    trend = np.log1p(B).rolling(252).sum().shift(1)
    reg = pd.DataFrame(index=r.index)
    reg["vol"] = np.where(vol > vol.expanding().median(), "high_vol", "low_vol")
    reg["mkt"] = np.where(trend > 0, "mkt_up_12m", "mkt_down_12m")
    regimes = []
    for col in ("vol", "mkt"):
        for kname, idx in r.groupby(reg[col]).groups.items():
            regimes.append(
                {
                    "regime": kname,
                    "days": len(idx),
                    "sharpe_x": M.sharpe(x[idx]),
                    "active_ann": float(a[idx].mean() * 252),
                    "active_sr": M.sharpe(a[idx]),
                }
            )
    for era, (lo, hi) in {
        "2000-02": ("2000", "2002"),
        "2003-07": ("2003", "2007"),
        "2008-09": ("2008", "2009"),
        "2010-14": ("2010", "2014"),
        "2015-21": ("2015", "2021"),
    }.items():
        regimes.append(
            {
                "regime": era,
                "days": len(r[lo:hi]),
                "sharpe_x": M.sharpe(x[lo:hi]),
                "active_ann": float(a[lo:hi].mean() * 252),
                "active_sr": M.sharpe(a[lo:hi]),
            }
        )

    # correlations with earlier strategies
    corr = {}
    s2p = Path("research/reports/S002/selected_series.parquet")
    if s2p.exists():
        s2 = pd.read_parquet(s2p)
        corr["S002_total"] = float(r.corr(s2["strategy"]))
        corr["S002_active"] = float(a.corr(s2["active"]))
    s3p = Path("research/reports/S003/selected_series.parquet")
    if s3p.exists():
        s3 = pd.read_parquet(s3p)
        corr["S003_total"] = float(r.corr(s3["strategy"]))
        corr["S003_active"] = float(a.corr(s3["active"]))
    corr["max_abs_active_corr_with_prior_grid"] = float(
        own[f"S004:{chosen}"]
        .reindex(prior.index)
        .to_frame()
        .join(prior)
        .corr()
        .iloc[0, 1:]
        .abs()
        .max()
    )

    # drawdowns and budget
    from claudetrade.portfolio.dynamic_budget import (
        OwnerPrimitives,
        drawdown_quantiles,
        target_budget,
    )

    owner = OwnerPrimitives()
    defl_sr = M.deflated_sharpe_estimate(float(sr_x[chosen]), n_eff, var_x)
    budget = target_budget(r, owner, deflated_sr_ann=max(defl_sr, 0.0), seed=SEED)
    vol_r = M.volatility(r)
    scale = min(budget.sigma_target / vol_r, 1.0) if vol_r > 0 else 0.0
    dd = drawdown_quantiles(r, seed=SEED)
    dd_star = drawdown_quantiles(r * scale, seed=SEED)
    stat_vm = stat * (vol_r / M.volatility(stat))
    dd_stat_vm = drawdown_quantiles(stat_vm, seed=SEED)

    res = cont[chosen][1]
    am = a.groupby(a.index.to_period("M")).sum()
    hit = float((am > 0).mean())
    kill = {
        "1_active_dsr": dsr_a[chosen],
        "2_abs_dsr_x": dsr_x[chosen],
        "2_active_pbo_S16": pbo_a16,
        "3_matched_excess_cagr": M.cagr(r) - M.cagr(stat),
        "4_active_dsr_costs_x2": rob_stats["costs_x2.0"]["active_dsr"],
        "4_active_sr_delay1": rob_stats["delay_+1"]["active_sharpe"],
        "4_mean_active_sr_offsets": float(np.mean(offs)),
        "5_top_year_share": top_year_share,
        "5_loyo_min_z": loyo_min[1]["z"],
        "6_markets_positive_active": n_pos,
        "6_lomo_min_active_sr": min(v["active_sr"] for v in lomo.values()),
        "7_stable_config_found": stable_found,
        "8_dd90_at_sigma_star": dd_star["dd90"],
    }
    out = {
        "commit": commit,
        "snapshots": SNAPSHOTS,
        "cv": CV,
        "seed": SEED,
        "chosen": params,
        "n_eff_for_dsr": n_eff,
        "n_eff_detail": n_eff_detail,
        "exposure": expo,
        "sr_excess_cash": dict(sr_x),
        "active_sr": dict(sr_a),
        "active_sr_se": {k: M.sharpe_se(A[k]) for k in keys},
        "dsr_excess_cash": dsr_x,
        "active_dsr": dsr_a,
        "active_dsr_raw_N": dsr_a_rawN,
        "psr_active": {k: M.psr(A[k]) for k in keys},
        "var_used": {"excess": var_x, "active": var_a},
        "stability": stability,
        "pbo_active_S16": pbo_a16,
        "pbo_active_by_S": pbo_a_s,
        "pbo_excess_S16": pbo_x16,
        "deflated_sr_excess": defl_sr,
        "summary": M.summary(r),
        "sharpe_excess_cash": M.sharpe(x),
        "summary_static": M.summary(stat),
        "static_sharpe_excess": M.sharpe(stat - cash),
        "summary_bench_full": {w: M.summary(v) for w, v in bench.items()},
        "bench_full_sharpe_excess": {w: M.sharpe(v - cash) for w, v in bench.items()},
        "active_ann_mean": float(a.mean() * 252),
        "active_ann_vol": float(a.std() * np.sqrt(252)),
        "robustness": rob_stats,
        "offset_active_sr": offs,
        "breadth": breadth,
        "markets_positive_active": n_pos,
        "lomo": lomo,
        "active_by_year_log": {int(k): float(v) for k, v in ya.items()},
        "top_year": top_year,
        "top_year_share_active": top_year_share,
        "years_positive_active": int((ya > 0).sum()),
        "years": len(ya),
        "loyo_min": [loyo_min[0], loyo_min[1]],
        "regimes": regimes,
        "monthly_active_hit_rate": [hit, float(1.96 * np.sqrt(hit * (1 - hit) / len(am))), len(am)],
        "turnover_ann": float(res.daily["turnover"].sum() / (len(res.daily) / 252)),
        "costs_ann_bp": float(
            (res.daily["costs"] / res.daily["nav"].shift(1)).sum() / (len(res.daily) / 252) * 1e4
        ),
        "partial_fills": int(res.trades["status"].str.startswith("partial").sum()),
        "rejected_fills": int(res.trades["status"].str.startswith("rejected").sum()),
        "trades": len(res.trades),
        "corr": corr,
        "dd_strategy": dd,
        "dd_static_vol_matched": dd_stat_vm,
        "budget": budget.as_dict(),
        "sigma_scale": scale,
        "dd_at_sigma_star": dd_star,
        "mintrl_days_active": M.min_track_record_length(a),
        "holdout_days": holdout_cfg()["holdout"]["trading_days"],
        "kill_values": kill,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "run.json").write_text(json.dumps(out, indent=2, default=float))
    pd.DataFrame({"strategy": r, "static": stat, "bench_full": B, "active": a}).to_parquet(
        OUT / "selected_series.parquet"
    )
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        run_grid()
