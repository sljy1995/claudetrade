# S002 development report · Trend-timing overlay on SPY with macro confirmation

- **Code commit:** `fd581bf` (grid and report) · **Data:** `yahoo_us_equities@69f77d66` bars / `@4767b243` actions (Yahoo, fetched 2026-12-13 after the spin-off fix), `alfred_macro@e43a487d` (UNRATE vintages), `fred_market@f88e63cc` (DTB3, BAA10Y) · **Seed:** 11 · machine-readable: `run.json`, `selected_series.parquet`
- **Split:** development 2000-01-03 → 2021-03-04 only. The holdout was not read.
- **CPCV:** N=10, k=2, purge 21, embargo 21. No fitted parameters, so the 9 paths are identical; each ~2-year group starts flat.
- **Pre-registration:** `research/ideas/S002.md` (commit `38151f4`).

Facts are simulation outputs; estimates carry uncertainty; interpretation is labelled.

## 1. Grid (6 trials) and selection

| macro | freq | Sharpe | CAGR | vol | max DD | avg exposure | active SR vs static | active DSR | DSR |
|---|---|---|---|---|---|---|---|---|---|
| none | M | 0.75 | 8.6% | 12.0% | 22.3% | 73% | 0.19 | 0.27 | 0.967 |
| none | W | 0.47 | 4.9% | 11.5% | 21.7% | 72% | −0.11 | 0.02 | 0.721 |
| **unrate** | **M** | **0.76** | **10.7%** | **14.9%** | **33.7%** | **83%** | **0.35** | **0.55** | **0.969** |
| unrate | W | 0.70 | 9.8% | 15.0% | 33.7% | 83% | 0.27 | 0.41 | 0.947 |
| credit | M | 0.71 | 8.4% | 12.5% | 22.3% | 76% | 0.16 | 0.22 | 0.950 |
| credit | W | 0.52 | 5.8% | 12.2% | 27.3% | 76% | −0.05 | 0.04 | 0.790 |

- Pre-registered rule (highest active DSR, stability ≥ 70%) selects **macro = unrate, monthly**. Stability ratio 0.94 (neighbours: none-M 0.75, credit-M 0.71, unrate-W 0.70, SMA150 0.76, SMA250 0.71).
- DSR uses N = 14 (8 S001 + 6 S002 grid trials, as pre-registered); N_eff = 1 within S002 and 2 across S001+S002 (correlation clustering at 0.7). Sharpe variance across trials is floored at one Sharpe's sampling variance.
- Weekly decisions are worse than monthly in every macro setting (more whipsaws, same protection).

## 2. Selected configuration vs benchmarks (same dates, same CPCV restarts, cash earns T-bills)

| | Sharpe | CAGR | vol | max DD |
|---|---|---|---|---|
| S002 (unrate, M) | 0.76 | 10.7% | 14.9% | 33.7% (2020-03-23) |
| Static 83% SPY + 17% T-bills (exposure-matched) | 0.46 | 6.3% | 16.3% | 46.4% |
| SPY buy and hold | 0.44 | 7.0% | 19.6% | 53.8% |

- Exposure-matched excess CAGR: **+4.4%/yr**. Active Sharpe vs static **0.35 ± 0.19**; PSR(active > 0) = 0.944 even before any multiple-testing correction; **active DSR 0.55** at N = 14 (0.88 at N_eff = 2).
- Correlation with SPY 0.76. 17 switches in 21 years; 17% of days in cash; median risk-off spell 22 days (max 355); turnover 0.8×/yr.

## 3. Significance

- Absolute DSR 0.969 (passes 0.95, but uninformative for a long-equity strategy, see S001 lesson).
- Active DSR 0.55 (**fails** 0.95).
- PBO (CSCV, 6 trials) at the pre-registered S = 16: **0.284 (fails 0.25)**; across S ∈ {8..20}: 0.21–0.32, median 0.225. PBO of the active series at S = 16: 0.05.
- Deflated Sharpe estimate 0.41. MinTRL: 1,233 days (absolute), 5,701 days (active), vs 1,427 holdout days. **Interpretation:** the holdout is too short to confirm the timing edge on its own; it could only confirm absolute SR > 0.
- No factor regression: a single-index timing strategy's alpha vs market is by construction its timing return; the active-vs-static test above is the relevant one.

## 4. Robustness

- Costs ×1.5 / ×2: Sharpe 0.75 / 0.75, DSR 0.968 / 0.966, active SR 0.34 / 0.34 (turnover is low; costs are negligible).
- Delay +1 day: Sharpe 0.74, active SR 0.34.
- SMA 150 / 250: Sharpe 0.76 / 0.71, active SR 0.36 / 0.30.
- Secondary instrument (EW `us_large_cap_static`, SURVIVORSHIP_BIASED): overlay Sharpe 0.99 vs EW buy-and-hold 0.78, active SR vs matched static 0.25, max DD 35% vs 48%. Sign agrees with SPY.
- Universe subsamples: not applicable (single instrument).

## 5. Regimes and concentration

| Regime | Days | Sharpe | Active (ann.) |
|---|---|---|---|
| high vol | 1,890 | 0.65 | +3.6% |
| low vol | 3,436 | 0.89 | +3.9% |
| market down 12m | 1,493 | 0.86 | +9.5% |
| market up 12m | 3,833 | 0.71 | +1.6% |
| 2000–02 | 752 | −0.18 | +7.0% |
| 2003–07 | 1,258 | 1.15 | +2.5% |
| 2008–09 | 505 | 1.16 | +13.6% |
| 2010–14 | 1,258 | 1.11 | +3.5% |
| 2015–21 | 1,553 | 0.62 | +0.4% |

- Active log P&L by year: positive in 18 of 22 years. Top year 2008 = 35% of the total (passes the 50% limit). 2001, 2002 and 2008 together = 61%.
- Leave-one-year-out active Sharpe, worst case (drop 2008): 0.31 ± 0.21, z = 1.45 > 1.28 (passes at 90% one-sided).
- **Interpretation:** about half of the active Sharpe comes from being 100% in SPY in bull markets while the static benchmark holds 17% cash. That is legitimate timing (exposure is high when the trend is up), but it means the edge is mostly "be out during the two recessionary bears, in otherwise". With two such episodes in the sample, the evidence is thin, which is why significance fails.
- The UNRATE confirmation did not exit in March 2020 (unemployment had not risen yet), so the selected configuration took the full 34% COVID drawdown. Price-only (none-M) exited and has max DD 22%. Exogenous shocks are the known failure mode of macro confirmation.

## 6. Risk model (RISK.md §1)

- σ* = 11.7% (binding: drawdown capacity, DD_max 15% at α = 10%/yr), vs strategy vol 14.9% → scale 0.79.
- Bootstrap DD (252-day horizon), raw: DD₅₀ 11.1%, DD₉₅ 24.8%, DD₉₉ 33.9%. Vol-matched static: 12.2% / 26.4% / 34.8%. SPY: 15.9% / 33.7% / 43.8%.
- At σ*: DD₅₀ 8.8%, DD₉₅ 19.9%, **DD₉₉ 27.4% (fails kill criterion 8 as written)**. Note: σ* is defined so that P(DD > 15%) ≤ 10%, so DD₉₀ ≈ 15% by construction; requiring DD₉₉ ≤ 15% is stricter than the owner's appetite and would fail any strategy. The criterion was copied from S001, whose critic flagged the same mis-specification. It is reported as failed but is not used as a reason for the decision.
- **Interpretation:** the stationary bootstrap resamples 20-day blocks, so it cannot see the timing benefit (avoiding long bear spells). At matched vol, bootstrap DD₉₅ is only 6% lower than static, while the historical max DD is 27% lower (33.7% vs 46.4%; 22.3% vs 41.8% for none-M). The drawdown benefit is real in the two historical bears, but it rests on those two episodes.

## 7. Portfolio contribution

No paper or live strategies exist, so the marginal portfolio Sharpe is not defined yet. As an overlay, S002 would apply to other sleeves; its value there is the same timing claim that fails significance here.

## 8. Kill criteria (pre-registered)

| # | Criterion | Result | Verdict |
|---|---|---|---|
| 1 | Active DSR ≥ 0.95 | 0.55 (PSR before correction 0.944) | **fail** |
| 2 | Absolute DSR ≥ 0.95 and PBO ≤ 0.25 at S = 16 | 0.969; PBO 0.284 | **fail** (PBO) |
| 3 | Matched excess CAGR > 0 | +4.4% | pass |
| 4 | Costs ×2 DSR ≥ 0.90, delay +1 active SR > 0 | 0.966; 0.34 | pass |
| 5 | Top year ≤ 50% of active log P&L; LOYO active SR > 0 at 90% | 35%; z = 1.45 | pass |
| 6 | Some config stable | unrate-M 0.94 | pass |
| 7 | EW overlay active SR ≥ 0 | 0.25 | pass |
| 8 | DD₉₉ at σ* ≤ 15% | 27.4% | fail (criterion mis-specified, see §6) |

## 9. Known limitations

- Only two recessionary bear markets (2000–02, 2008–09) in the development window; the result's significance can't exceed what two episodes support.
- T-bill accrual uses the previous day's DTB3 (accounting, not a signal).
- BAA10Y and DTB3 are current FRED series with a 1-day lag (not vintages); UNRATE uses ALFRED first releases.
- CPCV paths are identical (rule-based); the distribution across paths is degenerate.
- Remaining Yahoo data issue: TMUS 2013-05-01 fake −30% (affects only the EW overlay, ≈ −0.3% for one day).

## 10. Decision

**Rejected.** Primary reason: kill criterion 1. Timing adds no significant risk-adjusted return over static exposure (active DSR 0.55 at N = 14; 0.88 at N_eff = 2; PSR 0.944 even uncorrected). Secondary: kill criterion 2 via the absolute DSR measured in excess of cash, 0.926 < 0.95 (critic finding 1). The PBO failure (0.284 at S = 16) depends on the block count and on absolute rather than active ranks, so it isn't relied on. Holdout not run and still untouched.

## Addendum after critic review (2026-12-13)

- **Excess-of-cash Sharpe (critic Major 1).** Now that the engine accrues T-bill interest, absolute Sharpe should be in excess of cash. Selected config: Sharpe 0.65 (not 0.76), absolute DSR 0.926 (fails). Static and SPY: 0.36. The active test is unaffected (cash cancels).
- **Wording (critic 6).** UNRATE uses the latest vintage known at each decision date (point in time), not strictly the first release.
- **Truncation leakage test** added (`tests/test_trend_timing.py`); the critic's independent check over 255 decisions found 0 mismatches.
- Dropping both 2002 and 2008 leaves an active Sharpe of 0.26 (z = 1.19), which supports the rejection.
