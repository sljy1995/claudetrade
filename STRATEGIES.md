# STRATEGIES.md

This is the logbook of every strategy idea: tested, promoted or retired. It is the human-readable record, and the machine-readable state lives in `research/registry.yaml` and `research/trials.jsonl`. Claude updates this file at every status change. **Nothing is ever deleted.** Retired and rejected entries stay, so future research knows what has been tried and the trial count (N_eff) stays honest.

## Before proposing an idea: prior-art check

Search this log first, by family, keywords and signal definition. Then run the quantitative check:

1. **Signal correlation.** Compute the rank correlation of the new signal's cross-sectional scores with every existing entry's scores, over the development period.
2. **Return correlation.** Compute the correlation of a quick prototype's return stream with existing entries' CPCV return streams.

**Treat it as a variant if** either correlation is above 0.7 with an existing entry. A variant is not a new idea:

- It gets its own ID, but must link to the parent under **Related prior ideas**.
- Its trials count in the parent's N_eff cluster.
- It needs a stated reason why it should succeed where the parent failed.

A re-parameterised idea must never be logged as fresh, because that hides earlier attempts and inflates significance.

## Status lifecycle

`idea → in_development → critic_review → holdout_tested → {rejected | inconclusive | paper} → live_candidate → live → retired`

- `rejected`: failed a RESEARCH.md test with adequate evidence. That specification is final.
- `inconclusive`: insufficient evidence. It may continue only with prospective paper trading as its holdout.
- `live_candidate`: passed the RISK.md §10 gates and is awaiting the owner's approval in `config/live_approved.yaml`.
- `retired`: removed after decay or a demotion trigger. The reason is recorded.
- **No status other than `live` with an owner entry in `config/live_approved.yaml` authorises real-money trading.** A `paper` or `live_candidate` status is not approval.

## Portfolio summary

*Updated at each rebalance review.*

| Metric | Paper book | Live book |
|---|---|---|
| Strategies (count) | 0 | 0 |
| Deflated portfolio Sharpe (target ≥ 1.2) | — | — |
| Effective number of bets (≥ 8) | — | — |
| Current σ*_t / ES*_t / f_t (RISK.md §1) | — | — |
| Risk state (ACTIVE / REDUCE / REVIEW / HALTED) | — | — |
| Pairwise strategy correlation (max / mean) | — | — |

## Lessons learned (cross-strategy summary)

*Claude rewrites this section whenever an entry reaches a decision: rejected, inconclusive, paper, live or retired. It is the first thing to read before proposing a new idea.*

**What has worked**

| Pattern / finding | Evidence (entry IDs, key stats) | Conditions it depends on (regime, universe, costs) |
|---|---|---|
| A 200-day trend gate on the equal-weight index cuts max DD roughly in half | S001: all 4 gated configs DD 18–24% vs 43–50% ungated; gated EW SR 0.91 vs 0.78 | Depends on the 2000–02 and 2008 bear markets; whipsaws in fast V-shaped rebounds; not yet tested out of sample |

**What has failed**

| Failure mode | Entries affected | Stage it was caught (dev / critic / holdout / paper / live) | How to avoid it next time |
|---|---|---|---|
| Selection edge not significant vs exposure-matched EW; absolute Sharpe and DSR vs 0 looked strong | S001 | critic | Always report active-return Sharpe/DSR vs the benchmark with the same overlay (e.g. gated EW) |
| Headline drawdown depends on the rebalance day | S001 | critic | Report metrics averaged over rebalance offsets 0–5 days |
| PBO flips with the CSCV block count | S001 | critic | Pre-register the block count, or use the median over S ∈ {8..20} |
| Survivorship-biased static universe | S001 | pre-registration (disclosed) | Get a point-in-time universe before relying on any result |

**Scorecard by family:** ideas tried, how many reached paper or live, and the most common reason for rejection.

| Family | Tried | Paper | Live | Most common rejection reason |
|---|---|---|---|---|
| momentum | 1 | 0 | 0 | No significant excess over equal weight (S001) |

**Open questions:** hypotheses the evidence suggests but that haven't been tested yet.

- Is the trend gate a portfolio-level timing overlay worth testing on its own (vs EW, with a pre-registered rule), rather than as part of a selection strategy?
- Does momentum selection work in a broader, point-in-time universe (mid caps, delisted names), where the factor is less crowded?
- Known data issue: Yahoo spin-offs double-counted (split + dividend on the same ex-date). Fix before S002.

## Index

| ID | Name | Family | Status | Deflated SR | DSR | PBO | Marginal ΔSR to portfolio | Last update |
|---|---|---|---|---|---|---|---|---|
| S001 | Risk-adjusted momentum with trend gate | momentum | rejected | 0.80 | 0.9999* | 0.29 | n/a | 2026-12-09 |
| S002 | Trend-timing overlay on SPY with macro confirmation | trend/regime timing | in_development | — | — | — | — | 2026-12-13 |

*DSR vs SR=0; active-return DSR vs EW is 0.52.

**Running trial count:** total trials 10 for S001 (8 grid + 2 smoke, 1 crashed), N_eff 1 (from `research/trials.jsonl`).

---

## Entry template

Copy this for each new idea (`S###` IDs, never reused). The **Pre-registration** section is written and committed *before* any backtest is run.

```markdown
### S001 · <short name>

**Status:** idea · **Family:** <momentum / reversal / quality / PEAD / low-vol / macro-rotation / ...> · **Created:** YYYY-MM-DD · **Last updated:** YYYY-MM-DD
**Related prior ideas:** <IDs, with max signal/return correlation> · **Parent (if variant):** <ID or none>

#### Pre-registration (frozen before testing; commit hash: …)
- **Hypothesis & economic rationale:** who is on the other side, why the edge persists, the literature.
- **Expected regime:** where it should work and where it should fail.
- **Universe, frequency & intended holding period:**
- **Signal definition & decision-time information** (exactly what is known when, and the publication lags):
- **Data sources & point-in-time limitations:**
- **Benchmark (exposure-matched) & cost assumptions:**
- **Entry / exit families (RISK.md §4):**
- **Selection rule for the final configuration:** (RESEARCH.md §2)
- **Holdout boundary:** (from `research/holdout.yaml`)
- **Kill criteria:** results that would reject the idea.
- **Expected correlation to existing strategies:**

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff:
- Median and 5–95% across paths: return, excess return vs benchmark, Sharpe, max DD, turnover, exposure, trade count, avg holding period:
- Deflated SR; DSR; PBO:
- Factor-adjusted alpha t-stat (raw / HLZ-adjusted):
- Robustness: parameter stability ratio, costs ×1.5/×2, delay +1 bar, universe subsamples, regimes, leave-one-year/sector-out:
- Drawdown distribution DD₅₀ / DD₉₅ / DD₉₉; stop-slippage p95:
- Flags: SURVIVORSHIP_BIASED / LIMITED_EVIDENCE / none
- Report: `research/reports/<id>/<commit>.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|

#### Holdout (one-time)
- Date run, commit:
- Holdout Sharpe (90% CI); inside the development predictive interval?:
- Decision: reject / inconclusive / paper, with the reason.

#### Paper trading
- Start date, allocation, Sharpe SE (target ≤ 0.5), consistency test p-value, implementation shortfall vs model:

#### Live
- Owner approval date & allocation step (25 / 50 / 100%):
- Live vs paper consistency at each step:

#### What went well / what failed
- **Went well:** what held up, and why we think so, with the evidence.
- **Failed:** what broke, the stage it was caught at, and its root cause (data, overfitting, costs, regime, execution, thesis wrong).
- **Lesson:** the one transferable takeaway, which is copied into the Lessons learned summary.

#### Next step
- The single next action and what result would change the plan. Keep it current whenever the status changes.

#### Retirement
- Date, trigger (DD₉₉ / exception test / CUSUM / posterior P(SR>0) < 0.2 / owner), lessons learned:
```

---

## Entries

### S001 · Risk-adjusted momentum with trend gate

**Status:** rejected · **Family:** momentum (with trend-filter timing) · **Created:** 2026-12-09 · **Last updated:** 2026-12-09
**Related prior ideas:** none (first entry) · **Parent (if variant):** none

#### Pre-registration (frozen before testing; commit hash: b928f74)
- **Hypothesis & economic rationale:** smooth intermediate-term winners keep outperforming (under-reaction to gradual news, lagged performance-chasing flows). Vol-scaling favours steady winners and lowers crash exposure. Full text in `research/ideas/S001.md`.
- **Expected regime:** trending and steady bull markets; fails at sharp reversals and in trendless chop.
- **Universe, frequency & intended holding period:** `us_large_cap_static` (107 names, 11 sectors, SURVIVORSHIP_BIASED); monthly rebalance; 2–6 month holds.
- **Signal definition & decision-time information:** score = total return (t−L → t−21) / its daily vol; top q by score; inverse-63d-vol weights, 10% name cap, 30% sector cap; optional 200d-SMA gate on the equal-weight index → cash. Decided at the close, executed next open.
- **Data sources & point-in-time limitations:** Yahoo (no delisted names, no permanent IDs). No macro.
- **Benchmark (exposure-matched) & cost assumptions:** SPY and equal-weight universe at matched exposure; plain 12-1 momentum as factor proxy. Default cost model, ×1.5/×2 stress.
- **Entry / exit families (RISK.md §4):** rank-based entry/exit at monthly rebalance; trend-gate exit to cash.
- **Selection rule for the final configuration:** highest median-path DSR over the 8-trial grid (L ∈ {126,252}, q ∈ {0.1,0.2}, gate ∈ {off,on}), subject to neighbour-median Sharpe ≥ 70% of the optimum.
- **Holdout boundary:** 2021-04-06 → 2026-12-08 (`research/holdout.yaml`).
- **Kill criteria:** DSR < 0.95, PBO > 0.25, exposure-matched excess ≤ 0, DSR at costs ×2 < 0.90, P&L concentration in one year/sector, or DD₉₉ beyond DD_max after RISK.md budget scaling.
- **Expected correlation to existing strategies:** none exist; 0.6–0.8 to the equal-weight market without the gate.

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff: 8 grid trials (+2 smoke runs, 1 crashed; 13 benchmark/robustness runs), N_eff = 1 (all ρ > 0.65).
- Selected (pre-registered rule): L=126, q=0.1, gate on. Sharpe 1.09, CAGR 16.6%, vol 15.2%, max DD 20.3% (≈30% at other rebalance days), avg 10.5 names, 49/255 months in cash, turnover 9.2×/yr, avg hold 2.3 months. CPCV paths are identical (no fitted parameters).
- Deflated SR 0.80; DSR 0.9999 (uninformative: plain EW scores 0.988); PBO 0.294 (0.10–0.38 across block counts).
- Benchmarks (exposure-matched excess CAGR): SPY +11.0%, EW universe +5.1%, plain 12-1 momentum +4.3%. Active vs EW: Sharpe 0.30 ± 0.20 (not significant). Gated EW: Sharpe 0.91.
- Factor-adjusted alpha t-stat (proxies; Ken French unreachable): 2.14, p 0.017.
- Robustness: costs ×2 SR 1.03; delay +1 SR 1.09, +2 0.93; 10/10 subsamples positive (0.92–1.08); positive in all regimes; worst leave-one-year-out SR 0.98; top-5 names 30% of P&L.
- Drawdown distribution DD₅₀ / DD₉₅ / DD₉₉ (raw): 10.5% / 21.4% / 28.4%; σ* = 12.1% (binding: drawdown capacity).
- Flags: SURVIVORSHIP_BIASED
- Report: `research/reports/S001/0d469b1.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|
| 1 | Critical | Survivorship-biased universe (TSLA, NFLX top contributors). | Disclosed; blocks holdout and promotion. Needs a PIT universe. | Accepted, blocks |
| 2 | Major | Selection not significant vs exposure-matched EW (active SR 0.30 ± 0.20). | Adopted as primary rejection reason. | Yes |
| 3 | Major | Most of the gain is the 200d gate; gated EW SR 0.91; only 1 of 4 gated configs beats it. | Recorded in report §8 and lessons. | Yes |
| 4 | Major | Rebalance-day luck: delay +2..+5 gives SR 0.93–1.01, max DD 29–31%. | Report corrected; future reports average over offsets. | Yes |
| 5 | Major | DSR vs SR=0 uninformative for long-only survivors. | Future reports add DSR of active return vs benchmark. | Yes (process) |
| 6 | Major | PBO unstable across CSCV block count; S not pre-registered. | PBO not relied on; future idea files pre-register S. | Yes (process) |
| 7 | Major | Yahoo spin-offs double-counted (DHR 2016-07-05 split + dividend → fake +39%). No P&L impact on S001. | Open data-layer fix before S002. | No (follow-up) |
| 8 | Minor | Engine fix 8062cd8 correct; NAV rebuild matches to 4e-16. | — | Yes |
| 9 | Minor | No leakage; shift-forward test missing from tests. | Follow-up. | No (follow-up) |
| 10 | Minor | A real-data smoke run that crashed (it found the engine bug) was unlogged. | Appended both smoke runs to trials.jsonl. | Yes |
| 11 | Minor | Report details: TSLA+NFLX 16% not 20%; LOSO gross; no rf; proxy alpha. | Corrected / labelled approximate. | Yes |
| 12 | Minor | DD₉₉ kill criterion mis-specified; RISK sensitivity table and Kupiec tests missing. | Recorded; add to report generator. | No (follow-up) |
| 13 | Minor | No decay (slope p = 0.51). | — | Yes |
| 14 | Minor | Costs ~10 bp/trade plausible. | — | Yes |

Critic verdict: BLOCK (agrees with rejected).

#### Holdout (one-time)
- Not run. Holdout preserved for future strategies.

#### What went well / what failed
- **Went well:** the pipeline ran end to end on real data; leakage tests and an independent NAV rebuild found nothing; the trend gate roughly halved max drawdown (≈50% → 20–30%) across all configs.
- **Failed:** the cross-sectional momentum selection added no significant return over equal weight, caught at critic stage. Root cause: thesis too weak in a 100-name large-cap universe (crowded, published factor), with survivorship bias flattering it.
- **Lesson:** judge a long-only selection rule by its active return against the exposure-matched benchmark *with the same timing overlay*, not by absolute Sharpe or DSR vs zero.

#### Next step
- Fix the spin-off double count, then test the trend gate as its own timing overlay (vs EW) or a different family on a point-in-time universe.


### S002 · Trend-timing overlay on SPY with macro confirmation

**Status:** in_development · **Family:** volatility-regime and trend filters (timing) · **Created:** 2026-12-13 · **Last updated:** 2026-12-13
**Related prior ideas:** S001 (its 200-day gate component; expected return ρ 0.7–0.85) · **Parent (if variant):** S001

#### Pre-registration (frozen before testing; commit hash: PREREG)
- **Hypothesis & economic rationale:** bear markets persist (under-reaction, vol clustering, forced de-leveraging), so a 200-day trend filter exits before the deepest drawdowns. Requiring a macro confirmation (rising unemployment or widening credit spreads) should cut whipsaws in non-recessionary sell-offs. Full text in `research/ideas/S002.md`.
- **Expected regime:** prolonged recessionary bears (2000–02, 2008–09); loses in V-shaped corrections and chop.
- **Universe, frequency & intended holding period:** SPY (no survivorship bias); secondary informational overlay on the EW `us_large_cap_static` universe (SURVIVORSHIP_BIASED). Monthly or weekly decisions; risk-on 100% SPY, risk-off 100% T-bills.
- **Signal definition & decision-time information:** risk_off = (SPY TR index < 200d SMA) AND macro_bad; macro ∈ {none, UNRATE first-release > 12m mean, BAA10Y > 252d mean (next-day lag)}. Decided at the close, executed next open.
- **Data sources & point-in-time limitations:** Yahoo (spin-off fix applied), ALFRED vintages for UNRATE, FRED market quotes for DTB3/BAA10Y with a one-business-day lag.
- **Benchmark (exposure-matched) & cost assumptions:** static blend of SPY and T-bills at the strategy's average exposure (primary); SPY buy-and-hold. Default costs, ×1.5/×2, delay +1.
- **Entry / exit families (RISK.md §4):** regime exit to cash / re-entry at decision dates.
- **Selection rule for the final configuration:** highest active-return DSR (N = S001+S002 grid trials) among the 6 grid configs (macro × {M, W}), subject to neighbour-median Sharpe ≥ 70% (neighbours include SMA 150/250).
- **Holdout boundary:** 2021-04-06 → 2026-12-08 (`research/holdout.yaml`).
- **Kill criteria:** active DSR < 0.95; absolute DSR < 0.95 or PBO > 0.25; matched excess ≤ 0; costs ×2 DSR < 0.90 or delay +1 active SR ≤ 0; one year > 50% of active log P&L or LOYO active SR not > 0 at 90%; no config stable; EW overlay active SR < 0; DD₉₉ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; 0.7–0.85 with S001's gated configs.
