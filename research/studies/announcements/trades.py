"""Every modelled trade, one SPX contract each, as JSON records for the trade dashboard.

Usage: trades.py OUT.json. dashboard.html is the page that reads it (claude.ai Data artifact).
"""

from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from followup import bars, stop_trade
from metrics import LEGS, legs_at, payoff
from study import EV, HERE, IDX, SPX, D

NAMES = {"Straddle, no stop": "Sell straddle", "Straddle, capped": "Sell capped straddle",
         "Sell far call spread": "Sell far call spread", "Buy call spread": "Buy call spread"}  # fmt: skip
TYPES = {
    "fomc": "Fed decision",
    "mil_esc": "Military escalation",
    "mil_deesc": "Military easing",
    "trade_esc": "Tariff escalation",
    "trade_deesc": "Tariff easing",
}


def one(ev, i, n, legs):
    """A trade entered at close i and settled at close i+n; open if the data ends first."""
    if i + n >= len(IDX):
        return dict(entry=str(IDX[i].date()), exit="", spx_in=round(SPX[i], 1), pnl=None)
    p, cost = legs_at(i, n, legs)
    prem = -sum(q * x for q, _, _, x in p)
    pnl = (prem + payoff(p, SPX[i + n]) - cost) * 100
    short_naked = sum(q for q, *_ in p) < 0
    low = min(payoff(p, SPX[i] * m) for m in np.linspace(0.3, 1.7, 2801))
    risk = (0.15 * SPX[i] + prem) * 100 if short_naked else -(prem + low - cost) * 100
    strikes = " / ".join(f"{k} {'call' if cp == 'C' else 'put'}" for k, cp in
                         sorted({(k, cp) for _, cp, k, _ in p}))  # fmt: skip
    return dict(entry=str(IDX[i].date()), exit=str(IDX[i + n].date()), spx_in=round(SPX[i], 1),
                spx_out=round(SPX[i + n], 1), strikes=strikes, premium=round(prem * 100),
                risk=round(risk), pnl=round(pnl))  # fmt: skip


def build():
    h = bars()
    out = []
    for ev in EV[EV.category.isin(TYPES)].itertuples():
        base = dict(date=str(ev.t0.date()), type=TYPES[ev.category], event=ev.label)
        fed = ev.category == "fomc"
        for nm, legs in LEGS.items():
            for n in (1,) if fed else (5, 21):
                t = one(ev, ev.i - 1 if fed else ev.i, n, legs)
                out.append(base | dict(strategy=NAMES[nm], hold=n) | t)
        if fed:
            day = h[h.index.normalize() == IDX[ev.i]]
            naked = one(ev, ev.i - 1, 1, LEGS["Straddle, no stop"])
            for m in (1.5, 1.25):
                r, when = stop_trade(ev.i - 1, day, m, "event-heavy")
                t = naked | dict(pnl=round(r[2] / 1e4 * SPX[ev.i - 1] * 100), stopped=when)
                out.append(base | dict(strategy=f"Sell straddle, {m}x stop", hold=1) | t)
    return out


if __name__ == "__main__":
    t = build()
    with open(sys.argv[1], "w") as f:
        for k, x in enumerate(t):
            x["id"] = f"T{k + 1}"
        f.write("[\n" + ",\n".join(json.dumps(x, separators=(",", ":")) for x in t) + "\n]\n")
    d = pd.DataFrame(t)
    d["year"] = d.date.str[:4]
    d.to_csv(HERE / "results/all_trades.csv", index=False)
    print(len(d), D.index[-1].date())
    g = d.groupby(["type", "strategy", "hold"])
    print(g.pnl.agg(["count", "sum", "mean", "min"]).round(0))
    print(d.drop_duplicates(["date", "type"]).groupby(["type", "year"]).size())
