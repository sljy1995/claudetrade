"""Event study + modelled SPX option structures. See README.md for the plan and how to run."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from pricing import CACHE, daily, gaps, price, smile, total_var

HERE = Path(__file__).parent
ESC, DEESC = ["trade_esc", "mil_esc"], ["trade_deesc", "mil_deesc"]
GROUPS = {
    "Trade escalation": ["trade_esc"],
    "Trade de-escalation": ["trade_deesc"],
    "Military escalation": ["mil_esc"],
    "Military de-escalation": ["mil_deesc"],
    "FOMC decision": ["fomc"],
    "Fed politics / speeches": ["fed_other"],
    "All escalation": ESC,
    "All de-escalation": DEESC,
}
STRUCTS = {  # legs: (qty, cp, strike in sd)
    "Long straddle": [(1, "C", 0), (1, "P", 0)],
    "Short straddle": [(-1, "C", 0), (-1, "P", 0)],
    "Short iron condor": [(-1, "C", 1), (1, "C", 2), (-1, "P", -1), (1, "P", -2)],
    "Long call": [(1, "C", 0)],
    "Long put": [(1, "P", 0)],
    "Call debit spread": [(1, "C", 0), (-1, "C", 1)],
    "Put debit spread": [(1, "P", 0), (-1, "P", -1)],
    "Short put spread": [(-1, "P", -1), (1, "P", -2)],
}
RNG_SEED, DRAWS, K = 7, 10_000, 20

D = daily()
D["gap"] = gaps(D.index)
D = D.loc[
    "2025-01-02":"2026-12-31"
]  # two weeks before the window give entries before the first events
IDX = D.index
SPX = D.spx.to_numpy()
EV = pd.read_csv(HERE / "events.csv", parse_dates=["t0"])
EV["i"] = IDX.get_indexer(EV.t0)
assert (EV.i >= 0).all(), EV[EV.i < 0]
EVENT_I = set(EV.i)
START = IDX.get_indexer([pd.Timestamp("2025-01-21")])[0]


def option_pnl(i: int, n: int, legs, mult=1.0, cost=1.0) -> float:
    """P&L in bp of spot: enter at close i, settle at close i+n. NaN if the window is incomplete."""
    if i + n >= len(D):
        return np.nan
    row, s, sT = D.iloc[i], SPX[i], SPX[i + n]
    cal = (IDX[i + n] - IDX[i]).days
    sd = np.sqrt(total_var(row, cal)) * smile(0.0, n) * mult
    pnl = 0.0
    for q, cp, z in legs:
        k = 5 * round(s * np.exp(z * sd) / 5)
        px = price(row, k, cp, cal, n, mult)
        pay = max(sT - k, 0) if cp == "C" else max(k - sT, 0)
        pnl += q * (pay - px) - cost * abs(q) * (0.01 * px + 0.10)
    return pnl / s * 1e4


def fwd(i, n):
    return (SPX[i + n] / SPX[i] - 1) * 1e4 if i >= 0 and i + n < len(D) else np.nan


def table(fn) -> np.ndarray:
    return np.array([fn(i) for i in range(len(D))], float)


def compare(vals: np.ndarray, entries, ban, seed=RNG_SEED) -> dict:
    """Event mean vs VIX-matched non-event entries; permutation p; month-cluster bootstrap CI."""
    rng = np.random.default_rng(seed)
    e = np.array([i for i in entries if 0 <= i < len(D) and np.isfinite(vals[i])], int)
    ok = np.array([j for j in range(START - 1, len(D)) if j not in ban and np.isfinite(vals[j])])
    lv = np.log(D.vix.to_numpy())
    ctl = np.array([vals[ok[np.argsort(abs(lv[ok] - lv[i]), kind="stable")[:K]]] for i in e])
    draws = ctl[np.arange(len(e)), rng.integers(0, K, (DRAWS, len(e)))].mean(1)
    obs, base = vals[e].mean(), ctl.mean()
    p = (1 + (abs(draws - base) >= abs(obs - base)).sum()) / (DRAWS + 1)
    g = [vals[e[IDX[e].to_period("M") == m]] for m in IDX[e].to_period("M").unique()]
    pick = rng.integers(0, len(g), (4000, len(g)))
    S, N = np.array([x.sum() for x in g]), np.array([len(x) for x in g])
    bs = S[pick].sum(1) / N[pick].sum(1)
    lo, hi = np.percentile(bs, [5, 95])
    return dict(
        n=len(e),
        mean=obs,
        median=np.median(vals[e]),
        hit=(vals[e] > 0).mean(),
        worst=vals[e].min(),
        best=vals[e].max(),
        control=base,
        excess=obs - base,
        p=p,
        lo=lo,
        hi=hi,
        p_zero=2 * min((bs <= 0).mean(), (bs >= 0).mean()),
    )


def shift_p(vals: np.ndarray, e) -> dict:
    """Added after the first run: slide the whole event calendar through the sample (wrapping).

    This keeps event clustering and overlapping windows intact. The matched-control p ignores both,
    so it is too small."""
    ok = np.array([i for i in range(START - 1, len(D)) if np.isfinite(vals[i])])
    pos = np.searchsorted(ok, [i for i in e if i < len(D) and np.isfinite(vals[i])])
    v = vals[ok]
    sh = np.array([v[(pos + k) % len(v)].mean() for k in range(len(v))])
    return dict(
        n=len(pos), mean=sh[0], p_shift=(abs(sh - v.mean()) >= abs(sh[0] - v.mean()) - 1e-12).mean()
    )


def entries(cats, off=0, only=None):
    q = EV[EV.category.isin(cats)]
    if only is not None:
        q = q[only(q)]
    return sorted(set(q.i + off))


def holm(ps):
    o, out, m = np.argsort(ps), np.empty(len(ps)), 0.0
    for r, j in enumerate(o):
        m = max(m, min(1, ps[j] * (len(ps) - r)))
        out[j] = m
    return out


def main():
    pd.set_option("display.width", 220)
    R = {n: table(lambda i, n=n: fwd(i, n)) for n in (1, 5, 10, 21)}
    day0 = table(lambda i: fwd(i - 1, 1) if i else np.nan)
    dvix = np.append(np.nan, np.diff(D.vix))
    atm1 = D.vix1d.to_numpy() / 100 / np.sqrt(252) * 1e4  # bp, 1 sd
    absratio = np.append(np.nan, abs(day0[1:]) / (atm1[:-1] * np.sqrt(2 / np.pi)))
    ban0, ban_pre = EVENT_I, {i - 1 for i in EVENT_I}

    rows = []
    for g, c in GROUPS.items():
        e = entries(c)
        r = dict(
            group=g,
            n=len(e),
            day0=day0[e].mean(),
            absday0=abs(day0[e]).mean(),
            dvix=dvix[e].mean(),
            move_vs_implied=np.nanmean(absratio[e]),
        )
        for n in (1, 5, 10, 21):
            x = compare(R[n], e, ban0)
            r |= {
                f"d{n}": x["mean"],
                f"d{n}_ctl": x["control"],
                f"d{n}_p": x["p"],
                f"d{n}_n": x["n"],
            }
        rows.append(r)
    non = [i for i in range(START, len(D)) if i not in EVENT_I]
    rows.append(
        dict(
            group="Non-event days",
            n=len(non),
            day0=day0[non].mean(),
            absday0=abs(day0[non]).mean(),
            dvix=dvix[non].mean(),
            move_vs_implied=np.nanmean(absratio[non]),
            **{f"d{n}": np.nanmean(R[n][non]) for n in (1, 5, 10, 21)},
        )
    )
    moves = pd.DataFrame(rows)

    P = {
        (s, n): table(lambda i, n=n, leg=leg: option_pnl(i, n, leg))
        for s, leg in STRUCTS.items()
        for n in (5, 21)
    }
    P1 = {s: table(lambda i, leg=leg: option_pnl(i, 1, leg)) for s, leg in STRUCTS.items()}
    opt = [
        dict(group=g, structure=s, tenor=n, **compare(v, entries(c), ban0))
        for g, c in GROUPS.items()
        for (s, n), v in P.items()
    ]
    opt += [
        dict(
            group="FOMC (enter day before)",
            structure=s,
            tenor=1,
            **compare(v, entries(["fomc"], -1), ban_pre),
        )
        for s, v in P1.items()
    ]
    opt = pd.DataFrame(opt)

    h = [
        (
            "H1 short 1-session straddle into FOMC",
            compare(P1["Short straddle"], entries(["fomc"], -1), ban_pre),
            "p_zero",
        ),
        ("H2 SPX rebound 5d after escalation", compare(R[5], entries(ESC), ban0), "p"),
        ("H3 SPX continuation 5d after de-escalation", compare(R[5], entries(DEESC), ban0), "p"),
        (
            "H4 21d short condor after escalation",
            compare(P["Short iron condor", 21], entries(ESC), ban0),
            "p",
        ),
        (
            "H5 21d short condor after de-escalation",
            compare(P["Short iron condor", 21], entries(DEESC), ban0),
            "p",
        ),
    ]
    prim = pd.DataFrame([dict(hypothesis=a, **b, p_used=b[c]) for a, b, c in h])
    prim["p_holm"] = holm(prim.p_used.to_numpy())

    # robustness of the primaries
    hi = lambda q: q.confidence == "high"  # noqa: E731
    ic, st = STRUCTS["Short iron condor"], STRUCTS["Short straddle"]
    rob = []

    def add(name, hyp, vals, e, ban):
        x = compare(vals, e, ban)
        rob.append(
            dict(
                check=name,
                hyp=hyp,
                **{k: x[k] for k in ("n", "mean", "control", "excess", "p", "lo", "hi")},
            )
        )

    specs = {
        "H2": (ESC, R[5]),
        "H3": (DEESC, R[5]),
        "H4": (ESC, P["Short iron condor", 21]),
        "H5": (DEESC, P["Short iron condor", 21]),
    }
    for k_, (c, v) in specs.items():
        add("base", k_, v, entries(c), ban0)
        add("high-confidence events", k_, v, entries(c, only=hi), ban0)
        add("enter one session later", k_, v, entries(c, 1), ban0)
        for y in (2025, 2026):
            add(f"{y} only", k_, v, entries(c, only=lambda q, y=y: q.t0.dt.year == y), ban0)
        e = [i for i in entries(c) if np.isfinite(v[i])]
        e.sort(key=lambda i: v[i])
        add("drop best and worst event", k_, v, sorted(e[1:-1]), ban0)
    f1 = entries(["fomc"], -1)
    for nm, m, cst in (
        ("base", 1, 1),
        ("IV 10% lower", 0.9, 1),
        ("IV 10% higher", 1.1, 1),
        ("costs x2", 1, 2),
    ):
        add(nm, "H1", table(lambda i, m=m, cst=cst: option_pnl(i, 1, st, m, cst)), f1, ban_pre)
        if nm != "base":
            v = table(lambda i, m=m, cst=cst: option_pnl(i, 21, ic, m, cst))
            add(nm, "H4", v, entries(ESC), ban0)
            add(nm, "H5", v, entries(DEESC), ban0)
    for y in (2025, 2026):
        add(
            f"{y} only",
            "H1",
            P1["Short straddle"],
            entries(["fomc"], -1, lambda q, y=y: q.t0.dt.year == y),
            ban_pre,
        )
    e = sorted(f1, key=lambda i: P1["Short straddle"][i])
    add("drop best and worst event", "H1", P1["Short straddle"], sorted(e[1:-1]), ban_pre)
    rob = pd.DataFrame(rob).sort_values(["hyp", "check"])

    clus = []
    for nm, v, e in [
        ("H1", P1["Short straddle"], f1),
        ("H2", R[5], entries(ESC)),
        ("H3", R[5], entries(DEESC)),
        ("H4", P["Short iron condor", 21], entries(ESC)),
        ("H5", P["Short iron condor", 21], entries(DEESC)),
    ]:
        clus.append(dict(test=nm, **shift_p(v, e)))
    for g, c in GROUPS.items():
        clus += [dict(test=f"{g}: SPX {n}d", **shift_p(R[n], entries(c))) for n in (5, 10, 21)]
        clus += [dict(test=f"{g}: {s} {n}d", **shift_p(v, entries(c))) for (s, n), v in P.items()]
    clus = pd.DataFrame(clus)

    # non-modelled cross-check: Cboe strategy indices (real option prices, standard monthly roll)
    cb = pd.read_csv(CACHE / "cboe_idx.csv", index_col=0, parse_dates=True).reindex(IDX)
    cbr = []
    for c in cb:
        a = cb[c].to_numpy()
        v = np.append(a[21:] / a[:-21] - 1, [np.nan] * 21) * 1e4
        for g in ("All escalation", "All de-escalation", "FOMC decision"):
            cbr.append(dict(index=c, group=g, **compare(v, entries(GROUPS[g]), ban0)))
    cbr = pd.DataFrame(cbr)

    # does the event-day move continue or reverse?
    un = entries(ESC + DEESC)
    cont = [
        dict(
            h=n,
            n=int(np.isfinite(R[n][un]).sum()),
            corr=pd.Series(day0[un]).corr(pd.Series(R[n][un]), method="spearman"),
        )
        for n in (1, 5, 10, 21)
    ]
    allv = pd.DataFrame(
        {(s, n): [np.nanmean(v[START:]), np.nanmean(v[START:] > 0)] for (s, n), v in P.items()}
    ).T

    ev = EV.assign(
        day0=day0[EV.i],
        dvix=dvix[EV.i],
        vix=D.vix.to_numpy()[EV.i],
        **{f"d{n}": R[n][EV.i] for n in (1, 5, 10, 21)},
        fomc_short_straddle=np.where(EV.category == "fomc", P1["Short straddle"][EV.i - 1], np.nan),
    ).drop(columns="i")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    for nm, t in dict(
        moves=moves, options=opt, primary=prim, robustness=rob, cboe=cbr, events=ev, clustered=clus
    ).items():
        t.to_csv(out / f"{nm}.csv", index=False, float_format="%.4f")
    (out / "meta.json").write_text(
        json.dumps(
            dict(
                exploratory_tests=len(opt) + 4 * len(GROUPS),
                nominal_p05=int((opt.p < 0.05).sum()),
                seed=RNG_SEED,
            ),
            indent=1,
        )
    )
    for nm, t in dict(
        MOVES=moves,
        PRIMARY=prim,
        CLUSTERED=clus,
        ROBUST=rob,
        CBOE=cbr,
        CONT=pd.DataFrame(cont),
        ALLDAYS=allv,
        OPT=opt.drop(columns=["lo", "hi", "p_zero"]),
        FOMC=ev[ev.category == "fomc"],
    ).items():
        print(f"\n== {nm}\n{t.to_string(float_format='%.3f')}")


if __name__ == "__main__":
    main()
