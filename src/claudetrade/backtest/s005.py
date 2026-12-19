"""S005 cross-country momentum: grid run and development report.

uv run python -m claudetrade.backtest.run --strategy S005 --split development   (grid)
uv run python -m claudetrade.backtest.s005 report                              (report)

Pre-registration: ``research/ideas/S005.md``. Development data only; the holdout is not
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
from claudetrade.backtest.run import CV, git_commit, run_config
from claudetrade.backtest.s003 import _load_trials, _yearly, beta_active, newey_west_ols
from claudetrade.backtest.s004 import (
    MARKETS,
    SNAPSHOT_TAG,
    SNAPSHOTS,
    _latest,
    _series,
    _setup,
    prior_active_matrix,
)
from claudetrade.strategies.benchmarks import EqualWeight
from claudetrade.strategies.xs_momentum import CrossSectionalMomentum, momentum_scores, top_n

SEED = 19
DIMS = ("lookback", "n")
OUT = Path("research/reports/S005")
EW_NAME = "BENCH_EW_countries"


def grid() -> list[dict]:
    return [{"lookback": lb, "n": n} for lb, n in itertools.product((126, 252), (4, 6))]


def factory(params: dict, ids=None):
    ids = list(ids or MARKETS)
    return lambda: CrossSectionalMomentum(
        ids, lookback=int(params["lookback"]), skip=21, n=int(params["n"])
    )


def _run(
    pit, dates, rate, params, tag="grid", costs=None, delay=0, ids=None, name="S005", fac=None
):
    ids = list(ids or MARKETS)
    return run_config(
        name,
        params,
        pit,
        dates,
        fac or factory(params, ids),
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


def _ew(pit, dates, rate, ids=None, drop=None):
    ids = list(ids or MARKETS)
    p = {"freq": "M", **({"drop": drop} if drop else {})}
    return _run(
        pit,
        dates,
        rate,
        p,
        tag="benchmark",
        ids=ids,
        name=EW_NAME,
        fac=lambda: EqualWeight(ids=ids),
    )


def run_grid():
    pit, dates, rate = _setup()
    for p in grid():
        r = _run(pit, dates, rate, p)
        print(p, json.dumps({k: round(v, 3) for k, v in M.summary(r).items()}))


def pit_beta_active(r: pd.Series, m: pd.Series, cash: pd.Series, window: int = 252) -> pd.Series:
    """CAPM residual with a trailing beta known before each day (lagged one day)."""
    y, x = r - cash, m - cash
    beta = (y.rolling(window).cov(x) / x.rolling(window).var()).shift(1)
    return (y - beta * x).dropna()


def _tiebreak(k):
    p = json.loads(k)
    return ((252, 126).index(p["lookback"]), (6, 4).index(p["n"]))


def _neighbour_params(p: dict) -> list[dict]:
    other_lb = 126 if p["lookback"] == 252 else 252
    other_n = 6 if p["n"] == 4 else 4
    out_n = 3 if p["n"] == 4 else 7
    return [
        {"lookback": other_lb, "n": p["n"]},
        {"lookback": p["lookback"], "n": other_n},
        {"lookback": p["lookback"], "n": out_n},
        {"lookback": int(round(p["lookback"] * 0.75)), "n": p["n"]},
        {"lookback": int(round(p["lookback"] * 1.25)), "n": p["n"]},
    ]


def long_short_spread(pit, dates, params) -> pd.Series:
    """Informational factor proxy: monthly top-n minus bottom-n return (no costs)."""
    from claudetrade.data.schema import eod_available_at

    r = pit.total_returns(
        eod_available_at(dates[-1]), MARKETS, start=dates[0] - pd.Timedelta(days=600)
    )
    r = r[r.index <= dates[-1]]
    ends = pd.Series(r.index, index=r.index).groupby(r.index.to_period("M")).last()
    out = {}
    for a, b in zip(ends.iloc[:-1], ends.iloc[1:], strict=True):
        if a < dates[0]:
            continue
        s = momentum_scores(r[r.index <= a], params["lookback"], 21)
        if len(s) < 2 * params["n"]:
            continue
        top = top_n(s, params["n"])
        bot = top_n(-s, params["n"])
        nxt = (1 + r[(r.index > a) & (r.index <= b)]).prod() - 1
        out[b] = float(nxt[top].mean() - nxt[bot].mean())
    return pd.Series(out)


def report():
    commit = git_commit()
    pit, dates, rate = _setup()
    cash = (rate / 252).reindex(dates).ffill().fillna(0.0)
    rows = _load_trials()
    latest = _latest(rows, "S005", "grid")
    keys = list(latest)
    T = pd.DataFrame({k: _series(latest[k]) for k in keys})
    ew = _ew(pit, dates, rate)
    A = T.sub(ew, axis=0)
    X = T.sub(cash, axis=0)

    # N_eff on CAPM-residual active returns of all grid trials S001–S005
    prior = prior_active_matrix(rows, cash)
    s4 = {}
    for w in ("equal", "invvol"):
        b = list(
            _latest(
                rows, "BENCH_S004_all_on", "benchmark", {"signal": "all_on", "weighting": w}
            ).values()
        )
        s4[w] = _series(b[-1])
    for k, rec in _latest(rows, "S004", "grid").items():
        prior[f"S004:{k}"] = beta_active(_series(rec), s4[json.loads(k)["weighting"]], cash)[0]
    own = pd.DataFrame({f"S005:{k}": beta_active(T[k], ew, cash)[0] for k in keys})
    allA = pd.concat([prior, own], axis=1).dropna()
    n_eff = M.effective_trials(allA)
    n_eff_detail = {
        "total_grid_trials": allA.shape[1],
        "by_threshold": {t: M.effective_trials(allA, t) for t in (0.5, 0.7, 0.9)},
    }
    max_corr_prior = {k: float(prior.corrwith(own[f"S005:{k}"]).abs().max()) for k in keys}

    sr_x, sr_a = X.apply(M.sharpe), A.apply(M.sharpe)
    se1 = float(np.median([M.sharpe_se(X[k]) for k in keys]))
    se1a = float(np.median([M.sharpe_se(A[k]) for k in keys]))
    var_x = max(float(sr_x.var(ddof=1)), se1**2)
    var_a = max(float(sr_a.var(ddof=1)), se1a**2)
    dsr_x = {k: M.deflated_sharpe_ratio(X[k], n_eff, var_x) for k in keys}
    dsr_a = {k: M.deflated_sharpe_ratio(A[k], n_eff, var_a) for k in keys}
    pbo_a16 = M.pbo(A, n_blocks=16)["pbo"]
    pbo_a_s = {s: M.pbo(A, n_blocks=s)["pbo"] for s in range(8, 21, 2)}

    order = sorted(keys, key=lambda k: (-round(dsr_a[k], 2), _tiebreak(k)))
    nb_runs, stability, chosen = {}, {}, None
    for k in order:
        p = json.loads(k)
        nb = []
        for q in _neighbour_params(p):
            qk = json.dumps(q, sort_keys=True)
            if qk in latest:
                nb.append(float(sr_a[qk]))
                continue
            if qk not in nb_runs:
                nb_runs[qk] = M.sharpe(_run(pit, dates, rate, q, tag="robustness") - ew)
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
        print("No configuration is stable: kill criterion 8")
        chosen = order[0]
    params = json.loads(chosen)
    r, a, x = T[chosen], A[chosen], X[chosen]

    # secondary benchmarks
    a_pit = pit_beta_active(r, ew, cash)
    a_full, beta_full = beta_active(r, ew, cash)
    reg = newey_west_ols(x, pd.DataFrame({"ew": ew - cash}))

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
            "active_sharpe": M.sharpe(v - ew),
            "active_dsr": M.deflated_sharpe_ratio(v - ew, n_eff, var_a),
            "cagr": M.cagr(v),
        }
        for kname, v in rob.items()
    }
    offs = [float(sr_a[chosen])] + [rob_stats[f"offset_{o}"]["active_sharpe"] for o in range(1, 6)]

    lomo = {}
    for m in MARKETS:
        ids = [i for i in MARKETS if i != m]
        rs = _run(pit, dates, rate, {**params, "drop": m}, tag="robustness", ids=ids)
        es = _ew(pit, dates, rate, ids=ids, drop=m)
        lomo[m] = {"active_sr": M.sharpe(rs - es), "active_ann": float((rs - es).mean() * 252)}

    ya = _yearly(a)
    top_year = int(ya.idxmax())
    top_year_share = float(ya.max() / ya.sum()) if ya.sum() > 0 else float("inf")
    loyo = {}
    for y in ya.index:
        g = a[a.index.year != y]
        s_, se = M.sharpe(g), M.sharpe_se(g)
        loyo[int(y)] = {"sr": s_, "se": se, "z": s_ / se if se > 0 else 0.0}
    loyo_min = min(loyo.items(), key=lambda kv: kv[1]["z"])

    vol = ew.rolling(63).std().shift(1)
    trend = np.log1p(ew).rolling(252).sum().shift(1)
    rg = pd.DataFrame(index=r.index)
    rg["vol"] = np.where(vol > vol.expanding().median(), "high_vol", "low_vol")
    rg["mkt"] = np.where(trend > 0, "mkt_up_12m", "mkt_down_12m")
    regimes = []
    for col in ("vol", "mkt"):
        for kname, idx in r.groupby(rg[col]).groups.items():
            regimes.append(
                {
                    "regime": kname,
                    "days": len(idx),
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
                "active_ann": float(a[lo:hi].mean() * 252),
                "active_sr": M.sharpe(a[lo:hi]),
            }
        )
    halves = {
        "2000-09": [M.sharpe(a["2000":"2009"]), M.sharpe_se(a["2000":"2009"])],
        "2010-21": [M.sharpe(a["2010":"2021"]), M.sharpe_se(a["2010":"2021"])],
    }

    corr = {}
    s4p = Path("research/reports/S004/selected_series.parquet")
    if s4p.exists():
        s4s = pd.read_parquet(s4p)
        corr["S004_total"] = float(r.corr(s4s["strategy"]))
        corr["S004_active"] = float(a.corr(s4s["active"]))
    s2p = Path("research/reports/S002/selected_series.parquet")
    if s2p.exists():
        corr["S002_active"] = float(a.corr(pd.read_parquet(s2p)["active"]))

    ls = long_short_spread(pit, dates, params)

    from claudetrade.portfolio.dynamic_budget import (
        OwnerPrimitives,
        drawdown_quantiles,
        target_budget,
    )

    defl_sr = M.deflated_sharpe_estimate(float(sr_x[chosen]), n_eff, var_x)
    budget = target_budget(r, OwnerPrimitives(), deflated_sr_ann=max(defl_sr, 0.0), seed=SEED)
    vol_r = M.volatility(r)
    scale = min(budget.sigma_target / vol_r, 1.0) if vol_r > 0 else 0.0
    dd = drawdown_quantiles(r, seed=SEED)
    dd_star = drawdown_quantiles(r * scale, seed=SEED)
    dd_ew = drawdown_quantiles(ew, seed=SEED)

    res = Engine(pit, rebalance="M", cash_rate=rate).run(
        factory(params)(), dates[0], dates[-1], ids=MARKETS
    )
    am = a.groupby(a.index.to_period("M")).sum()
    hit = float((am > 0).mean())
    kill = {
        "1_active_dsr": dsr_a[chosen],
        "2_abs_dsr_x": dsr_x[chosen],
        "2_active_pbo_S16": pbo_a16,
        "3_excess_cagr_vs_ew": M.cagr(r) - M.cagr(ew),
        "4_active_dsr_costs_x2": rob_stats["costs_x2.0"]["active_dsr"],
        "4_active_sr_delay1": rob_stats["delay_+1"]["active_sharpe"],
        "4_mean_active_sr_offsets": float(np.mean(offs)),
        "5_top_year_share": top_year_share,
        "5_loyo_min_z": loyo_min[1]["z"],
        "6_lomo_min_active_sr": min(v["active_sr"] for v in lomo.values()),
        "7_pit_beta_active_sr": M.sharpe(a_pit),
        "8_stable_config_found": stable_found,
        "9_dd90_at_sigma_star": dd_star["dd90"],
    }
    out = {
        "commit": commit,
        "snapshots": SNAPSHOTS,
        "cv": CV,
        "seed": SEED,
        "chosen": params,
        "n_eff_for_dsr": n_eff,
        "n_eff_detail": n_eff_detail,
        "max_abs_active_corr_with_prior_grid": max_corr_prior,
        "sr_excess_cash": dict(sr_x),
        "active_sr": dict(sr_a),
        "active_sr_se": {k: M.sharpe_se(A[k]) for k in keys},
        "dsr_excess_cash": dsr_x,
        "active_dsr": dsr_a,
        "psr_active": {k: M.psr(A[k]) for k in keys},
        "var_used": {"excess": var_x, "active": var_a},
        "stability": stability,
        "pbo_active_S16": pbo_a16,
        "pbo_active_by_S": pbo_a_s,
        "deflated_sr_excess": defl_sr,
        "summary": M.summary(r),
        "sharpe_excess_cash": M.sharpe(x),
        "summary_ew": M.summary(ew),
        "ew_sharpe_excess": M.sharpe(ew - cash),
        "active_ann_mean": float(a.mean() * 252),
        "active_ann_vol": float(a.std() * np.sqrt(252)),
        "pit_beta_active": {"sr": M.sharpe(a_pit), "ann": float(a_pit.mean() * 252)},
        "full_beta_active": {"sr": M.sharpe(a_full), "beta": beta_full},
        "regression_ew": reg,
        "robustness": rob_stats,
        "offset_active_sr": offs,
        "lomo": lomo,
        "active_by_year_log": {int(k): float(v) for k, v in ya.items()},
        "top_year": top_year,
        "top_year_share_active": top_year_share,
        "years_positive_active": int((ya > 0).sum()),
        "years": len(ya),
        "loyo_min": [loyo_min[0], loyo_min[1]],
        "regimes": regimes,
        "halves_active_sr_se": halves,
        "monthly_active_hit_rate": [hit, float(1.96 * np.sqrt(hit * (1 - hit) / len(am))), len(am)],
        "long_short_monthly": {
            "mean_ann": float(ls.mean() * 12),
            "sr_ann": float(ls.mean() / ls.std() * np.sqrt(12)),
            "t": float(ls.mean() / ls.std() * np.sqrt(len(ls))),
            "months": len(ls),
        },
        "turnover_ann": float(res.daily["turnover"].sum() / (len(res.daily) / 252)),
        "costs_ann_bp": float(
            (res.daily["costs"] / res.daily["nav"].shift(1)).sum() / (len(res.daily) / 252) * 1e4
        ),
        "partial_fills": int(res.trades["status"].str.startswith("partial").sum()),
        "corr": corr,
        "dd_strategy": dd,
        "dd_ew": dd_ew,
        "budget": budget.as_dict(),
        "sigma_scale": scale,
        "dd_at_sigma_star": dd_star,
        "mintrl_days_active": M.min_track_record_length(a),
        "neighbours_run": nb_runs,
        "kill_values": kill,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "run.json").write_text(json.dumps(out, indent=2, default=float))
    pd.DataFrame({"strategy": r, "ew": ew, "active": a}).to_parquet(OUT / "selected_series.parquet")
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        run_grid()
