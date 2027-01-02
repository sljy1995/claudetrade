"""Dollar metrics for one SPX contract per trade, at the actual SPX level on each entry date.

Margin is an ESTIMATE: uncapped short straddle = 15% of notional + premium (Reg-T style broad-index
rule); capped or bought spreads = maximum loss. The broker's own figure can differ.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from followup import bars, stop_trade
from pricing import price, smile, total_var
from study import GROUPS, HERE, IDX, SPX, D, entries, option_pnl

LEGS = {
    "Straddle, no stop": [(-1, "C", 0), (-1, "P", 0)],
    "Straddle, capped": [(-1, "C", 0), (-1, "P", 0), (1, "C", 1), (1, "P", -1)],
    "Sell far call spread": [(-1, "C", 1), (1, "C", 2)],
    "Buy call spread": [(1, "C", 0), (-1, "C", 1)],
}


def legs_at(i, n, legs):
    """[(qty, cp, strike, entry price)] plus entry cost in points."""
    row, s, cal = D.iloc[i], SPX[i], (IDX[i + n] - IDX[i]).days
    sd = np.sqrt(total_var(row, cal)) * smile(0.0, n)
    out = []
    for q, cp, z in legs:
        k = 5 * round(s * np.exp(z * sd) / 5)
        out.append((q, cp, k, price(row, k, cp, cal, n)))
    return out, sum(0.01 * p + 0.10 for *_, p in out)


def payoff(legs, s):
    return sum(q * (max(s - k, 0) if cp == "C" else max(k - s, 0)) for q, cp, k, _ in legs)


def drawdown(pnl):
    eq = np.append(0, np.cumsum(pnl))
    return (eq - np.maximum.accumulate(eq)).min()


def account_for_limit(pnl, per_year, seed=7, limit=0.15, alpha=0.10):
    """Account per contract so a resampled year breaches `limit` with probability <= alpha."""
    rng = np.random.default_rng(seed)
    dd = [drawdown(rng.choice(pnl, per_year)) for _ in range(5000)]
    return -np.quantile(dd, alpha) / limit


def main():
    pd.set_option("display.width", 220)
    f1 = entries(["fomc"], -1)
    s0 = SPX[f1]
    trades = pd.DataFrame({"entry": IDX[f1].date, "spx": s0})
    size = {}
    for nm, leg in LEGS.items():
        trades[nm] = [option_pnl(i, 1, leg) / 1e4 * SPX[i] * 100 for i in f1]
        rows = []
        for i in f1:
            p, cost = legs_at(i, 1, leg)
            prem = -sum(q * x for q, _, _, x in p)
            grid = [payoff(p, SPX[i] * m) for m in np.linspace(0.5, 1.5, 2001)]
            maxloss = -(prem + min(grid) - cost) * 100
            stress = -(prem + min(payoff(p, SPX[i] * m) for m in (0.95, 1.05)) - cost) * 100
            margin = (0.15 * SPX[i] + prem) * 100 if nm.endswith("no stop") else maxloss
            rows.append((prem * 100, margin, maxloss, stress))
        size[nm] = np.array(rows)
    h = bars()
    for m in (1.5, 1.25):
        r = [stop_trade(i, h[h.index.normalize() == IDX[i + 1]], m, "event-heavy")[0] for i in f1]
        for c, lab in ((1, "at stop"), (2, "hourly")):
            nm = f"Stop {m}x ({lab})"
            trades[nm] = [x[c] / 1e4 * s * 100 for x, s in zip(r, s0, strict=True)]
            size[nm] = size["Straddle, no stop"]
    out = []
    for nm in trades.columns[2:]:
        v, z = trades[nm].to_numpy(), size[nm]
        won, lost = v[v > 0], v[v <= 0]
        out.append(dict(
            trade=nm, n=len(v), net=v.sum(), avg=v.mean(), median=np.median(v), win=(v > 0).mean(),
            avg_win=won.mean(), avg_loss=lost.mean() if len(lost) else np.nan, best=v.max(),
            worst=v.min(), profit_factor=won.sum() / -lost.sum() if len(lost) else np.inf,
            max_dd=drawdown(v), sharpe=v.mean() / v.std(ddof=1) * np.sqrt(8),
            y2025=v[:8].sum(), y2026=v[8:].sum(), premium=z[:, 0].mean(), margin=z[:, 1].mean(),
            max_loss=z[:, 2].max(), loss_5pct_move=z[:, 3].mean(),
            account_15dd=account_for_limit(v, 8)))  # fmt: skip
    out = pd.DataFrame(out)

    # one-month call spreads after military de-escalation overlap, so mark the whole book daily
    e = [i for i in entries(GROUPS["Military de-escalation"]) if i + 21 < len(D)]
    book, pnl, debit, live = np.zeros(len(D)), [], [], np.zeros(len(D))
    for i in e:
        p, cost = legs_at(i, 21, LEGS["Buy call spread"])
        d0 = sum(q * x for q, _, _, x in p) + cost
        debit.append(d0 * 100)
        for j in range(i, i + 21):
            cal = (IDX[i + 21] - IDX[j]).days
            mark = sum(q * price(D.iloc[j], k, cp, cal, i + 21 - j) for q, cp, k, _ in p)
            book[j] += (mark - d0) * 100
            live[j] += d0 * 100
        end = (payoff(p, SPX[i + 21]) - d0) * 100
        book[i + 21 :] += end
        pnl.append(end)
    v = np.array(pnl)
    print("DEESC 21d call spread", dict(
        n=len(v), net=v.sum(), avg=v.mean(), win=(v > 0).mean(), best=v.max(), worst=v.min(),
        daily_marked_dd=(book - np.maximum.accumulate(book)).min(), avg_debit=np.mean(debit),
        peak_capital=live.max(), trades=v.round().tolist()))  # fmt: skip
    print(
        "check vs 1e4*bp", sum(option_pnl(i, 21, LEGS["Buy call spread"]) / 100 * SPX[i] for i in e)
    )
    for nm, t in dict(metrics=out, fomc_trades=trades).items():
        t.to_csv(HERE / "results" / f"{nm}.csv", index=False, float_format="%.2f")
    print(out.set_index("trade").T.to_string(float_format="%.2f"))
    print(trades.to_string(float_format="%.0f"))


if __name__ == "__main__":
    main()
