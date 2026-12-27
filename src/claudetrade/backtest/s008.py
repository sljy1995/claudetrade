"""S008 short-horizon trend timing in BTC and ETH (crypto sleeve): grid run and report.

uv run python -m claudetrade.backtest.run --strategy S008 --split development   (grid)
uv run python -m claudetrade.backtest.s008 report                              (report)

Pre-registration: ``research/ideas/S008.md``. Holdout: ``research/holdout_crypto.yaml``.
Development data only: every run is cut at the development end date, and the PIT store
can't see bars available after a decision time inside that window.

Calendar: UTC calendar days, 365 per year (annualisation and cash accrual).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from claudetrade.backtest import metrics as M
from claudetrade.backtest import neff
from claudetrade.backtest.costs import IBKR_CRYPTO
from claudetrade.backtest.engine import Engine
from claudetrade.backtest.run import CV, git_commit, run_config
from claudetrade.data.pit import PITStore
from claudetrade.data.snapshots import SnapshotStore
from claudetrade.data.sources.yahoo import crypto_available_at
from claudetrade.strategies.multi_trend import MultiMarketTrend
from claudetrade.strategies.trend_timing import cash_rate_series

SEED = 17
P = 365
BTC, ETH = "YF:BTC-USD", "YF:ETH-USD"
COINS = [BTC, ETH]
SNAPSHOTS = {
    "bars": ("yahoo_crypto", "794c4e137ab91ac60aaa8a8290a56b28a272cd9160c068c831d0539f2c262048"),
    "actions": (
        "yahoo_crypto",
        "8d184796e36519e5ef6d929203cd95431f6e5946fb4b4345083ccb08f6834aa3",
    ),
    "market": (
        "fred_market_s008",
        "f858e20e13d3eb3d88586eb044e5811d866b36b6ba1c2fe6f424b6c124901563",
    ),
}
SNAPSHOT_TAG = "yahoo_crypto@794c4e13;fred_market_s008@f858e20e"
GRID_L = (7, 14, 28, 56)
TIE_ORDER = (28, 14, 56, 7)
MIN_HISTORY = 90
VOL_WINDOW = 90
HOLD = "BENCH_S008_hold"
OUT = Path("research/reports/S008")
HOLDOUT_FILE = Path("research/holdout_crypto.yaml")


def holdout_crypto() -> dict:
    return yaml.safe_load(HOLDOUT_FILE.read_text())


def load_pit(root: str = "data/snapshots") -> PITStore:
    st = SnapshotStore(root)
    return PITStore(
        st.read("bars", *SNAPSHOTS["bars"]),
        st.read("actions", *SNAPSHOTS["actions"]),
        st.read("observations", *SNAPSHOTS["market"]),
        {k: f"{n}@{h}" for k, (n, h) in SNAPSHOTS.items()},
        set(),  # two-coin universe, disclosed as mildly ex post in the idea file
    )


def coin_dates(pit: PITStore, sid: str, start, end) -> pd.DatetimeIndex:
    d = pd.DatetimeIndex(sorted(pit.bars.loc[pit.bars["security_id"] == sid, "date"].unique()))
    return d[(d >= pd.Timestamp(start)) & (d <= pd.Timestamp(end))]


def grid() -> list[dict]:
    return [{"L": L} for L in GRID_L]


def factory(params: dict, ids=None):
    ids = list(ids or COINS)
    signal = "all_on" if params.get("signal") == "all_on" else "tsmom"
    kw = dict(
        signal=signal,
        weighting=params.get("weighting", "equal"),
        lookback=int(params.get("L", 28)),
        vol_window=VOL_WINDOW,
        periods_per_year=P,
        min_history=MIN_HISTORY,
    )
    return lambda: MultiMarketTrend(ids, **kw)


def _setup():
    cfg = holdout_crypto()["development"]
    pit = load_pit()
    dates = coin_dates(pit, BTC, cfg["start"], cfg["end"])
    rate = cash_rate_series(pit, crypto_available_at(dates[-1]))
    return pit, dates, rate


def _engine_kw(rate, params):
    return {
        "rebalance": 1 if params.get("freq") == "D" else "W",
        "cash_rate": rate,
        "rebalance_offset": int(params.get("offset", 0)),
        "periods_per_year": P,
    }


def _run(pit, dates, rate, params, tag="grid", costs=None, delay=0, ids=None, name="S008"):
    ids = list(ids or COINS)
    return run_config(
        name,
        params,
        pit,
        dates,
        factory(params, ids),
        costs or IBKR_CRYPTO,
        tag=tag,
        delay=delay,
        engine_kw=_engine_kw(rate, params),
        ids=ids,
        snapshot=SNAPSHOT_TAG,
        periods=P,
        delay_ref=ids[0],
        split_meta={"holdout_file": str(HOLDOUT_FILE)},
    )


def _hold_params(params: dict) -> dict:
    p = {"signal": "all_on", "weighting": params.get("weighting", "equal")}
    for k in ("single", "freq", "offset"):
        if k in params:
            p[k] = params[k]
    return p


def _continuous(pit, dates, rate, params, ids=None, costs=None):
    """One continuous run over development (exposure and absolute metrics; no flat starts)."""
    ids = list(ids or COINS)
    eng = Engine(pit, costs=costs or IBKR_CRYPTO, **_engine_kw(rate, params))
    return eng.run(factory(params, ids)(), dates[0], dates[-1], ids=ids)


def run_grid():
    pit, dates, rate = _setup()
    _run(pit, dates, rate, _hold_params({}), tag="benchmark", name=HOLD)
    for p in grid():
        r = _run(pit, dates, rate, p)
        print(p, json.dumps({k: round(v, 3) for k, v in M.summary(r, P).items()}))


def _yearly(a: pd.Series) -> pd.Series:
    return a.groupby(a.index.year).apply(lambda g: float(np.log1p(g).sum()))


def _sr(x):
    return M.sharpe(x, P)


def report():
    commit = git_commit()
    pit, dates, rate = _setup()
    cash = (rate / P).reindex(dates).ffill().fillna(0.0)
    rows = neff.load_trials()
    latest = neff.latest(rows, "S008", "grid")
    keys = sorted(latest, key=lambda k: json.loads(k)["L"])
    T = pd.DataFrame({k: neff.series(latest[k]) for k in keys})
    hold_rec = list(neff.latest(rows, HOLD, "benchmark", _hold_params({})).values())[-1]
    H = neff.series(hold_rec)

    cont = {k: _continuous(pit, dates, rate, json.loads(k)) for k in keys}
    expo = {k: float(cont[k].daily["gross"].mean()) for k in keys}

    def static(e, hold=H):
        return e * hold + (1 - e) * cash.reindex(hold.index).fillna(0.0)

    A = pd.DataFrame({k: T[k] - static(expo[k]) for k in keys})
    X = T.sub(cash, axis=0)

    # N_eff across all strategies (weekly CAPM residuals; RESEARCH.md §3)
    resid = neff.active_residuals(rows, rate)
    n_eff, n_eff_detail = neff.n_eff(resid)
    prior = {k: v for k, v in resid.items() if not k.startswith("S008:")}
    PW = neff.weekly_active_matrix({**prior, **{f"S008:{k}": resid[f"S008:{k}"] for k in keys}})
    max_corr_prior = {
        k: float(
            PW[[c for c in PW if not c.startswith("S008:")]].corrwith(PW[f"S008:{k}"]).abs().max()
        )
        for k in keys
    }

    sr_x, sr_a = X.apply(_sr), A.apply(_sr)
    se1 = float(np.median([M.sharpe_se(X[k], P) for k in keys]))
    se1a = float(np.median([M.sharpe_se(A[k], P) for k in keys]))
    var_x = max(float(sr_x.var(ddof=1)), se1**2)
    var_a = max(float(sr_a.var(ddof=1)), se1a**2)
    dsr_x = {k: M.deflated_sharpe_ratio(X[k], n_eff, var_x, P) for k in keys}
    dsr_a = {k: M.deflated_sharpe_ratio(A[k], n_eff, var_a, P) for k in keys}
    pbo_a16 = M.pbo(A, n_blocks=16)["pbo"]
    pbo_a_s = {s: M.pbo(A, n_blocks=s)["pbo"] for s in range(8, 21, 2)}

    # selection (pre-registered): highest active DSR; neighbours L×0.5, L×2 ≥ 70%
    def tie(k):
        return TIE_ORDER.index(json.loads(k)["L"])

    order = sorted(keys, key=lambda k: (-round(dsr_a[k], 2), tie(k)))
    nb_cache: dict[int, float] = {}

    def active_sr_for_L(L):
        kk = json.dumps({"L": L}, sort_keys=True)
        if kk in latest:
            return float(sr_a[kk])
        if L not in nb_cache:
            q = {"L": L}
            rr = _run(pit, dates, rate, q, tag="robustness")
            e = float(_continuous(pit, dates, rate, q).daily["gross"].mean())
            nb_cache[L] = _sr(rr - static(e))
        return nb_cache[L]

    stability, chosen = {}, None
    for k in order:
        L = json.loads(k)["L"]
        nb = [active_sr_for_L(max(2, int(round(L * 0.5)))), active_sr_for_L(L * 2)]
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
    stat = static(e)

    # beta-matched secondary (reported only)
    beta_res = neff.residual(r, H, cash)

    # robustness
    rob = {}
    for mult in (1.5, 2.0):
        rob[f"costs_x{mult}"] = _run(
            pit, dates, rate, params, tag="robustness", costs=IBKR_CRYPTO.scaled(mult)
        )
    rob["delay_+1"] = _run(pit, dates, rate, params, tag="robustness", delay=1)
    for off in range(1, 7):
        rob[f"offset_{off}"] = _run(pit, dates, rate, {**params, "offset": off}, tag="robustness")
    rob_stats = {
        kname: {
            "sharpe_x": _sr(v - cash),
            "active_sharpe": _sr(v - stat),
            "active_dsr": M.deflated_sharpe_ratio(v - stat, n_eff, var_a, P),
            "cagr": M.cagr(v, P),
        }
        for kname, v in rob.items()
    }
    offs = [float(sr_a[chosen])] + [rob_stats[f"offset_{o}"]["active_sharpe"] for o in range(1, 7)]

    # variants with their own matched static (inverse-vol slots, daily decisions)
    variants = {}
    for vname, vp in {
        "invvol": {**params, "weighting": "invvol"},
        "daily": {**params, "freq": "D"},
    }.items():
        rv = _run(pit, dates, rate, vp, tag="robustness")
        hv = _run(pit, dates, rate, _hold_params(vp), tag="benchmark", name=HOLD)
        ev = float(_continuous(pit, dates, rate, vp).daily["gross"].mean())
        variants[vname] = {
            "active_sr": _sr(rv - static(ev, hv)),
            "sharpe_x": _sr(rv - cash),
            "exposure": ev,
        }

    # breadth: each coin alone vs its own exposure-matched buy-and-hold
    cfg = holdout_crypto()["development"]
    breadth = {}
    for c in COINS:
        cd = coin_dates(pit, c, cfg["start"], cfg["end"])
        p1 = {**params, "single": c}
        rs = _run(pit, cd, rate, p1, tag="robustness", ids=[c])
        bh = _run(pit, cd, rate, _hold_params(p1), tag="benchmark", ids=[c], name=HOLD)
        em = float(_continuous(pit, cd, rate, p1, ids=[c]).daily["gross"].mean())
        cc = cash.reindex(cd).ffill().fillna(0.0)
        am = rs - (em * bh + (1 - em) * cc)
        live = am.index[am.index >= cd[0] + pd.Timedelta(days=MIN_HISTORY)]
        breadth[c] = {
            "active_sr": _sr(am[live]),
            "active_sr_se": M.sharpe_se(am[live], P),
            "exposure": em,
            "sr_x": _sr((rs - cc)[live]),
            "bh_sr_x": _sr((bh - cc)[live]),
            "max_dd": M.max_drawdown(rs[live]),
            "bh_max_dd": M.max_drawdown(bh[live]),
            "start": str(live[0].date()),
        }

    # concentration in time
    ya = _yearly(a)
    top_year = int(ya.idxmax())
    top_year_share = float(ya.max() / ya.sum()) if ya.sum() > 0 else float("inf")
    loyo = {}
    for y in ya.index:
        g = a[a.index.year != y]
        s_, se = _sr(g), M.sharpe_se(g, P)
        loyo[int(y)] = {"sr": s_, "se": se, "z": s_ / se if se > 0 else 0.0}
    loyo_min = min(loyo.items(), key=lambda kv: kv[1]["z"])

    # regimes
    vol = H.rolling(90).std().shift(1)
    trend = np.log1p(H).rolling(365).sum().shift(1)
    reg = pd.DataFrame(index=r.index)
    reg["vol"] = np.where(vol > vol.expanding().median(), "high_vol", "low_vol")
    reg["mkt"] = np.where(trend > 0, "mkt_up_12m", "mkt_down_12m")
    regimes = []

    def _reg(name, idx):
        regimes.append(
            {
                "regime": name,
                "days": len(idx),
                "sharpe_x": _sr(x[idx]),
                "active_ann": float(a[idx].mean() * P),
                "active_sr": _sr(a[idx]),
                "hold_sharpe_x": _sr((H - cash)[idx]),
            }
        )

    for col in ("vol", "mkt"):
        for kname, idx in r.groupby(reg[col]).groups.items():
            _reg(kname, idx)
    for era, (lo, hi) in {
        "2014-16": ("2014", "2016"),
        "2017": ("2017", "2017"),
        "2018": ("2018", "2018"),
        "2019-20": ("2019", "2020"),
        "2021": ("2021", "2021"),
        "2022": ("2022", "2022"),
        "2023-24": ("2023", "2024"),
    }.items():
        _reg(era, r[lo:hi].index)

    # correlation with US equities (S002 SPY series if present) and earlier strategies
    corr = {"max_abs_weekly_active_corr_with_prior_grid": max_corr_prior}
    s2p = Path("research/reports/S002/selected_series.parquet")
    if s2p.exists():
        s2 = pd.read_parquet(s2p)
        wk = pd.DataFrame(
            {
                "s008": r.groupby(r.index.to_period("W-FRI")).sum(),
                "s008_active": a.groupby(a.index.to_period("W-FRI")).sum(),
                "spy": s2["spy"].groupby(s2.index.to_period("W-FRI")).sum(),
                "s002": s2["strategy"].groupby(s2.index.to_period("W-FRI")).sum(),
            }
        ).dropna()
        corr["weekly_total_vs_SPY"] = float(wk["s008"].corr(wk["spy"]))
        corr["weekly_total_vs_S002"] = float(wk["s008"].corr(wk["s002"]))
        corr["weekly_active_vs_SPY"] = float(wk["s008_active"].corr(wk["spy"]))
        corr["weeks"] = len(wk)

    # drawdowns and budget
    from claudetrade.portfolio.dynamic_budget import (
        OwnerPrimitives,
        drawdown_quantiles,
        target_budget,
    )

    # same owner primitives (DD_max 15%, α 10%, H = 12 months); H in bars is 365 here
    owner = OwnerPrimitives(horizon=P)
    defl_sr = M.deflated_sharpe_estimate(float(sr_x[chosen]), n_eff, var_x)
    budget = target_budget(r, owner, deflated_sr_ann=max(defl_sr, 0.0), periods=P, seed=SEED)
    vol_r = M.volatility(r, P)
    scale = min(budget.sigma_target / vol_r, 1.0) if vol_r > 0 else 0.0
    dd = drawdown_quantiles(r, horizon=P, seed=SEED)
    dd_star = drawdown_quantiles(r * scale, horizon=P, seed=SEED)

    # absolute metrics from a continuous run (CPCV groups start flat; lessons)
    res = cont[chosen]
    rc = res.returns
    xc = rc - cash.reindex(rc.index).fillna(0.0)
    am = a.groupby(a.index.to_period("M")).sum()
    hit = float((am > 0).mean())
    trades = res.trades[res.trades["shares"] != 0]
    kill = {
        "1_active_dsr": dsr_a[chosen],
        "2_abs_dsr_x": dsr_x[chosen],
        "2_abs_dsr_x_continuous": M.deflated_sharpe_ratio(xc, n_eff, var_x, P),
        "2_active_pbo_S16": pbo_a16,
        "3_matched_excess_cagr": M.cagr(r, P) - M.cagr(stat, P),
        "4_active_dsr_costs_x2": rob_stats["costs_x2.0"]["active_dsr"],
        "4_active_sr_delay1": rob_stats["delay_+1"]["active_sharpe"],
        "4_mean_active_sr_offsets": float(np.mean(offs)),
        "5_top_year_share": top_year_share,
        "5_loyo_min_z": loyo_min[1]["z"],
        "6_min_single_coin_active_sr": min(v["active_sr"] for v in breadth.values()),
        "7_stable_config_found": stable_found,
        "8_dd90_at_sigma_star": dd_star["dd90"],
    }
    kill_fired = {
        "1": kill["1_active_dsr"] < 0.95,
        "2": kill["2_abs_dsr_x"] < 0.95 or kill["2_active_pbo_S16"] > 0.25,
        "3": kill["3_matched_excess_cagr"] <= 0,
        "4": kill["4_active_dsr_costs_x2"] < 0.90
        or kill["4_active_sr_delay1"] <= 0
        or kill["4_mean_active_sr_offsets"] <= 0,
        "5": kill["5_top_year_share"] > 0.5 or kill["5_loyo_min_z"] < 1.28,
        "6": kill["6_min_single_coin_active_sr"] <= 0,
        "7": not stable_found,
        "8": kill["8_dd90_at_sigma_star"] > 0.15,
    }
    out = {
        "commit": commit,
        "snapshots": SNAPSHOTS,
        "cv": CV,
        "seed": SEED,
        "periods_per_year": P,
        "chosen": params,
        "n_eff_for_dsr": n_eff,
        "n_eff_detail": n_eff_detail,
        "exposure": expo,
        "sr_excess_cash": dict(sr_x),
        "active_sr": dict(sr_a),
        "active_sr_se": {k: M.sharpe_se(A[k], P) for k in keys},
        "dsr_excess_cash": dsr_x,
        "active_dsr": dsr_a,
        "psr_active": {k: M.psr(A[k], 0.0, P) for k in keys},
        "var_used": {"excess": var_x, "active": var_a},
        "stability": stability,
        "pbo_active_S16": pbo_a16,
        "pbo_active_by_S": pbo_a_s,
        "deflated_sr_excess": defl_sr,
        "summary_cpcv": M.summary(r, P),
        "summary_continuous": M.summary(rc, P),
        "sharpe_excess_cash": _sr(x),
        "sharpe_excess_cash_continuous": _sr(xc),
        "summary_static": M.summary(stat, P),
        "static_sharpe_excess": _sr(stat - cash),
        "summary_hold": M.summary(H, P),
        "hold_sharpe_excess": _sr(H - cash),
        "beta_matched_active_sr": _sr(beta_res),
        "active_ann_mean": float(a.mean() * P),
        "active_ann_vol": float(a.std() * np.sqrt(P)),
        "robustness": rob_stats,
        "offset_active_sr": offs,
        "variants": variants,
        "breadth": breadth,
        "active_by_year_log": {int(k): float(v) for k, v in ya.items()},
        "top_year": top_year,
        "top_year_share_active": top_year_share,
        "years_positive_active": int((ya > 0).sum()),
        "years": len(ya),
        "loyo": loyo,
        "loyo_min": [loyo_min[0], loyo_min[1]],
        "regimes": regimes,
        "monthly_active_hit_rate": [hit, float(1.96 * np.sqrt(hit * (1 - hit) / len(am))), len(am)],
        "turnover_ann": float(res.daily["turnover"].sum() / (len(res.daily) / P)),
        "costs_ann_bp": float(
            (res.daily["costs"] / res.daily["nav"].shift(1)).sum() / (len(res.daily) / P) * 1e4
        ),
        "trades": len(trades),
        "partial_fills": int(res.trades["status"].str.startswith("partial").sum()),
        "rejected_fills": int(res.trades["status"].str.startswith("rejected").sum()),
        "corr": corr,
        "dd_strategy": dd,
        "budget": budget.as_dict(),
        "sigma_scale": scale,
        "dd_at_sigma_star": dd_star,
        "mintrl_days_active": M.min_track_record_length(a, periods=P),
        "mintrl_days_excess": M.min_track_record_length(x, periods=P),
        "holdout_days": holdout_crypto()["holdout"]["days"],
        "kill_values": kill,
        "kill_fired": kill_fired,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "run.json").write_text(json.dumps(out, indent=2, default=float))
    pd.DataFrame({"strategy": r, "benchmark": stat, "hold": H, "active": a}).to_parquet(
        OUT / "selected_series.parquet"
    )
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        run_grid()
