"""S003 low-risk sector allocation: grid run and development report.

uv run python -m claudetrade.backtest.run --strategy S003 --split development   (grid)
uv run python -m claudetrade.backtest.s003 report                              (report)

Pre-registration: ``research/ideas/S003.md``. Development data only; the holdout is not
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
from claudetrade.data.pit import PITStore
from claudetrade.data.schema import eod_available_at
from claudetrade.data.snapshots import SnapshotStore
from claudetrade.strategies.benchmarks import BuyAndHold, EqualWeight
from claudetrade.strategies.low_risk import LowRiskSectors
from claudetrade.strategies.trend_timing import cash_rate_series

SEED = 13
SPY = "YF:SPY"
SECTORS = [f"YF:{t}" for t in ("XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY")]
SNAPSHOTS = {
    "bars": (
        "yahoo_sector_etfs",
        "71f0b3d9a8c50cd1f3a6ae1125a83954e32c13b67492386956a57a24c9d22993",
    ),
    "actions": (
        "yahoo_sector_etfs",
        "67d5a5bbe3f087c1cbb01fef68af32c5b37cc9452b6ff07d9f15d5496a71ed26",
    ),
    "market": ("fred_market", "e55307e939db3617b1702a0d20dd97566bfed0b39b01b96749046c1a27123217"),
}
SNAPSHOT_TAG = "yahoo_sector_etfs@71f0b3d9;fred_market@e55307e9"
DIMS = ("measure", "k")
OUT = Path("research/reports/S003")
N_DSR_STRATEGIES = ("S001", "S002", "S003")
DURATION = 8.0  # 10-year Treasury proxy for the rate-factor check


def load_pit(root: str = "data/snapshots") -> PITStore:
    st = SnapshotStore(root)
    return PITStore(
        st.read("bars", *SNAPSHOTS["bars"]),
        st.read("actions", *SNAPSHOTS["actions"]),
        st.read("observations", *SNAPSHOTS["market"]),
        {k: f"{n}@{h}" for k, (n, h) in SNAPSHOTS.items()},
        set(),  # fixed ETF universe, all listed before development: no survivorship flag
    )


def grid() -> list[dict]:
    return [{"measure": m, "k": k} for m, k in itertools.product(("beta", "vol"), (3, 4))]


def factory(params: dict, ids=None):
    ids = list(ids or SECTORS)
    kw = {"measure": params["measure"], "k": params["k"]}
    if "wmult" in params:
        kw["vol_window"] = int(round(252 * params["wmult"]))
        kw["corr_window"] = int(round(756 * params["wmult"]))
    return lambda: LowRiskSectors(ids, **kw)


def _setup():
    cfg = holdout_cfg()["development"]
    pit = load_pit()
    dates = trading_dates(pit, cfg["start"], cfg["end"])
    rate = cash_rate_series(pit, eod_available_at(dates[-1]))
    return pit, dates, rate


def _run(
    pit,
    dates,
    rate,
    params,
    tag="grid",
    costs=None,
    delay=0,
    fac=None,
    ids=None,
    name="S003",
):
    ids = list(ids or SECTORS)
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


def run_grid():
    pit, dates, rate = _setup()
    for p in grid():
        r = _run(pit, dates, rate, p)
        print(p, json.dumps({k: round(v, 3) for k, v in M.summary(r).items()}))


# --- statistics helpers -------------------------------------------------------------------


def beta_active(r: pd.Series, mkt: pd.Series, cash: pd.Series) -> tuple[pd.Series, float]:
    """CAPM active return vs a market: a = (r − c) − β̂ (m − c), β̂ by OLS over the sample.
    Equivalent to r minus the beta-matched static blend β̂·m + (1 − β̂)·c."""
    c = cash.reindex(r.index).fillna(0.0)
    y, x = r - c, mkt.reindex(r.index) - c
    beta = float(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1))
    return y - beta * x, beta


def newey_west_ols(y: pd.Series, X: pd.DataFrame, lags: int = 5) -> dict:
    """OLS with an intercept and Newey–West (Bartlett) standard errors."""
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    Y = df["y"].to_numpy()
    Z = np.column_stack([np.ones(len(df)), df[X.columns].to_numpy()])
    zz_inv = np.linalg.inv(Z.T @ Z)
    b = zz_inv @ Z.T @ Y
    u = Y - Z @ b
    g = Z * u[:, None]
    S = g.T @ g
    for lag in range(1, lags + 1):
        w = 1 - lag / (lags + 1)
        gl = g[lag:].T @ g[:-lag]
        S += w * (gl + gl.T)
    V = zz_inv @ S @ zz_inv
    se = np.sqrt(np.diag(V))
    names = ["alpha", *X.columns]
    return {
        "coef": dict(zip(names, b.tolist(), strict=True)),
        "t": dict(zip(names, (b / se).tolist(), strict=True)),
        "alpha_ann": float(b[0] * 252),
        "n": len(df),
    }


def bond_excess(pit: PITStore, dates: pd.DatetimeIndex, cash: pd.Series) -> pd.Series:
    """10-year Treasury excess-return proxy from DGS10 (attribution only, contemporaneous):
    r_B = y_{t−1}/252 − D·Δy_t − cash."""
    o = pit.get_observations(eod_available_at(dates[-1]), fields=["value"], ids=["MACRO:DGS10"])
    y = o.set_index("effective_at")["value"].sort_index().astype(float) / 100.0
    y = y.reindex(y.index.union(dates)).ffill().reindex(dates)
    rb = y.shift(1) / 252 - DURATION * y.diff()
    return (rb - cash.reindex(dates).fillna(0.0)).fillna(0.0)


def _load_trials():
    return [
        json.loads(x) for x in Path("research/trials.jsonl").read_text().splitlines() if x.strip()
    ]


def _latest(rows, strategy, tag):
    out = {}
    for r in rows:
        if r["strategy"] == strategy and r.get("tag") == tag and r["status"] == "ok":
            out[json.dumps(r["params"], sort_keys=True)] = r
    return out


def _series(rec) -> pd.Series:
    return pd.read_parquet(rec["returns_path"]).median(axis=1)


def _yearly(r):
    return r.groupby(r.index.year).apply(lambda g: float(np.log1p(g).sum()))


def _tiebreak(k):
    p = json.loads(k)
    return (("vol", "beta").index(p["measure"]), (4, 3).index(p["k"]))


def _neighbour_params(p: dict) -> list[dict]:
    """Grid configs differing in one dimension, k ± 1, windows ×0.5 / ×1.5."""
    other_m = "vol" if p["measure"] == "beta" else "beta"
    other_k = 4 if p["k"] == 3 else 3
    out_k = 2 if p["k"] == 3 else 5
    return [
        {"measure": other_m, "k": p["k"]},
        {"measure": p["measure"], "k": other_k},
        {"measure": p["measure"], "k": out_k},
        {"measure": p["measure"], "k": p["k"], "wmult": 0.5},
        {"measure": p["measure"], "k": p["k"], "wmult": 1.5},
    ]


def _holdings(pit, dates, params, ids=None, offset: int = 0) -> pd.DataFrame:
    """Target weights at each (offset) month-end decision over development."""
    strat = factory(params, ids)()
    mask = pd.Series(dates.to_period("M"), index=dates)
    mask = (mask != mask.shift(-1)).to_numpy()
    if offset:
        mask = np.concatenate([mask[offset:], np.zeros(offset, dtype=bool)])
    rows = {}
    for d in dates[mask]:
        rows[d] = strat.target(eod_available_at(d), pit)
    return pd.DataFrame(rows).T.fillna(0.0)


def report():
    commit = git_commit()
    pit, dates, rate = _setup()
    cash = (rate / 252).reindex(dates).ffill().fillna(0.0)
    rows = _load_trials()
    latest = _latest(rows, "S003", "grid")
    keys = list(latest)
    T = pd.DataFrame({k: _series(latest[k]) for k in keys})
    n_grid = {
        s: sum(1 for r in rows if r["strategy"] == s and r.get("tag") == "grid")
        for s in N_DSR_STRATEGIES
    }
    n_dsr = sum(n_grid.values())

    ew = _run(
        pit,
        dates,
        rate,
        {"freq": "M"},
        tag="benchmark",
        fac=lambda: EqualWeight(ids=SECTORS),
        name="BENCH_EW_sectors",
    )
    spy = _run(
        pit,
        dates,
        rate,
        {"freq": "M"},
        tag="benchmark",
        fac=lambda: BuyAndHold({SPY: 1.0}),
        ids=[SPY],
        name="BENCH_SPY_S003",
    )

    act = {k: beta_active(T[k], ew, cash) for k in keys}
    A = pd.DataFrame({k: act[k][0] for k in keys})
    beta = {k: act[k][1] for k in keys}
    X = T.sub(cash, axis=0)  # excess of cash

    sr_x = X.apply(M.sharpe)
    sr_a = A.apply(M.sharpe)
    se1 = float(np.median([M.sharpe_se(X[k]) for k in keys]))
    se1a = float(np.median([M.sharpe_se(A[k]) for k in keys]))
    var_x = max(float(sr_x.var(ddof=1)), se1**2)
    var_a = max(float(sr_a.var(ddof=1)), se1a**2)
    dsr_x = {k: M.deflated_sharpe_ratio(X[k], n_dsr, var_x) for k in keys}
    dsr_a = {k: M.deflated_sharpe_ratio(A[k], n_dsr, var_a) for k in keys}
    n_eff_s003 = M.effective_trials(T)
    n_eff_s003_active = M.effective_trials(A)
    pbo_a16 = M.pbo(A, n_blocks=16)["pbo"]
    pbo_a_s = {s: M.pbo(A, n_blocks=s)["pbo"] for s in range(8, 21, 2)}
    pbo_x16 = M.pbo(X, n_blocks=16)["pbo"]

    # selection: highest active DSR subject to neighbour stability on active Sharpe
    order = sorted(keys, key=lambda k: (-round(dsr_a[k], 2), _tiebreak(k)))
    nb_runs, stability, chosen = {}, {}, None
    for k in order:
        p = json.loads(k)
        nb_sr = []
        for q in _neighbour_params(p):
            kk = json.dumps(q, sort_keys=True)
            if kk in latest:
                nb_sr.append(float(sr_a[kk]))
                continue
            if kk not in nb_runs:
                nb_runs[kk] = _run(pit, dates, rate, q, tag="robustness")
            nb_sr.append(M.sharpe(beta_active(nb_runs[kk], ew, cash)[0]))
        stability[k] = {
            "ratio": float(np.median(nb_sr) / sr_a[k]) if sr_a[k] > 0 else 0.0,
            "neighbours_active_sr": nb_sr,
        }
        if stability[k]["ratio"] >= 0.70:
            chosen = k
            break
    stable_found = chosen is not None
    if chosen is None:
        print("No configuration is stable: kill criterion 6")
        chosen = order[0]
    params = json.loads(chosen)
    r, a, b = T[chosen], A[chosen], beta[chosen]
    x = X[chosen]
    static_beta = b * ew + (1 - b) * cash

    # robustness: costs, delay, rebalance offsets
    rob = {}
    for mult in (1.5, 2.0):
        rob[f"costs_x{mult}"] = _run(
            pit, dates, rate, params, tag="robustness", costs=CostModel().scaled(mult)
        )
    rob["delay_+1"] = _run(pit, dates, rate, params, tag="robustness", delay=1)
    for off in range(1, 6):
        rob[f"offset_{off}"] = _run(pit, dates, rate, {**params, "offset": off}, tag="robustness")
    rob_stats = {}
    for kname, v in rob.items():
        av, bv = beta_active(v, ew, cash)
        rob_stats[kname] = {
            "sharpe_x": M.sharpe(v - cash),
            "active_sharpe": M.sharpe(av),
            "active_dsr": M.deflated_sharpe_ratio(av, n_dsr, var_a),
            "beta": bv,
            "cagr": M.cagr(v),
        }
    offs = [sr_a[chosen]] + [rob_stats[f"offset_{o}"]["active_sharpe"] for o in range(1, 6)]

    # leave-one-sector-out: strategy and EW benchmark both on the reduced universe
    loso = {}
    for s in SECTORS:
        ids = [i for i in SECTORS if i != s]
        rs = _run(
            pit,
            dates,
            rate,
            {**params, "drop": s},
            tag="robustness",
            fac=factory(params, ids),
            ids=ids,
        )
        es = _run(
            pit,
            dates,
            rate,
            {"freq": "M", "drop": s},
            tag="benchmark",
            fac=lambda ids=ids: EqualWeight(ids=ids),
            ids=ids,
            name="BENCH_EW_sectors",
        )
        av, bv = beta_active(rs, es, cash)
        loso[s] = {"active_sharpe": M.sharpe(av), "beta": bv, "active_ann": float(av.mean() * 252)}

    # concentration of active P&L
    ya = _yearly(a)
    top_year = int(ya.idxmax())
    top_year_share = float(ya.max() / ya.sum()) if ya.sum() > 0 else float("inf")
    loyo = {}
    for y in ya.index:
        g = a[a.index.year != y]
        s_, se = M.sharpe(g), M.sharpe_se(g)
        loyo[int(y)] = {"sr": s_, "se": se, "z": s_ / se if se > 0 else 0.0}
    loyo_min = min(loyo.items(), key=lambda kv: kv[1]["z"])

    # factor regressions (Newey–West)
    rb = bond_excess(pit, dates, cash)
    ew_x = ew - cash
    spy_x = spy - cash
    reg_ew = newey_west_ols(x, pd.DataFrame({"ew": ew_x}))
    reg_ew_bond = newey_west_ols(x, pd.DataFrame({"ew": ew_x, "bond": rb}))
    reg_spy = newey_west_ols(x, pd.DataFrame({"spy": spy_x}))
    reg_spy_bond = newey_west_ols(x, pd.DataFrame({"spy": spy_x, "bond": rb}))

    # static average weights (informational: is the dynamic rank more than a static tilt?)
    H = _holdings(pit, dates, params)
    avg_w = H.mean()
    avg_w = (avg_w[avg_w > 0] / avg_w[avg_w > 0].sum()).to_dict()
    stat = _run(
        pit,
        dates,
        rate,
        {"weights": {k: round(v, 4) for k, v in avg_w.items()}},
        tag="benchmark",
        fac=lambda: BuyAndHold(avg_w),
        name="S003_static_avg",
    )
    a_stat, b_stat = beta_active(stat, ew, cash)
    a_vs_stat, _ = beta_active(r, stat, cash)

    # holdings statistics
    held = (H > 0).astype(int)
    changes = int((held.diff().abs().sum(axis=1) > 0).sum() - 1)
    share_held = held.mean().sort_values(ascending=False).to_dict()
    spells = []
    for c in held.columns:
        n = 0
        for v in held[c].to_numpy():
            if v:
                n += 1
            elif n:
                spells.append(n)
                n = 0
        if n:
            spells.append(n)

    # regimes (absolute in excess of cash, and active)
    vol = ew.rolling(63).std().shift(1)
    trend = np.log1p(ew).rolling(252).sum().shift(1)
    rb_level = rb.rolling(252).sum().shift(1)
    reg = pd.DataFrame(index=r.index)
    reg["vol"] = np.where(vol > vol.expanding().median(), "high_vol", "low_vol")
    reg["mkt"] = np.where(trend > 0, "mkt_up_12m", "mkt_down_12m")
    reg["rates"] = np.where(rb_level > 0, "bonds_up_12m(rates_falling)", "bonds_down_12m")
    regimes = []
    for col in ("vol", "mkt", "rates"):
        for kname, idx in r.groupby(reg[col]).groups.items():
            regimes.append(
                {
                    "regime": kname,
                    "days": len(idx),
                    "sharpe_x": M.sharpe(x[idx]),
                    "ew_sharpe_x": M.sharpe(ew_x[idx]),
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
                "ew_sharpe_x": M.sharpe(ew_x[lo:hi]),
                "active_ann": float(a[lo:hi].mean() * 252),
                "active_sr": M.sharpe(a[lo:hi]),
            }
        )

    # monthly active hit rate with a 95% CI
    am = a.groupby(a.index.to_period("M")).sum()
    hit = float((am > 0).mean())
    hit_hw = float(1.96 * np.sqrt(hit * (1 - hit) / len(am)))

    # prior-art: correlation with earlier strategies (total and active)
    prior = {}
    s2p = Path("research/reports/S002/selected_series.parquet")
    if s2p.exists():
        s2 = pd.read_parquet(s2p)
        prior["S002_total"] = float(r.corr(s2["strategy"]))
        prior["S002_active"] = float(a.corr(s2["active"]))
    s1 = _latest(rows, "S001", "grid").get(
        json.dumps({"gate": True, "lookback": 126, "top_q": 0.1}, sort_keys=True)
    )
    if s1:
        prior["S001_total"] = float(r.corr(_series(s1)))
    prior["max_corr_with_grid_of_S001_S002"] = float(
        max(
            abs(r.corr(_series(v)))
            for s in ("S001", "S002")
            for v in _latest(rows, s, "grid").values()
        )
    )

    # drawdowns and RISK.md budget
    from claudetrade.portfolio.dynamic_budget import (
        OwnerPrimitives,
        drawdown_quantiles,
        target_budget,
    )

    owner = OwnerPrimitives()
    defl_sr = M.deflated_sharpe_estimate(float(sr_x[chosen]), n_dsr, var_x)
    budget = target_budget(r, owner, deflated_sr_ann=max(defl_sr, 0.0), seed=SEED)
    vol_r = M.volatility(r)
    scale = min(budget.sigma_target / vol_r, 1.0) if vol_r > 0 else 0.0
    dd = drawdown_quantiles(r, seed=SEED)
    dd_star = drawdown_quantiles(r * scale, seed=SEED)
    dd_ew = drawdown_quantiles(ew, seed=SEED)
    ew_vm = ew * (vol_r / M.volatility(ew))
    dd_ew_vm = drawdown_quantiles(ew_vm, seed=SEED)

    res = Engine(pit, rebalance="M", cash_rate=rate).run(
        factory(params)(), dates[0], dates[-1], ids=SECTORS
    )
    kill = {
        "1_active_dsr": dsr_a[chosen],
        "2_abs_dsr_x": dsr_x[chosen],
        "2_active_pbo_S16": pbo_a16,
        "3_beta_matched_excess_cagr": M.cagr(r) - M.cagr(static_beta),
        "4_active_dsr_costs_x2": rob_stats["costs_x2.0"]["active_dsr"],
        "4_active_sr_delay1": rob_stats["delay_+1"]["active_sharpe"],
        "4_mean_active_sr_offsets": float(np.mean(offs)),
        "5_top_year_share": top_year_share,
        "5_loyo_min_z": loyo_min[1]["z"],
        "5_loso_min_active_sr": min(v["active_sharpe"] for v in loso.values()),
        "6_stable_config_found": stable_found,
        "7_rate_adj_alpha_t": reg_ew_bond["t"]["alpha"],
        "8_dd90_at_sigma_star": dd_star["dd90"],
    }
    out = {
        "commit": commit,
        "snapshots": SNAPSHOTS,
        "cv": CV,
        "seed": SEED,
        "chosen": params,
        "grid_trials_logged": n_grid,
        "n_for_dsr": n_dsr,
        "n_eff": {"S003_total": n_eff_s003, "S003_active": n_eff_s003_active},
        "beta_vs_ew": beta,
        "sr_excess_cash": dict(sr_x),
        "active_sr": dict(sr_a),
        "active_sr_se": {k: M.sharpe_se(A[k]) for k in keys},
        "dsr_excess_cash": dsr_x,
        "active_dsr": dsr_a,
        "var_used": {"excess": var_x, "active": var_a},
        "stability": stability,
        "pbo_active_S16": pbo_a16,
        "pbo_active_by_S": pbo_a_s,
        "pbo_excess_S16": pbo_x16,
        "deflated_sr_excess": defl_sr,
        "summary": M.summary(r),
        "sharpe_excess_cash": M.sharpe(x),
        "summary_ew": M.summary(ew),
        "ew_sharpe_excess": M.sharpe(ew_x),
        "summary_spy": M.summary(spy),
        "spy_sharpe_excess": M.sharpe(spy_x),
        "summary_beta_matched": M.summary(static_beta),
        "summary_vol_matched_ew": M.summary(ew_vm),
        "active_ann_mean": float(a.mean() * 252),
        "active_ann_vol": float(a.std() * np.sqrt(252)),
        "regressions": {
            "ew": reg_ew,
            "ew+bond": reg_ew_bond,
            "spy": reg_spy,
            "spy+bond": reg_spy_bond,
        },
        "static_avg_weights": avg_w,
        "static_avg": {
            "summary": M.summary(stat),
            "active_sr_vs_ew": M.sharpe(a_stat),
            "beta_vs_ew": b_stat,
            "strategy_active_sr_vs_static_avg": M.sharpe(a_vs_stat),
        },
        "robustness": rob_stats,
        "offset_active_sr": offs,
        "neighbours_run": {k: M.sharpe(beta_active(v, ew, cash)[0]) for k, v in nb_runs.items()},
        "loso": loso,
        "active_by_year_log": {int(k): float(v) for k, v in ya.items()},
        "top_year": top_year,
        "top_year_share_active": top_year_share,
        "years_positive_active": int((ya > 0).sum()),
        "years": len(ya),
        "loyo_min": [loyo_min[0], loyo_min[1]],
        "regimes": regimes,
        "monthly_active_hit_rate": [hit, hit_hw, len(am)],
        "holdings": {
            "decisions": len(H),
            "months_with_change": changes,
            "share_of_months_held": share_held,
            "median_spell_months": float(np.median(spells)),
            "n_spells": len(spells),
        },
        "turnover_ann": float(res.daily["turnover"].sum() / (len(res.daily) / 252)),
        "costs_ann_bp": float(
            (res.daily["costs"] / res.daily["nav"].shift(1)).sum() / (len(res.daily) / 252) * 1e4
        ),
        "prior_art_corr": prior,
        "dd_strategy": dd,
        "dd_ew": dd_ew,
        "dd_ew_vol_matched": dd_ew_vm,
        "budget": budget.as_dict(),
        "sigma_scale": scale,
        "dd_at_sigma_star": dd_star,
        "mintrl_days_active": M.min_track_record_length(a),
        "mintrl_days_excess": M.min_track_record_length(x),
        "holdout_days": holdout_cfg()["holdout"]["trading_days"],
        "kill_values": kill,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "run.json").write_text(json.dumps(out, indent=2, default=float))
    pd.DataFrame(
        {"strategy": r, "ew": ew, "spy": spy, "beta_matched": static_beta, "active": a}
    ).to_parquet(OUT / "selected_series.parquet")
    H.to_parquet(OUT / "holdings.parquet")
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        run_grid()
