"""Modelled SPX option prices from the VIX term structure, calibrated to real closes.

Session-count convention: n = sessions to expiry; calendar days drive the 9/30/93-day VIX points.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm

CACHE = Path(__file__).resolve().parents[3] / "data/cache/ann"
Q = 0.012  # approximate SPX dividend yield
# Fitted by running this file: iv / sigma_vix = A + B*x + C*x^2, x = ln(K/F) / (sigma_vix*sqrt(T))
# "long": 891 real OTM closes, Nov-Dec 2026 (MAE 0.044). "short" (1-2 sessions): ATM level from
# ONE real 1-session straddle (31 Dec 2026), skew from 9 closes. Weakly identified: stress by +-10%.
SMILE = {"short": (0.915, -0.124, 0.063), "long": (0.802, -0.206, 0.043)}


def daily() -> pd.DataFrame:
    d = pd.read_csv(CACHE / "daily.csv", index_col=0, parse_dates=True)
    return d[d.spx.notna()]  # VIX prints on US holidays when SPX is closed


def total_var(row, cal: float) -> float:
    """Index-implied total variance to `cal` calendar days ahead, linear between VIX points."""
    v1, v9, v30, v93 = (row[c] / 100 for c in ("vix1d", "vix9d", "vix", "vix3m"))
    w = [0.0, v1**2 / 252, v9**2 * 9 / 365, v30**2 * 30 / 365, v93**2 * 93 / 365]
    return float(np.interp(cal, [0, row.get("gap", 1), 9, 30, 93], np.maximum.accumulate(w)))


def smile(x, n, table=None):
    a, b, c = (table or SMILE)["short" if n <= 2 else "long"]
    x = np.clip(x, -3.0, 2.0)
    return np.maximum(a + b * x + c * x * x, 0.35)


def bs(s, k, w, r, t, cp):
    f, df, sd = s * np.exp((r - Q) * t), np.exp(-r * t), np.sqrt(w)
    d1 = np.log(f / k) / sd + sd / 2
    c = df * (f * norm.cdf(d1) - k * norm.cdf(d1 - sd))
    return c if cp == "C" else c - df * (f - k)


def price(row, k, cp, cal, n, mult=1.0, table=None):
    s, r, t = row["spx"], row["irx"] / 100, cal / 365
    w = total_var(row, cal)
    x = (np.log(k / s) - (r - Q) * t) / np.sqrt(w)
    return float(bs(s, k, w * (smile(x, n, table) * mult) ** 2, r, t, cp))


def option_panel() -> pd.DataFrame:
    d = daily()
    d["gap"] = gaps(d.index)
    o = pd.read_csv(CACHE / "opts.csv", parse_dates=["date", "exp"])
    o = o[o.date.isin(d.index)]
    rows = []
    bd = (
        pd.bdate_range("2026-01-01", "2027-03-31")
        .difference(pd.to_datetime(["2027-01-01", "2027-01-18", "2027-02-15"]))
        .union(d.index)
    )
    for r in o.itertuples():
        m, cal = d.loc[r.date], (r.exp - r.date).days
        n = int(((bd > r.date) & (bd <= r.exp)).sum())
        if n < 1 or n > 30 or m.isna().any():
            continue
        t, rf, w = cal / 365, m.irx / 100, total_var(m, cal)
        f = m.spx * np.exp((rf - Q) * t)
        if (r.cp == "C") != (r.k >= f) or r.px < 0.5:  # out-of-the-money side only
            continue
        try:
            iv2 = brentq(
                lambda z, m=m, r=r, rf=rf, t=t: bs(m.spx, r.k, z, rf, t, r.cp) - r.px, 1e-8, 1.0
            )
        except ValueError:
            continue
        rows.append(
            (r.date, r.exp, n, cal, r.cp, r.k, r.px, np.log(r.k / f) / np.sqrt(w), np.sqrt(iv2 / w))
        )
    return pd.DataFrame(rows, columns=["date", "exp", "n", "cal", "cp", "k", "px", "x", "ratio"])


def gaps(idx) -> np.ndarray:
    nxt = np.append(
        idx[1:], idx[-1] + pd.Timedelta(days=4)
    )  # next session after 2026-12-31 is 4 Jan
    return (pd.DatetimeIndex(nxt) - idx).days.to_numpy()


if __name__ == "__main__":
    p = option_panel()
    print(p.groupby(pd.cut(p.n, [0, 1, 2, 5, 10, 21, 30])).ratio.describe().round(3))
    for nm, q in (("short", p[p.n <= 2]), ("long", p[(p.n > 2)])):
        q = q[q.x.between(-3, 2)]
        c, b, a = np.polyfit(q.x, q.ratio, 2, w=np.exp(-(q.x**2) / 4))
        fit = a + b * q.x + c * q.x**2
        print(
            nm,
            len(q),
            q.date.min().date(),
            "A,B,C",
            np.round([a, b, c], 3),
            "MAE",
            abs(fit - q.ratio).mean().round(3),
        )
        near = q[q.x.abs() < 0.3]
        print(
            "  ATM ratio mean/sd", near.ratio.mean().round(3), near.ratio.std().round(3), len(near)
        )
        print(near.groupby("n").ratio.agg(["mean", "count"]).round(3).T.to_string())
