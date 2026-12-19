# S004 development report · Trend timing across 18 country equity markets

- **Code commit:** `a3f2b2a` (grid at `6d2a31f`; `a3f2b2a` is a lint-only change) · **Data:** `yahoo_country_etfs@f3ae8866` bars / `@4dc65c81` actions (Yahoo, fetched 2026-12-15), `fred_market@e55307e9` (DTB3) · **Seed:** 17 · machine-readable: `run.json`, `selected_series.parquet`
- **Split:** development 2000-01-03 → 2021-03-04 only. The holdout was not read.
- **CPCV:** N=10, k=2, purge 21, embargo 21. No fitted parameters, so paths are identical.
- **Pre-registration:** `research/ideas/S004.md` (commit `1d8f62c`, before any S004 code).
- **Flags:** none (fixed set of the 17 original iShares country ETFs, all still trading, plus SPY).

Facts are simulation outputs; estimates carry uncertainty; interpretation is labelled.

## 1. Grid (4 trials) and selection

Active = strategy − (same weighting fully invested × average exposure + T-bills × the rest). Sharpe in excess of cash.

| signal | weighting | exposure | Sharpe xs cash | active SR ± SE | active DSR | DSR xs cash |
|---|---|---|---|---|---|---|
| sma | equal | 62% | 0.46 | 0.10 ± 0.20 | 0.22 | 0.79 |
| **sma** | **invvol** | **63%** | **0.48** | **0.12 ± 0.20** | **0.24** | **0.81** |
| tsmom | equal | 58% | 0.36 | 0.03 ± 0.20 | 0.13 | 0.64 |
| tsmom | invvol | 59% | 0.39 | 0.06 ± 0.20 | 0.16 | 0.69 |

- Selected by the pre-registered rule: **sma / invvol** (stability ratio 0.80; neighbours 0.10, 0.06, 0.17 (SMA 150), 0.09 (SMA 250)).
- **N for DSR (owner rule, RESEARCH.md §3):** N_eff = **7** from clustering the CAPM-residual active returns of all 22 grid trials S001–S004 at ρ > 0.7 (4 at 0.5, 15 at 0.9). With raw N = 22 the active DSR would be 0.11.

## 2. Selected configuration vs benchmarks

| | CAGR | vol | Sharpe xs cash | max DD |
|---|---|---|---|---|
| S004 (sma, invvol) | 6.3% | 10.8% | 0.48 | 19.9% |
| Exposure-matched static (63% inv-vol all markets + T-bills) | 4.8% | 12.7% | 0.31 | 42.0% |
| Inv-vol all markets, fully invested | — | — | 0.31 | — |

- Matched excess CAGR **+1.4%/yr** (fact). Active SR **0.12 ± 0.20**; PSR(active > 0) 0.71 before any correction (estimate).
- 3,328 trades, 374 partial fills from the participation cap (early-year illiquidity), turnover 1.8×/yr, modelled costs 30 bp/yr.
- Correlation: S002 total 0.65 / **active 0.60**; S003 active 0.09; max |active ρ| with any earlier grid trial 0.74, so this is correctly a variant of S002.

## 3. Significance

- **Active DSR 0.24 (fails 0.95).** Absolute DSR xs cash 0.81 (fails). Deflated SR xs cash 0.20.
- **Active PBO at S = 16: 0.57 (fails 0.25)**; 0.33–0.59 over S ∈ {8..20}.
- MinTRL of the active edge ≈ 47,000 trading days.

## 4. Robustness

| run | Sharpe xs cash | active SR | active DSR |
|---|---|---|---|
| base | 0.48 | 0.12 | 0.24 |
| costs ×1.5 / ×2 | 0.46 / 0.45 | 0.10 / 0.09 | 0.22 / 0.20 |
| delay +1 | 0.50 | 0.15 | 0.28 |
| offsets 1–5 days | 0.38–0.51 | 0.04–0.15 | 0.14–0.29 |

- Mean active SR across offsets 0–5: 0.09 (base day is on the lucky side).
- Leave-one-market-out: 0.10–0.13, all positive (no single market drives it).

## 5. Breadth, time and regimes

- **Breadth: only 10 of 18 markets** have a positive active SR when timed alone (kill 6 needs 12). Best: Malaysia 0.21, US 0.19, Australia 0.13. Worst: Belgium −0.19, France −0.19, Netherlands −0.15. Max drawdown falls in every market (e.g. Sweden 65% → 32%), but the cost of whipsaws eats the gain in about half of them.
- **Time concentration:** 2008 supplies **112%** of cumulative active log P&L (the rest nets to slightly negative). Leave-one-year-out minimum z **0.14** (dropping 2008).
- **Decay:** active SR 0.47 ± 0.28 in 2000–2009, **−0.31 ± 0.29 in 2010–2021**. The 2010s (euro crisis whipsaws 2010–12, V-shaped 2016, 2018–19, 2020) lost money against static exposure.

| regime | active /yr | active SR |
|---|---|---|
| high vol | −1.9% | −0.14 |
| low vol | +3.8% | 0.85 |
| market down 12m | −2.2% | −0.17 |
| market up 12m | +3.9% | 0.78 |
| 2000–02 / 2003–07 / 2008–09 | +1.2% / +6.2% / +9.3% | 0.16 / 1.25 / 0.42 |
| 2010–14 / 2015–21 | −2.4% / −2.7% | −0.31 / −0.32 |

Interpretation (revised after the critic, finding 1): the strategy averages 63% exposure but its realised beta to its fully invested benchmark is only 0.36, because it is out mostly during high-vol bears. The exposure-matched static blend therefore carries more market risk than the strategy, which makes the time-concentration and breadth results benchmark-dependent. Against a beta-matched benchmark (critic's check) the active SR is 0.36 (NW alpha 2.9%/yr, t 1.74), the top year is 2006 at 34%, LOYO z 1.27, and 14/18 markets are positive; vol-matched SR 0.20; PIT trailing-beta SR 0.34. No timing convexity (Henriksson–Merton t 0.74): the benefit is vol-timing, not market-timing skill.

## 6. Risk-model outputs

- Raw DD₅₀/DD₉₀/DD₉₅/DD₉₉: 8.7% / 14.8% / 17.0% / 22.2% vs the static blend scaled to the same vol 8.8% / 16.9% / 20.9% / 27.5%. The drawdown benefit is real but modest at matched vol; the historical max DD halves (19.9% vs 42.0%).
- σ* = 9.3% (binding: Kelly on the weak edge; σ_DD 10.9%); DD₉₀ at σ* 12.8% (passes kill 8).
- Kupiec/Christoffersen still not in the report generator (open follow-up).

## 7. Kill criteria (pre-registered)

| # | criterion | value | result |
|---|---|---|---|
| 1 | active DSR ≥ 0.95 | 0.24 | **fail** |
| 2 | abs DSR xs cash ≥ 0.95; active PBO ≤ 0.25 | 0.81; 0.57 | **fail** |
| 3 | matched excess CAGR > 0 | +1.4% | pass |
| 4 | costs ×2 active DSR ≥ 0.90; delay +1 > 0; offset mean > 0 | 0.20; 0.15; 0.09 | fail (costs, only because base DSR is low) |
| 5 | top year ≤ 50%; LOYO z ≥ 1.28 | 112% (2008); 0.14 | **fail** |
| 6 | ≥ 12/18 markets positive; LOMO all > 0 | 10/18; min 0.10 | **fail** (breadth) |
| 7 | a stable config | ratio 0.80 | pass |
| 8 | DD₉₀ at σ* ≤ 15% | 12.8% | pass |

## 8. Known limitations

- Early-year country ETF liquidity is thin; fills are capped at 5% ADV but the cost model may still understate 1996–2002 spreads (would only weaken the result).
- No FX hedge: country ETF returns include USD moves, which the trend signal also reacts to.

## 9. Decision

**Reject.** The benchmark-robust failure is significance: active DSR is 0.24 / 0.36 / 0.60 / 0.65 under exposure-, vol-, PIT-beta- and full-beta-matched benchmarks (all below 0.95), and active PBO is 0.33–0.59 at every block count. Time concentration (2008 > 100% of active P&L) and breadth (10/18) also fail as pre-registered, but those two depend on the exposure-matched benchmark, which penalises a vol-timing strategy whose beta (0.36) is far below its average exposure (0.63). Widening to 18 markets did not produce significance, and the active return was negative across 2010–2021 under the primary benchmark. The drawdown reduction is real (max DD 20% vs 42%; DD₉₀ at matched vol 14.8% vs 16.9%) and goes into the lessons. The holdout stays untouched.

## 10. Critic review (pre-holdout)

Verdict: REVISE (wording only); the REJECT decision is confirmed. No leakage (144 real-data truncation and future-corruption checks: 0 mismatches), N_eff construction follows the pre-registration, partial fills don't change the result, data is clean apart from one bad EWK open print and stale early prices. This section and §5/§9 were reworded per finding 1. Full table in the STRATEGIES.md entry.
