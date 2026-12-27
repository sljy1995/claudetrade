# S008 development report · Short-horizon trend timing in bitcoin and ether

- **Code commit:** `4bd0bf0` · **Data:** `yahoo_crypto@794c4e13` (BTC-USD, ETH-USD; UTC daily bars, available 00:15 UTC next day), `fred_market_s008@f858e20e` (DTB3, one-business-day lag) · **Seed:** 17 · machine-readable: `run.json`, `selected_series.parquet`
- **Split:** crypto development 2014-09-17 → 2024-02-27 only (`research/holdout_crypto.yaml`). The holdout (2024-03-20 → 2026-12-25) was not read.
- **Calendar:** 365 days per year for annualisation and cash. Decisions on Sundays see bars through Saturday and execute Monday 00:00 UTC (≥ 25 h stale).
- **CPCV:** N=10, k=2, purge 21, embargo 21 (days). The rule has no fitted parameters.
- **Pre-registration:** `research/ideas/S008.md`, commit `cbdba9a`, pushed before any code (`74c21d4`). A full report run at `74c21d4` was seen before a report-only fix (`4bd0bf0`): the RISK.md §1 horizon H = 12 months is 365 bars on this calendar (it had defaulted to 252), and the SPY correlation was added. The fix changes only σ* and kill 8; selection and kills 1–7 are identical in both runs. The 17 robustness trials of the first run stay logged (re-logged at `4bd0bf0`). `tests/test_preregistration.py` passes.
- **Costs:** IBKR crypto (Paxos) 18 bp commission + 5 bp half-spread + square-root impact.
- **Flags:** none. Universe mildly ex post (two largest coins), disclosed in the idea file.

## 1. Grid (4 trials)

Active = strategy − exposure-matched static (e × equal-slot buy-and-hold + (1 − e) × T-bills). Sharpe in excess of cash; buy-and-hold equal slots: 1.06.

| L (days) | exposure | Sharpe xs cash | active SR ± SE | active DSR | PSR(active > 0) | abs DSR |
|---|---|---|---|---|---|---|
| 7 | 0.53 | 0.77 | 0.00 ± 0.33 | 0.02 | 0.501 | 0.69 |
| 14 | 0.54 | 1.25 | 0.63 ± 0.33 | 0.48 | 0.973 | 0.98 |
| **28** | 0.56 | 1.33 | 0.83 ± 0.32 | 0.72 | 0.995 | 0.99 |
| 56 | 0.59 | 1.21 | 0.70 ± 0.34 | 0.57 | 0.984 | 0.96 |

- Selected by the pre-registered rule: **L = 28** (highest active DSR; neighbours L = 14 and 56 give median active SR 0.66, ratio 0.80 ≥ 0.70, stable).
- N for DSR: **N_eff = 14** from weekly CAPM-residual active returns of all 34 grid trials S001–S006 and S008 (ρ > 0.7; 9 at 0.5, 22 at 0.9; daily-intersection value 15). Clustering uses only weeks every trial covers, so adding S008 shrinks the window from 1,105 to 338 weeks (2014-09 → 2021-03); prior-only weekly N_eff is 12. Max |weekly active ρ| of S008 L = 28 with any earlier trial: 0.08.
- The four configs' active returns are only moderately correlated (CAPM residuals ρ 0.24–0.65), which is why S008 adds about three clusters to N_eff, and the PBO reflects real instability in the ranking: active PBO 0.60 at S = 16 (0.60–0.70 for S ∈ {8..20}).

## 2. Selected configuration (L = 28)

| | CAGR | vol | Sharpe xs cash | max DD |
|---|---|---|---|---|
| S008 (CPCV) | 78.5% | 53.0% | 1.33 | 68.9% |
| S008 (continuous run) | 76.3% | 53.2% | 1.31 | 69.4% |
| Exposure-matched static (e = 0.56) | 43.4% | 40.6% | 1.06 | 72.7% |
| Buy-and-hold equal slots | 67.3% | 72.8% | 1.06 | 92.0% |

- Active **+27.7%/yr at 33.4% tracking error; active SR 0.83 ± 0.32** (PSR 0.995 before deflation). Beta-matched (CAPM residual) active SR 0.81. Monthly active hit rate 56% ± 9 pp (114 months).
- Implementation: turnover 10.4×/yr, costs **404 bp/yr**, 439 fills (168 cash-limited partials when fully invested; 1 participation-capped, 2015). Much of the turnover is weekly re-balancing of slot weights, not trend flips.
- Correlation (weekly, 2014-09 → 2021-03): total return vs SPY 0.14; active vs SPY 0.03.

## 3. Robustness and concentration

- **Costs ×1.5 / ×2:** active SR 0.77 / 0.72; active DSR 0.66 / **0.59**.
- **Delay +1 day:** active SR 0.59 (DSR 0.43). **Offsets 0–6:** 0.83, 0.77, 0.68, 0.66, 0.71, 0.72, 0.97 (mean 0.76).
- Variants (own matched static): inverse-vol slots 0.86; daily decisions 0.85.
- **Each coin alone:** BTC 0.77 ± 0.33 (from 2014-12-16; max DD 73% vs 85% buy-and-hold); ETH 0.53 ± 0.40 (from 2018-02-07; 74% vs 92%).
- **Time concentration:** active log P&L by year: 2014 +0.00, 2015 +0.28, 2016 +0.09, 2017 +0.70, 2018 +0.16, 2019 -0.09, 2020 +0.40, 2021 +0.59, 2022 +0.20, 2023 -0.16, 2024 -0.07. Top year 2017 = 33% of the total; 8 of 11 years positive. Leave-one-year-out min z 2.00 (dropping 2017).
- **Day concentration (critic):** the 20 best days carry 73% of cumulative active log P&L (top 10: 43%); the year-based kill 5 can't see this.
- **Decay:** the three negative years are 2019, 2023 and 2024 (Jan–Feb); 2023-24 active SR −0.92. The Liu–Tsyvinski results were public from 2018. Ten years can't separate decay from noise, but the recent sign is adverse.

| regime | days | hold SR xs | S008 SR xs | active /yr | active SR |
|---|---|---|---|---|---|
| high_vol | 1937 | 0.95 | 1.30 | +33.2% | 0.87 |
| low_vol | 1514 | 1.27 | 1.42 | +20.6% | 0.80 |
| mkt_down_12m | 1206 | 0.57 | 0.74 | +8.6% | 0.27 |
| mkt_up_12m | 2245 | 1.28 | 1.58 | +37.9% | 1.12 |
| 2014-16 | 837 | 1.16 | 1.43 | +19.9% | 0.71 |
| 2017 | 365 | 3.18 | 2.84 | +78.8% | 1.84 |
| 2018 | 365 | -1.72 | -1.35 | +25.8% | 0.59 |
| 2019-20 | 731 | 1.74 | 1.65 | +20.0% | 0.65 |
| 2021 | 365 | 1.62 | 2.21 | +65.8% | 1.86 |
| 2022 | 365 | -1.13 | -0.43 | +26.7% | 0.72 |
| 2023-24 | 423 | 2.36 | 1.22 | -18.0% | -0.92 |

The expected-regime section held: gains in trending years (2017, 2018, 2021, 2022), losses in choppy 2019 and 2023. Active return is positive in both bear years (2018 +26%/yr, 2022 +27%/yr) and also in bull years, so it is not just a short-volatility or bear-market hedge.

## 4. Risk outputs

- DD₅₀/DD₉₀/DD₉₅/DD₉₉ unscaled 33 / 49 / 56 / 70% over 12 months.
- RISK.md §1: deflated SR 0.73, Kelly f 0.50, σ_DD 13.9% → **σ* 13.9%** (binding: loss capacity (drawdown)), i.e. 26% of the unscaled position. At σ*, DD₅₀/DD₉₀/DD₉₉ = 9.4 / 15.00 / 24.1%.
- Kill 8 is degenerate here: σ_DD is defined so that DD₉₀ ≈ DD_max, so DD₉₀ at σ* lands on 15% by construction (15.001%). It is recorded as fired, but the decision doesn't rest on it.
- MinTRL for the active SR: 1434 days (holdout 1,011); for the excess SR 563 days.

## 5. Kill criteria (pre-registered)

| # | criterion | value | result |
|---|---|---|---|
| 1 | active DSR ≥ 0.95 | 0.72 | **fail** |
| 2 | absolute DSR ≥ 0.95 and active PBO ≤ 0.25 | 0.987 (continuous 0.984); PBO 0.60 | **fail** (PBO) |
| 3 | matched excess CAGR > 0 | +35.1%/yr | pass |
| 4 | costs ×2 active DSR ≥ 0.90; delay +1 > 0; offsets mean > 0 | 0.59; 0.59; 0.76 | **fail** (costs) |
| 5 | top year ≤ 50%, LOYO z ≥ 1.28 | 33%; 2.00 | pass |
| 6 | each coin alone active SR > 0 | min 0.53 | pass |
| 7 | a stable config exists | yes (ratio 0.80) | pass |
| 8 | DD₉₀ at σ* ≤ 15% | 15.001% | fail (degenerate, see §4) |

## 6. Interpretation

Fact: in 2014–24 a weekly 28-day trend rule on BTC and ETH beat its exposure-matched static blend by 28%/yr (active SR 0.83), in both coins, in 8 of 11 years, in bull and bear years, and with stable neighbours. That is the strongest active result in this project so far (S001–S006 best: 0.35).
Estimate: after deflating for N_eff = 14 trials, P(true active SR > 0) is 0.72, below the 0.95 bar, and at double costs it is 0.59. Ten years of one asset class is not enough evidence at this SE (±0.32).
Interpretation: the edge is plausible but not established. Costs are large (4%/yr; doubling them cuts active SR from 0.83 to 0.72), and the most recent 14 months were the worst.

## 7. Decision

**Rejected** at this specification: kills 1, 2 (PBO) and 4 fire. Holdout not run and preserved. The natural follow-ups (a new pre-registration each, counted in N_eff): cut turnover with a no-trade band or monthly slot re-weighting, and execute with CME/Coinbase futures at lower cost; widen the cross-section with more IBKR-tradable coins for breadth.
