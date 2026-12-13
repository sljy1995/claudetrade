"""S002 trend-timing overlay: grid run and development report.

uv run python -m claudetrade.backtest.run --strategy S002 --split development   (grid)
uv run python -m claudetrade.backtest.s002 report                              (report)

Pre-registration: ``research/ideas/S002.md``. Development data only; the holdout is not
read here.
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
from claudetrade.backtest.run import (
    CV,
    UNIVERSE,
    git_commit,
    holdout_cfg,
    run_config,
    trading_dates,
)
from claudetrade.data.pit import PITStore
from claudetrade.data.schema import eod_available_at
from claudetrade.data.snapshots import SnapshotStore
from claudetrade.data.universe import Universe
from claudetrade.strategies.benchmarks import BuyAndHold, EqualWeight
from claudetrade.strategies.trend_timing import TrendTiming, cash_rate_series

SEED = 11
SPY = "YF:SPY"
SNAPSHOTS = {
    "bars": (
        "yahoo_us_equities",
        "69f77d6653d4cc48533e7ad4de51d2372e37eadcaded43012571055085ab5a5a",
    ),
    "actions": (
        "yahoo_us_equities",
        "4767b2439ddaeb53d9aeca54b8b010fa8d7de26a3e7cc2d62253b1b197cc8094",
    ),
    "alfred": ("alfred_macro", "e43a487d075dcdf91665ce4d436a01a6792e0aced7317b271f3efe86e75711f2"),
    "market": ("fred_market", "f88e63cc0554593ad17dae3cee24d5605665674a1e1e7a2cde10037a8f03e741"),
}
SNAPSHOT_TAG = "yahoo_us_equities@69f77d66;alfred_macro@e43a487d;fred_market@f88e63cc"
DIMS = ("macro", "freq")
OUT = Path("research/reports/S002")


def load_pit(root: str = "data/snapshots") -> PITStore:
    st = SnapshotStore(root)
    obs = pd.concat(
        [
            st.read("observations", *SNAPSHOTS["alfred"]),
            st.read("observations", *SNAPSHOTS["market"]),
        ],
        ignore_index=True,
    )
    return PITStore(
        st.read("bars", *SNAPSHOTS["bars"]),
        st.read("actions", *SNAPSHOTS["actions"]),
        obs,
        {k: f"{n}@{h}" for k, (n, h) in SNAPSHOTS.items()},
        {"SURVIVORSHIP_BIASED"},  # applies to the EW overlay only; SPY itself is not
    )


def grid() -> list[dict]:
    return [
        {"macro": m, "freq": f}
        for m, f in itertools.product(("none", "unrate", "credit"), ("M", "W"))
    ]


def factory(params: dict, weights: dict | None = None, signal_ids=None):
    w = weights or {SPY: 1.0}
    sig = None if signal_ids is not None else SPY
    return lambda: TrendTiming(
        w, signal_id=sig, sma=params.get("sma", 200), macro=params["macro"], signal_ids=signal_ids
    )


def _setup():
    cfg = holdout_cfg()["development"]
    pit = load_pit()
    dates = trading_dates(pit, cfg["start"], cfg["end"])
    rate = cash_rate_series(pit, eod_available_at(dates[-1]))
    return pit, dates, rate


def _run(
    pit, dates, rate, params, tag="grid", costs=None, delay=0, fac=None, ids=(SPY,), name="S002"
):
    return run_config(
        name,
        params,
        pit,
        dates,
        fac or factory(params),
        costs or CostModel(),
        tag=tag,
        delay=delay,
        engine_kw={"rebalance": params.get("freq", "M"), "cash_rate": rate},
        ids=list(ids) if ids else None,
        snapshot=SNAPSHOT_TAG,
    )


def run_grid():
    pit, dates, rate = _setup()
    for p in grid():
        r = _run(pit, dates, rate, p)
        print(p, json.dumps({k: round(v, 3) for k, v in M.summary(r).items()}))


# --- report ----------------------------------------------------------------------------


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


def _neighbours(key, keys):
    p = json.loads(key)
    return [k for k in keys if sum(p[d] != json.loads(k)[d] for d in DIMS) == 1]


def _yearly(r):
    return r.groupby(r.index.year).apply(lambda g: float(np.log1p(g).sum()))


def _exposure(pit, dates, rate, params) -> pd.Series:
    """Daily SPY exposure from a continuous run (for matching and trade stats)."""
    eng = Engine(pit, rebalance=params.get("freq", "M"), cash_rate=rate)
    res = eng.run(factory(params)(), dates[0], dates[-1], ids=[SPY])
    return res


def static_blend(spy: pd.Series, cash: pd.Series, e: float) -> pd.Series:
    return e * spy + (1 - e) * cash.reindex(spy.index).fillna(0.0)


def report():
    commit = git_commit()
    pit, dates, rate = _setup()
    cash = (rate / 252).reindex(dates).ffill().fillna(0.0)
    rows = _load_trials()
    latest = _latest(rows, "S002", "grid")
    keys = list(latest)
    T = pd.DataFrame({k: _series(latest[k]) for k in keys})
    n_s002 = sum(1 for r in rows if r["strategy"] == "S002" and r.get("tag") == "grid")
    n_s001 = sum(1 for r in rows if r["strategy"] == "S001" and r.get("tag") == "grid")
    n_dsr = n_s001 + n_s002  # S002 is a variant of S001: combined cluster count

    spy = _run(
        pit,
        dates,
        rate,
        {"freq": "M"},
        tag="benchmark",
        fac=lambda: BuyAndHold({SPY: 1.0}),
        name="BENCH_SPY_cash",
    )

    # exposure per config from continuous runs; active vs exposure-matched static
    cont = {k: _exposure(pit, dates, rate, json.loads(k)) for k in keys}
    expo = {k: float(cont[k].daily["gross"].mean()) for k in keys}
    A = pd.DataFrame({k: T[k] - static_blend(spy, cash, expo[k]) for k in keys})

    sr = T.apply(M.sharpe)
    sr_a = A.apply(M.sharpe)
    se1 = float(np.median([M.sharpe_se(T[k]) for k in keys]))
    se1a = float(np.median([M.sharpe_se(A[k]) for k in keys]))
    var_used = max(float(sr.var(ddof=1)), se1**2)
    var_used_a = max(float(sr_a.var(ddof=1)), se1a**2)
    dsr = {k: M.deflated_sharpe_ratio(T[k], n_dsr, var_used) for k in keys}
    dsr_a = {k: M.deflated_sharpe_ratio(A[k], n_dsr, var_used_a) for k in keys}
    # N_eff on the combined S001+S002 cluster
    s001 = _latest(rows, "S001", "grid")
    allT = pd.concat([T, pd.DataFrame({"S001:" + k: _series(v) for k, v in s001.items()})], axis=1)
    n_eff_all = M.effective_trials(allT.dropna())
    n_eff_s002 = M.effective_trials(T)
    pbo16 = M.pbo(T, n_blocks=16)["pbo"]
    pbo_s = {s: M.pbo(T, n_blocks=s)["pbo"] for s in range(8, 21, 2)}
    pbo_a16 = M.pbo(A, n_blocks=16)["pbo"]

    # selection: highest active DSR, stability on absolute Sharpe incl. SMA 150/250
    order = sorted(keys, key=lambda k: (-round(dsr_a[k], 2), _tiebreak(k)))
    sma_runs, stability, chosen = {}, {}, None
    for k in order:
        p = json.loads(k)
        for sma in (150, 250):
            kk = json.dumps({**p, "sma": sma}, sort_keys=True)
            if kk not in sma_runs:
                sma_runs[kk] = _run(pit, dates, rate, {**p, "sma": sma}, tag="robustness")
        nb = [sr[n] for n in _neighbours(k, keys)]
        nb += [M.sharpe(sma_runs[json.dumps({**p, "sma": s}, sort_keys=True)]) for s in (150, 250)]
        stability[k] = float(np.median(nb) / sr[k]) if sr[k] > 0 else 0.0
        if stability[k] >= 0.70:
            chosen = k
            break
    if chosen is None:
        print("No configuration is stable: kill criterion 6")
        chosen = order[0]
    params = json.loads(chosen)
    r, a, e = T[chosen], A[chosen], expo[chosen]
    static = static_blend(spy, cash, e)

    # robustness
    rob = {}
    for mult in (1.5, 2.0):
        rob[f"costs_x{mult}"] = _run(
            pit, dates, rate, params, tag="robustness", costs=CostModel().scaled(mult)
        )
    rob["delay_+1"] = _run(pit, dates, rate, params, tag="robustness", delay=1)
    rob_stats = {
        k: {
            "sharpe": M.sharpe(v),
            "dsr": M.deflated_sharpe_ratio(v, n_dsr, var_used),
            "active_sharpe": M.sharpe(v - static),
            "cagr": M.cagr(v),
        }
        for k, v in rob.items()
    }
    sma_stats = {
        k: {"sharpe": M.sharpe(v), "active_sharpe": M.sharpe(v - static)}
        for k, v in sma_runs.items()
    }

    # secondary: EW-universe overlay vs EW buy-and-hold at matched exposure (biased universe)
    uni = Universe.from_yaml(UNIVERSE)
    ids = sorted(uni.members_df["security_id"])
    ew_w = {i: 1.0 / len(ids) for i in ids}

    class EWTiming(TrendTiming):
        def target(self, as_of, pit_):
            if self.risk_off(as_of, pit_):
                return pd.Series(dtype=float)
            return EqualWeight(universe=uni).target(as_of, pit_)

    ew_t = _run(
        pit,
        dates,
        rate,
        params,
        tag="robustness",
        name="S002_EW_overlay",
        ids=None,
        fac=lambda: EWTiming(ew_w, signal_id=None, sma=200, macro=params["macro"], signal_ids=ids),
    )
    ew_bh = _run(
        pit,
        dates,
        rate,
        {"freq": params["freq"]},
        tag="benchmark",
        name="BENCH_EW_universe_cash",
        ids=None,
        fac=lambda: EqualWeight(universe=uni),
    )
    ew_static = static_blend(ew_bh, cash, e)
    ew_active_sr = M.sharpe(ew_t - ew_static)

    # concentration of active P&L
    ya = _yearly(a)
    pos = ya[ya > 0]
    top_year = int(ya.idxmax())
    top_year_share = float(ya.max() / ya.sum()) if ya.sum() > 0 else float("inf")
    loyo = {}
    for y in ya.index:
        g = a[a.index.year != y]
        s, se = M.sharpe(g), M.sharpe_se(g)
        loyo[int(y)] = {"sr": s, "se": se, "z": s / se if se > 0 else 0.0}
    loyo_min = min(loyo.items(), key=lambda kv: kv[1]["z"])

    # regimes (absolute and active)
    vol = spy.rolling(63).std().shift(1)
    trend = np.log1p(spy).rolling(252).sum().shift(1)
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
                    "sharpe": M.sharpe(r[idx]),
                    "active_ann": float(a[idx].mean() * 252),
                }
            )
    for era, (x, y) in {
        "2000-02": ("2000", "2002"),
        "2003-07": ("2003", "2007"),
        "2008-09": ("2008", "2009"),
        "2010-14": ("2010", "2014"),
        "2015-21": ("2015", "2021"),
    }.items():
        regimes.append(
            {
                "regime": era,
                "days": len(r[x:y]),
                "sharpe": M.sharpe(r[x:y]),
                "active_ann": float(a[x:y].mean() * 252),
            }
        )

    # trade / state stats from the continuous run
    res = cont[chosen]
    g = (res.daily["gross"] > 0.5).astype(int)
    switches = int((g.diff().abs() > 0).sum())
    off_spells = _spells(1 - g)
    on_spells = _spells(g)

    # drawdowns: vol-matched comparison and RISK.md budget
    from claudetrade.portfolio.dynamic_budget import (
        OwnerPrimitives,
        drawdown_quantiles,
        target_budget,
    )

    owner = OwnerPrimitives()
    dd = drawdown_quantiles(r, seed=SEED)
    vol_r = M.volatility(r)
    static_vm = static * (vol_r / M.volatility(static))
    dd_static_vm = drawdown_quantiles(static_vm, seed=SEED)
    dd_spy = drawdown_quantiles(spy, seed=SEED)
    defl_sr = M.deflated_sharpe_estimate(sr[chosen], n_dsr, var_used)
    budget = target_budget(r, owner, deflated_sr_ann=max(defl_sr, 0.0), seed=SEED)
    scale = min(budget.sigma_target / vol_r, 1.0) if vol_r > 0 else 0.0
    dd_star = drawdown_quantiles(r * scale, seed=SEED)

    out = {
        "commit": commit,
        "snapshots": SNAPSHOTS,
        "cv": CV,
        "seed": SEED,
        "chosen": params,
        "grid_trials_logged": {"S002": n_s002, "S001": n_s001, "used_for_dsr": n_dsr},
        "n_eff": {"S002": n_eff_s002, "S001+S002": n_eff_all},
        "sr": dict(sr),
        "active_sr": dict(sr_a),
        "dsr": dsr,
        "active_dsr": dsr_a,
        "exposure": expo,
        "stability": stability,
        "pbo_S16": pbo16,
        "pbo_by_S": pbo_s,
        "pbo_active_S16": pbo_a16,
        "deflated_sr": defl_sr,
        "summary": M.summary(r),
        "summary_static": M.summary(static),
        "summary_spy": M.summary(spy),
        "excess_cagr_vs_static": M.cagr(r) - M.cagr(static),
        "corr_spy": float(r.corr(spy)),
        "robustness": rob_stats,
        "sma": sma_stats,
        "ew_overlay": {
            "sharpe": M.sharpe(ew_t),
            "ew_bh_sharpe": M.sharpe(ew_bh),
            "active_sr": ew_active_sr,
            "max_dd": M.max_drawdown(ew_t),
            "ew_bh_max_dd": M.max_drawdown(ew_bh),
        },
        "active_by_year_log": {int(k): float(v) for k, v in ya.items()},
        "top_year": top_year,
        "top_year_share_active": top_year_share,
        "years_positive_active": int((ya > 0).sum()),
        "years": len(ya),
        "positive_share_sum": float(pos.sum()),
        "loyo_min": [loyo_min[0], loyo_min[1]],
        "regimes": regimes,
        "switches": switches,
        "risk_off_share": float((1 - g).mean()),
        "spells_off_days": _desc(off_spells),
        "spells_on_days": _desc(on_spells),
        "turnover_ann": float(res.daily["turnover"].sum() / (len(res.daily) / 252)),
        "dd_strategy": dd,
        "dd_static_vol_matched": dd_static_vm,
        "dd_spy": dd_spy,
        "budget": budget.as_dict(),
        "sigma_scale": scale,
        "dd_at_sigma_star": dd_star,
        "mintrl_days": M.min_track_record_length(r),
        "mintrl_days_active": M.min_track_record_length(a),
        "holdout_days": holdout_cfg()["holdout"]["trading_days"],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "run.json").write_text(json.dumps(out, indent=2, default=float))
    pd.DataFrame({"strategy": r, "static": static, "spy": spy, "active": a}).to_parquet(
        OUT / "selected_series.parquet"
    )
    print(json.dumps(out, indent=1, default=float))


def _tiebreak(k):
    p = json.loads(k)
    return (("none", "unrate", "credit").index(p["macro"]), ("M", "W").index(p["freq"]))


def _spells(x: pd.Series) -> list[int]:
    out, n = [], 0
    for v in x.to_numpy():
        if v:
            n += 1
        elif n:
            out.append(n)
            n = 0
    if n:
        out.append(n)
    return out


def _desc(v):
    return {
        "n": len(v),
        "median": float(np.median(v)) if v else 0.0,
        "max": int(max(v)) if v else 0,
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        run_grid()
