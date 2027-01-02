"""Follow-up (2027-01-02, owner question): stops and wings on the pre-FOMC short straddle; call spreads.

Stops are an approximation. Yahoo has hourly SPX bars but no intraday option prices, so the straddle is
re-marked from SPX with an assumed schedule for how the day's variance is used up. Two schedules are run.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import yfinance as yf
from pricing import CACHE, bs, smile, total_var
from study import (
    EV,
    EVENT_I,
    GROUPS,
    HERE,
    IDX,
    SPX,
    D,
    compare,
    entries,
    option_pnl,
    shift_p,
    table,
)

# share of the entry-to-expiry variance still left at the END of each hourly bar (09:30 ... 15:30)
SCHED = {
    "event-heavy": [0.77, 0.74, 0.71, 0.68, 0.45, 0.20, 0.0],
    "even": [0.68, 0.57, 0.46, 0.35, 0.23, 0.10, 0.0],
}
START_LEFT = {"event-heavy": 0.80, "even": 0.78}  # left at the open, after the overnight move


def bars() -> pd.DataFrame:
    f = CACHE / "spx_1h.csv"
    if not f.exists():
        h = yf.Ticker("^GSPC").history(period="730d", interval="1h")
        h.index = h.index.tz_localize(None)
        h[["Open", "High", "Low", "Close"]].to_csv(f)
    return pd.read_csv(f, index_col=0, parse_dates=True)


def stop_trade(i, day, mult, sched):
    """Short ATM straddle from close i to close i+1. Returns bp: no stop, ideal stop, next-mark stop."""
    row, s = D.iloc[i], SPX[i]
    cal = (IDX[i + 1] - IDX[i]).days
    w = total_var(row, cal) * smile(0.0, 1) ** 2
    k, r = 5 * round(s / 5), row["irx"] / 100

    def val(x, left):
        if left <= 0:
            return abs(x - k)
        return sum(bs(x, k, w * left, r, 0.0, cp) for cp in "CP")

    credit = sum(float(bs(s, k, w, r, cal / 365, cp)) for cp in "CP")
    cost_in = 0.01 * credit + 0.20
    hold = credit - abs(SPX[i + 1] - k) - cost_in
    left = [START_LEFT[sched], *SCHED[sched]]
    gap = val(day.Open.iloc[0], left[0])
    for j, b in enumerate(day.itertuples()):
        # worst mark inside the bar: the extreme move with the variance left at the bar's start
        peak = max(val(b.High, left[j]), val(b.Low, left[j]))
        if (j == 0 and gap >= mult * credit) or peak >= mult * credit:
            ideal = max(mult * credit, gap if j == 0 else 0)
            late = val(b.Close, left[j + 1])
            out = [credit - v - cost_in - (0.03 * v + 0.60) for v in (ideal, late)]  # 3x exit cost
            return np.array([hold, *out]) / s * 1e4, str(b.Index.time())[:5]
    return np.array([hold] * 3) / s * 1e4, ""


def main():
    h = bars()
    f1 = entries(["fomc"], -1)
    rows, detail = [], []
    for sched in SCHED:
        for m in (1.25, 1.5, 2.0):
            res = [stop_trade(i, h[h.index.normalize() == IDX[i + 1]], m, sched) for i in f1]
            a = np.array([x[0] for x in res])
            hit = np.array([bool(x[1]) for x in res])
            for nm, c in (("no stop", 0), ("filled at stop", 1), ("filled at bar close", 2)):
                v = a[:, c]
                rows.append(dict(schedule=sched, stop=m, fill=nm, n=len(v), stopped=hit.sum(),
                                 stopped_would_win=(hit & (a[:, 0] > 0)).sum(), mean=v.mean(),
                                 win=(v > 0).mean(), worst=v.min()))  # fmt: skip
            detail += [
                dict(schedule=sched, stop=m, date=IDX[i + 1].date(), when=x[1], hold=x[0][0],
                     ideal=x[0][1], late=x[0][2])
                for i, x in zip(f1, res, strict=True)
            ]  # fmt: skip
    stops = pd.DataFrame(rows)

    ban_pre = {i - 1 for i in EVENT_I}
    body = [(-1, "C", 0), (-1, "P", 0)]
    wings = {"No wings": body} | {
        f"Wings at {z} sd": [*body, (1, "C", z), (1, "P", -z)] for z in (1, 1.5, 2, 2.5)
    }
    call = {
        "Buy call spread (ATM/1sd)": [(1, "C", 0), (-1, "C", 1)],
        "Sell call spread (ATM/1sd)": [(-1, "C", 0), (1, "C", 1)],
        "Sell call spread (1sd/2sd)": [(-1, "C", 1), (1, "C", 2)],
    }
    out = []
    for nm, leg in (wings | call).items():
        for mult in (0.9, 1.0, 1.1):
            v = table(lambda i, leg=leg, mult=mult: option_pnl(i, 1, leg, mult))
            out.append(dict(group="FOMC (enter day before)", trade=nm, tenor=1, iv=mult,
                            **compare(v, f1, ban_pre), p_shift=shift_p(v, f1)["p_shift"]))  # fmt: skip
    for g, c in GROUPS.items():
        for nm, leg in call.items():
            for n in (5, 21):
                v = table(lambda i, leg=leg, n=n: option_pnl(i, n, leg))
                out.append(dict(group=g, trade=nm, tenor=n, iv=1.0,
                                **compare(v, entries(c), EVENT_I),
                                p_shift=shift_p(v, entries(c))["p_shift"]))  # fmt: skip
    out = pd.DataFrame(out)
    for nm, t in dict(stops=stops, stop_trades=pd.DataFrame(detail), spreads=out).items():
        t.to_csv(HERE / "results" / f"{nm}.csv", index=False, float_format="%.4f")
    print(stops.to_string(float_format="%.2f"))
    print(pd.DataFrame(detail).query("hold<0 or when!=''").to_string(float_format="%.1f"))
    cols = [
        "group",
        "trade",
        "tenor",
        "iv",
        "n",
        "mean",
        "hit",
        "worst",
        "best",
        "control",
        "p",
        "p_shift",
    ]
    print(out[cols].to_string(float_format="%.3f"))
    assert len(EV) == 98


if __name__ == "__main__":
    main()
