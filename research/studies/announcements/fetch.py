"""Fetch the study inputs from Yahoo into data/cache/ann/ (git-ignored). Run from the repo root."""

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import yfinance as yf

logging.getLogger("yfinance").setLevel(50)
o = "data/cache/ann/"
Path(o).mkdir(parents=True, exist_ok=True)
T = {
    "^GSPC": "spx",
    "^VIX": "vix",
    "^VIX9D": "vix9d",
    "^VIX1D": "vix1d",
    "^VIX3M": "vix3m",
    "^IRX": "irx",
}
d = {}
for t, n in T.items():
    h = yf.Ticker(t).history(start="2024-01-01", end="2027-01-02")
    h.index = pd.to_datetime(h.index.date)
    d[n] = h.Close
    if n == "spx":
        d["spx_open"] = h.Open
pd.DataFrame(d).to_csv(o + "daily.csv")
x = {}
for t in ["^CNDR", "^BFLY", "^PUT", "^BXM"]:
    h = yf.Ticker(t).history(period="730d", interval="1h")
    x[t[1:].lower()] = h.Close.groupby(h.index.date).last()
pd.DataFrame(x).to_csv(o + "cboe_idx.csv")
s = yf.Ticker("^SPX")
jobs = []
for e in ["2027-01-04", "2027-01-08", "2027-01-15", "2027-01-22", "2027-01-29", "2027-02-19"]:
    c = s.option_chain(e)
    for k, df in (("C", c.calls), ("P", c.puts)):
        df = df[(df.strike % 100 == 0) & df.strike.between(6400, 7900)]
        jobs += [(e, k, r.strike, r.contractSymbol) for r in df.itertuples()]


def g(j):
    try:
        h = yf.Ticker(j[3]).history(period="max")
        h = h[h.Volume >= 20]
        return pd.DataFrame(
            dict(
                date=h.index.date,
                px=h.Close.values,
                vol=h.Volume.values,
                exp=j[0],
                cp=j[1],
                k=j[2],
                sym=j[3],
            )
        )
    except Exception:
        return None


with ThreadPoolExecutor(8) as p:
    r = [q for q in p.map(g, jobs) if q is not None and len(q)]
pd.concat(r).to_csv(o + "opts.csv", index=False)
print(len(jobs), len(r), sum(map(len, r)))
