"""S001 development report: selection rule, DSR/PBO, benchmarks, robustness, risk.

uv run python -m claudetrade.backtest.report_s001   (after backtest.run --strategy S001)
Writes research/reports/S001/<commit>.md and run.json. Development data only.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from claudetrade.backtest import metrics as M
from claudetrade.backtest.costs import CostModel
from claudetrade.backtest.engine import Engine
from claudetrade.backtest.run import (
    CV,
    UNIVERSE,
    git_commit,
    holdout_cfg,
    load_pit,
    run_config,
    s001_factory,
    trading_dates,
)
from claudetrade.data.universe import Universe, load_sectors
from claudetrade.portfolio.dynamic_budget import OwnerPrimitives, drawdown_quantiles, target_budget
from claudetrade.strategies.benchmarks import BuyAndHold, EqualWeight
from claudetrade.strategies.momentum import RiskAdjustedMomentum

SEED = 7
DIMS = ("lookback", "top_q", "gate")


def load_grid(trials_path="research/trials.jsonl"):
    rows = [json.loads(x) for x in Path(trials_path).read_text().splitlines() if x.strip()]
    grid = [
        r
        for r in rows
        if r["strategy"] == "S001" and r.get("tag") == "grid" and r["status"] == "ok"
    ]
    latest = {}
    for r in grid:  # last run of each config (re-runs are still counted in the trial total)
        latest[json.dumps(r["params"], sort_keys=True)] = r
    series = {}
    for k, r in latest.items():
        series[k] = pd.read_parquet(r["returns_path"]).median(axis=1)
    return rows, latest, pd.DataFrame(series)


def neighbours(key: str, keys: list[str]) -> list[str]:
    p = json.loads(key)
    out = []
    for k in keys:
        q = json.loads(k)
        if sum(p[d] != q[d] for d in DIMS) == 1:
            out.append(k)
    return out


def regime_table(r: pd.Series, spy: pd.Series) -> pd.DataFrame:
    vol = spy.rolling(63).std().shift(1)
    trend = (1 + spy).rolling(252).apply(np.prod, raw=True).shift(1) - 1
    reg = pd.DataFrame(index=r.index)
    reg["vol"] = np.where(vol > vol.expanding().median(), "high_vol", "low_vol")
    reg["mkt"] = np.where(trend > 0, "mkt_up_12m", "mkt_down_12m")
    rows = []
    for col in ("vol", "mkt"):
        for k, g in r.groupby(reg[col]):
            rows.append({"regime": k, "days": len(g), **_s(g)})
    for era, (a, b) in {
        "2000-07": ("2000", "2007"),
        "2008-09": ("2008", "2009"),
        "2010-14": ("2010", "2014"),
        "2015-21": ("2015", "2021"),
    }.items():
        g = r[a:b]
        rows.append({"regime": era, "days": len(g), **_s(g)})
    return pd.DataFrame(rows)


def _s(r):
    return {
        "cagr": M.cagr(r),
        "sharpe": M.sharpe(r),
        "max_dd": M.max_drawdown(r),
    }


def attribution(strat, pit, dates) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Approximate gross P&L by name: month-end target weights × next-month total returns."""
    from claudetrade.data.schema import eod_available_at

    r = pit.total_returns(eod_available_at(dates[-1]), start=dates[0])
    month_ends = pd.Series(dates, index=dates).groupby(dates.to_period("M")).last()
    contrib, weights = [], []
    for i in range(len(month_ends) - 1):
        d0, d1 = month_ends.iloc[i], month_ends.iloc[i + 1]
        w = strat.target(eod_available_at(d0), pit)
        if w.empty:
            continue
        nxt = r.loc[(r.index > d0) & (r.index <= d1), w.index]
        growth = (1 + nxt.fillna(0)).prod() - 1
        contrib.append((d1, (w * growth).rename(d1)))
        weights.append(w.rename(d0))
    c = pd.DataFrame([x for _, x in contrib]).fillna(0.0)
    return c, pd.DataFrame(weights).fillna(0.0)


def alpha_regression(r: pd.Series, factors: pd.DataFrame) -> dict:
    """OLS with Newey–West (HAC) errors; monthly to limit microstructure noise."""
    df = pd.concat([r.rename("y"), factors], axis=1).dropna()
    m = (1 + df).resample("ME").prod() - 1
    y = m["y"].to_numpy()
    x = np.column_stack([np.ones(len(m)), m.drop(columns="y").to_numpy()])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    e = y - x @ beta
    n, k = x.shape
    lag = int(np.floor(4 * (n / 100) ** (2 / 9)))
    xe = x * e[:, None]
    s = xe.T @ xe
    for j in range(1, lag + 1):
        w = 1 - j / (lag + 1)
        g = xe[j:].T @ xe[:-j]
        s += w * (g + g.T)
    xtx_inv = np.linalg.inv(x.T @ x)
    cov = xtx_inv @ s @ xtx_inv
    se = np.sqrt(np.diag(cov))
    t = beta / se
    names = ["alpha", *m.drop(columns="y").columns]
    return {
        "alpha_ann": float(beta[0] * 12),
        "t_alpha": float(t[0]),
        "p_alpha_one_sided": float(1 - stats.t.cdf(t[0], n - k)),
        "betas": {nm: round(float(b), 3) for nm, b in zip(names[1:], beta[1:], strict=True)},
        "months": n,
    }


def main():
    commit = git_commit()
    cfg = holdout_cfg()
    pit = load_pit()
    universe = Universe.from_yaml(UNIVERSE)
    sectors = load_sectors(UNIVERSE)
    dates = trading_dates(pit, cfg["development"]["start"], cfg["development"]["end"])
    rows, latest, T = load_grid()
    n_logged = sum(1 for r in rows if r["strategy"] == "S001" and r.get("tag") == "grid")
    keys = list(T.columns)

    # --- multiple testing --------------------------------------------------------------
    sr = T.apply(M.sharpe)
    n_eff = M.effective_trials(T)
    n_for_dsr = max(n_logged, len(keys))  # conservative: raw count ≥ clusters
    var_sr = float(sr.var(ddof=1))
    # Var of SR across trials understates noise when trials are highly correlated; floor it
    # at the sampling variance of one Sharpe estimate (conservative).
    se1 = float(np.median([M.sharpe_se(T[k]) for k in keys]))
    var_used = max(var_sr, se1**2)
    dsr = {k: M.deflated_sharpe_ratio(T[k], n_for_dsr, var_used) for k in keys}
    pbo = M.pbo(T, n_blocks=16)

    # --- selection rule ----------------------------------------------------------------
    order = sorted(keys, key=lambda k: -dsr[k])
    chosen, stability = None, {}
    for k in order:
        nb = neighbours(k, keys)
        ratio = float(np.median([sr[n] for n in nb]) / sr[k]) if sr[k] > 0 else 0.0
        stability[k] = ratio
        if chosen is None and ratio >= 0.70:
            chosen = k
    for k in keys:
        if k not in stability:
            nb = neighbours(k, keys)
            stability[k] = float(np.median([sr[n] for n in nb]) / sr[k]) if sr[k] > 0 else 0.0
    if chosen is None:
        raise SystemExit("No configuration passes the stability criterion: reject S001")
    params = json.loads(chosen)
    r = T[chosen]
    factory = s001_factory(params, universe, sectors)

    # --- continuous run for exposure / turnover / trades -------------------------------
    eng = Engine(pit, rebalance="M")
    cont = eng.run(factory(), dates[0], dates[-1])
    daily = cont.daily
    avg_gross = float(daily["gross"].mean())
    turnover_ann = float(daily["turnover"].sum() / (len(daily) / 252))
    tr = cont.trades
    n_trades = int((tr["shares"] != 0).sum())

    # --- benchmarks (same dates, starting flat per CPCV group, matched exposure) -------
    bench = {}
    for name, fac in {
        "SPY": lambda: BuyAndHold({"YF:SPY": 1.0}),
        "EW_universe": lambda: EqualWeight(universe=universe),
        "plain_mom_12_1_top20_EW": lambda: RiskAdjustedMomentum(
            universe,
            lookback=252,
            top_q=0.2,
            gate=False,
            risk_adjusted=False,
            inverse_vol=False,
            caps=False,
        ),
    }.items():
        bench[name] = run_config(f"BENCH_{name}", {}, pit, dates, fac, CostModel(), tag="benchmark")
    B = pd.DataFrame(bench)
    excess = {n: float(M.cagr(r) - M.cagr(avg_gross * B[n])) for n in B}
    corr = {n: float(r.corr(B[n])) for n in B}

    # --- robustness ---------------------------------------------------------------------
    rob = {}
    for mult in (1.5, 2.0):
        rr = run_config(
            "S001", params, pit, dates, factory, CostModel().scaled(mult), tag="robustness"
        )
        rob[f"costs_x{mult}"] = rr
    rob["delay_+1"] = run_config(
        "S001", params, pit, dates, factory, CostModel(), tag="robustness", delay=1
    )
    rob_stats = {
        k: {
            "sharpe": M.sharpe(v),
            "dsr": M.deflated_sharpe_ratio(v, n_for_dsr, var_used),
            "cagr": M.cagr(v),
        }
        for k, v in rob.items()
    }
    # break-even cost multiple: linear in costs to first order
    sr0, sr2 = M.sharpe(r), rob_stats["costs_x2.0"]["sharpe"]
    breakeven_mult = float(1 + sr0 / (sr0 - sr2)) if sr0 > sr2 else float("inf")

    rng = np.random.default_rng(SEED)
    all_ids = sorted(universe.members_df["security_id"])
    sub = []
    for i in range(10):
        keep = sorted(rng.choice(all_ids, int(0.8 * len(all_ids)), replace=False))
        u = Universe("sub", universe.members_df[universe.members_df.security_id.isin(keep)], False)
        rr = run_config(
            "S001",
            {**params, "subsample": i},
            pit,
            dates,
            s001_factory(params, u, sectors),
            CostModel(),
            tag="robustness",
        )
        sub.append({"i": i, "sharpe": M.sharpe(rr), "cagr": M.cagr(rr), "excess_vs_EW": None})
    sub = pd.DataFrame(sub)

    # --- regimes, concentration ---------------------------------------------------------
    spy = B["SPY"]
    regimes = regime_table(r, spy)
    yearly = r.groupby(r.index.year).apply(lambda g: float(np.prod(1 + g) - 1))
    log_years = np.log1p(yearly)
    top_year_share = float(log_years.max() / log_years[log_years > 0].sum())
    loyo = {
        int(y): (M.sharpe(r[r.index.year != y]), M.sharpe_se(r[r.index.year != y]))
        for y in yearly.index
    }
    loyo_min = min(loyo.items(), key=lambda kv: kv[1][0])

    contrib, wts = attribution(factory(), pit, dates)
    by_name = contrib.sum().sort_values(ascending=False)
    by_sector = by_name.groupby(pd.Series(sectors).reindex(by_name.index).fillna("?")).sum()
    tot = by_name.sum()
    top5_share = float(by_name.head(5).sum() / tot)
    # leave-one-sector-out: rebuild monthly P&L without each sector's contributions
    sec_of = pd.Series(sectors).reindex(contrib.columns).fillna("?")
    monthly = contrib.sum(axis=1)
    loso = {}
    for s in sorted(sec_of.unique()):
        m = monthly - contrib.loc[:, sec_of == s].sum(axis=1)
        loso[s] = float(m.mean() / m.std(ddof=1) * np.sqrt(12))
    avg_names = float((wts > 0).sum(axis=1).mean())
    gate_off_share = float((wts.sum(axis=1) == 0).mean()) if len(wts) else float("nan")
    months_total = len(pd.Series(dates).dt.to_period("M").unique()) - 1
    cash_months = months_total - len(wts)

    # holding period from weights: average run length of membership in months
    runs = []
    for c in wts.columns:
        s = (wts[c] > 0).astype(int).to_numpy()
        n = 0
        for v in s:
            if v:
                n += 1
            elif n:
                runs.append(n)
                n = 0
        if n:
            runs.append(n)
    avg_hold_months = float(np.mean(runs)) if runs else float("nan")

    # --- factor-proxy regression (Ken French library unreachable from this environment)
    fac = pd.DataFrame(
        {
            "MKT_SPY": spy,
            "MOM_proxy": B["plain_mom_12_1_top20_EW"] - B["EW_universe"],
            "EW_minus_SPY": B["EW_universe"] - spy,
        }
    )
    reg = alpha_regression(r, fac)
    reg_raw = alpha_regression(r, fac[["MKT_SPY"]])
    # Holm adjustment over N_eff independent hypotheses for the best trial
    p_holm = min(1.0, reg["p_alpha_one_sided"] * max(n_eff, 1))

    # --- risk (RISK.md §1, §6) -----------------------------------------------------------
    owner = OwnerPrimitives()
    budget = target_budget(r, owner, deflated_sr_ann=None, seed=SEED)
    defl_sr = M.deflated_sharpe_estimate(sr[chosen], n_for_dsr, var_used)
    budget_defl = target_budget(r, owner, deflated_sr_ann=max(defl_sr, 0.0), seed=SEED)
    dd_raw = drawdown_quantiles(r, seed=SEED)
    vol = M.volatility(r)
    scale = budget_defl.sigma_target / vol if vol > 0 else 0.0
    dd_scaled = drawdown_quantiles(r * min(scale, 1.0), seed=SEED)
    mintrl_days = M.min_track_record_length(r)
    holdout_days = cfg["holdout"]["trading_days"]

    out = {
        "commit": commit,
        "snapshot": cfg["data_snapshot"],
        "cv": CV,
        "seed": SEED,
        "chosen": params,
        "trials_logged_grid": n_logged,
        "n_eff": n_eff,
        "var_sr_trials": var_sr,
        "var_sr_used": var_used,
        "sr": {k: float(v) for k, v in sr.items()},
        "dsr": dsr,
        "stability": stability,
        "pbo": pbo["pbo"],
        "deflated_sr": defl_sr,
        "avg_gross": avg_gross,
        "turnover_ann": turnover_ann,
        "n_trades": n_trades,
        "avg_names": avg_names,
        "cash_months": cash_months,
        "avg_hold_months": avg_hold_months,
        "bench": {n: M.summary(B[n]) for n in B},
        "excess_matched": excess,
        "corr": corr,
        "robustness": rob_stats,
        "breakeven_cost_mult": breakeven_mult,
        "subsamples": sub.to_dict("records"),
        "regimes": regimes.to_dict("records"),
        "yearly": {int(k): float(v) for k, v in yearly.items()},
        "top_year_share_logP&L": top_year_share,
        "loyo_min": [loyo_min[0], *loyo_min[1]],
        "top5_names": by_name.head(5).to_dict(),
        "top5_share": top5_share,
        "by_sector": by_sector.sort_values(ascending=False).to_dict(),
        "loso_sharpe_monthly": loso,
        "alpha": reg,
        "alpha_mkt_only": reg_raw,
        "p_alpha_holm": p_holm,
        "budget_raw": budget.as_dict(),
        "budget_deflated": budget_defl.as_dict(),
        "dd_raw": dd_raw,
        "dd_at_sigma_star": dd_scaled,
        "sigma_scale": scale,
        "mintrl_days": mintrl_days,
        "holdout_days": holdout_days,
        "summary": M.summary(r),
        "gate_off_share": gate_off_share,
    }
    d = Path("research/reports/S001")
    d.mkdir(parents=True, exist_ok=True)
    (d / "run.json").write_text(json.dumps(out, indent=2, default=float))
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
