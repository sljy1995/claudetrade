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
| A 200-day trend gate cuts historical max DD sharply and is robust to costs, delay, SMA length and instrument | S001 (gated DD 18–24% vs 43–50%); S002 (SPY: max DD 22–34% vs 42–46% for matched static; SMA 150–250 all similar) | Rests on 2000–02 and 2008; whipsaws in V-shaped rebounds; monthly decisions beat weekly |
| Trend timing halves historical max drawdown across many markets, not just the US | S004 (18 markets: max DD 20% vs 42% static; every single market's max DD falls, e.g. Sweden 65% → 32%) | The return cost of whipsaws eats the gain in about half the markets; benefit concentrated in 2000–09 |
| Short-horizon (28-day) trend timing on BTC/ETH beats its exposure-matched static by 28%/yr (active SR 0.83 ± 0.32), in both coins, 8 of 11 years, bull and bear years | S008 (dev 2014–24; independent rebuild ρ 0.996) | Weekly decisions, ≥ 25 h stale signal; costs 4%/yr; weak in chop (2019, 2023–24); not significant after deflation |
| Sector ETFs give a survivorship-free, cheap, liquid test bed for cross-sectional ideas | S003 (9 SPDRs from 1998, clean data, 22 bp/yr costs, results reproduce exactly) | Only 9 names: low power; GICS reclassifications in 2016/2018 |

**What has failed**

| Failure mode | Entries affected | Stage it was caught (dev / critic / holdout / paper / live) | How to avoid it next time |
|---|---|---|---|
| Selection edge not significant vs exposure-matched EW; absolute Sharpe and DSR vs 0 looked strong | S001 | critic | Always report active-return Sharpe/DSR vs the benchmark with the same overlay (e.g. gated EW) |
| Headline drawdown depends on the rebalance day | S001 | critic | Report metrics averaged over rebalance offsets 0–5 days |
| PBO flips with the CSCV block count | S001 | critic | Pre-register the block count, or use the median over S ∈ {8..20} |
| Survivorship-biased static universe | S001 | pre-registration (disclosed) | Get a point-in-time universe before relying on any result |
| Timing edge not significant vs static exposure (active SR 0.35 ± 0.19); two bear markets can't carry significance | S002 | dev | Don't expect significance from regime timing on 20 years of one index; use it in the risk layer, or test across many markets/assets |
| Macro confirmation (unemployment) misses exogenous shocks | S002 (COVID 2020: −34%) | dev | Pair slow macro filters with a fast price/vol trigger |
| Absolute Sharpe inflated by cash interest when the engine accrues T-bills | S002 | critic | Measure Sharpe and DSR in excess of cash |
| DD₉₉ ≤ DD_max kill criterion is inconsistent with α = 10% | S001, S002 | critic | Use DD₉₀ at σ* ≤ DD_max |
| Long-only low-risk tilt = bond-proxy bet: alpha insignificant (active SR 0.23 ± 0.21), a third explained by rate exposure, earned in calm falling-rate years, negative in bear markets (opposite of the BAB story) | S003 | dev | Always add a rate factor for defensive/low-vol ideas; pre-register the expected regime and check it |
| Dynamic rank adds little over its own average weights held static | S003 (active SR 0.12 vs static average weights) | dev | Report the static-average-weight benchmark for every rank-based allocation |
| Full-sample OLS beta in the active benchmark flatters the strategy (PIT trailing beta: 0.14 vs 0.23) | S003 | critic | Report point-in-time beta active return alongside |
| DSR N convention ambiguous: raw grid count vs N_eff (total-return N_eff collapses to 2 for all long-only trials) | S003 (abs DSR 0.70 at N = 18, 0.96 at N_eff = 2) | critic | Owner decided 2026-12-15: N_eff clustered on active returns (RESEARCH.md §3) |
| Code committed minutes after pre-registration can't prove the order | S002, S003, S004 | critic | Built 2026-12-19: `tests/test_preregistration.py` (registry `prereg_commit` + `code`); also push the pre-registration to GitHub before writing code |
| Breadth across 18 markets didn't rescue trend timing: bears are mostly global, country-specific ones (euro 2011–12) were choppy; active SR 0.47 in 2000–09, −0.31 in 2010–21 | S004 | dev | Three timing tests (S001 gate, S002, S004) agree: real drawdown benefit, no significant alpha. Stop searching timing overlays for alpha |
| Cross-country momentum is absent in 18 developed/EM country ETFs 2000–21: long-short t 0.17, winners and losers both ≈ EW; costs (92 bp/yr) make it negative | S005 | dev | Don't retry country/index momentum on this universe; stock-level momentum needs a PIT universe |
| Macro-sensitivity sector rotation adds nothing: no config beats EW, alpha beyond a sector-momentum proxy t −0.21, rank IC −0.01; loses most at macro turning points (2000–02, 2008–09) | S006 | dev | Sector-level macro timing on 9 ETFs has no detectable edge; don't spend more trials here without new data (e.g. surprise indices) |
| Sector momentum on 9 SPDRs earns nothing over EW (26-week top 4, active SR −0.00) | S006 (proxy) | dev | Industry momentum, if it exists, needs a finer industry cross-section than 9 sectors |
| N_eff benchmark mapping lives ad hoc in each runner; a new runner can silently drop earlier strategies | S006 (critic) | critic | Move strategy→benchmark mapping into one place (registry) and fail loudly on unmapped grid trials, before S007 |
| CPCV groups start flat, so ~94 days sit in cash at group starts; distorts absolute Sharpe/DD (CAGR 6.4% vs 5.8% continuous), not active metrics | S001–S005 (framework) | critic (S005) | Fix `cpcv_run.py` (warm-start rule-based groups or report absolute metrics from a continuous run) before a decision rests on absolute metrics |
| Exposure-matched benchmarks penalise vol-timing strategies (S004 beta 0.36 vs exposure 0.63); concentration and breadth kills became benchmark-dependent | S004 (also affects S001/S002) | critic | Pre-register a beta-matched secondary benchmark for timing ideas and say which kills use which |

| Two-coin, ten-year crypto trend test is under-powered: active SR 0.83 gives active DSR 0.72 at N_eff 14 (0.935 even at N 4); PBO 0.60; 404 bp/yr costs | S008 | dev | Add breadth (more coins) and cut turnover (no-trade band, futures) before re-testing; add a day-level P&L concentration test (20 best days = 73%) |
| Kill "DD₉₀ at σ* ≤ 15%" is degenerate: σ_DD is solved so DD₉₀ ≈ DD_max | S008 (critic) | critic | Replace in future pre-registrations (DD₉₉ at σ*, or a σ* floor) |

**Scorecard by family:** ideas tried, how many reached paper or live, and the most common reason for rejection.

| Family | Tried | Paper | Live | Most common rejection reason |
|---|---|---|---|---|
| momentum | 2 | 0 | 0 | No significant excess over equal weight (S001, S005) |
| trend / regime timing | 3 | 0 | 0 | No significant excess over exposure-matched static after deflation (S002, S004; S008 crypto came closest, active DSR 0.72) |
| low-vol / betting-against-beta | 1 | 0 | 0 | Alpha insignificant and rate-driven (S003) |
| macro-regime sector rotation | 1 | 0 | 0 | No edge over EW or over sector momentum (S006) |

**Open questions:** hypotheses the evidence suggests but that haven't been tested yet.

- Answered by S002: the trend gate alone is not a significant alpha source on SPY. Could it condition the RISK.md budget (lower σ* when risk-off) instead? That touches risk rules and needs the owner.
- Does momentum selection work in a broader, point-in-time universe (mid caps, delisted names), where the factor is less crowded? Still blocked on a PIT universe source.
- Families not yet tried and likely uncorrelated with equity beta: quality/profitability (needs PIT fundamentals), short-term reversal with liquidity conditioning, sector rotation on macro sensitivities. Low-vol/BAB tried long-only on sectors (S003, rejected); a within-sector or market-neutral version needs a PIT stock universe or shorting (RISK.md §9 says long-only).
- Could the trend signal's drawdown benefit be used in the risk layer instead (owner declined a RISK.md budget brake on 2026-12-15, so not pursued)?
- Five long-only ideas have now failed on *active* return. On free, survivorship-free ETF data the momentum, low-risk and trend families are now rejected. Macro-sensitivity sector rotation has now been tried too (S006, rejected); what remains on ETFs is short-term reversal, a weak prior. The stronger families (quality/profitability, PEAD/earnings revisions, single-stock reversal) need point-in-time stock data (fundamentals, earnings dates, delisted names). That is the binding constraint, and it needs the owner's decision on a paid PIT source (Norgate, Sharadar or similar). Long-only, single-asset-class designs on ~20 years of data may simply lack the power to show a small edge; broader cross-sections (country ETFs since 1996, more assets) would add independent bets.
- Crypto sleeve (owner decision 2026-12-27): S008 shows short-horizon trend works far better on BTC/ETH than on equity indices, but needs more breadth and lower costs to reach significance. Untested crypto families: futures basis/carry (needs term-structure data; Binance is geoblocked here), funding-rate signals, crypto→equity lead-lag (COIN, MSTR, miners). Cross-venue premium signals can't use the crypto holdout (it was seen while scoping).
- Data: spin-off double count fixed (94c487b). Remaining: TMUS 2013-05-01 fake −30% (missing cash distribution).

## Index

| ID | Name | Family | Status | Deflated SR | DSR | PBO | Marginal ΔSR to portfolio | Last update |
|---|---|---|---|---|---|---|---|---|
| S001 | Risk-adjusted momentum with trend gate | momentum | rejected | 0.80 | 0.9999* | 0.29 | n/a | 2026-12-09 |
| S002 | Trend-timing overlay on SPY with macro confirmation | trend/regime timing | rejected | 0.41 | 0.55† | 0.28 | n/a | 2026-12-13 |
| S003 | Low-risk sector allocation (BAB across sector ETFs) | low-vol / BAB | rejected | 0.12 | 0.24‡ | 0.59‡ | n/a | 2026-12-15 |
| S004 | Trend timing across 18 country equity markets | trend/regime timing | rejected | 0.20 | 0.24§ | 0.57§ | n/a | 2026-12-15 |
| S005 | Cross-country momentum across 18 equity markets | momentum | rejected | 0.03 | 0.08¶ | 0.25¶ | n/a | 2026-12-19 |
| S006 | Macro-sensitivity sector rotation | macro-regime sector rotation | rejected | 0.09 | 0.04¶ | 0.46¶ | n/a | 2026-12-19 |
| S007 | Short-term reversal across 26 sector and country ETFs | short-term reversal | paused | — | — | — | — | 2026-12-27 |
| S008 | Short-horizon trend timing in bitcoin and ether (crypto sleeve) | trend/regime timing | rejected | 0.73 | 0.72§ | 0.60§ | n/a | 2026-12-27 |

*DSR vs SR=0; active-return DSR vs EW is 0.52. †Active-return DSR vs exposure-matched SPY + T-bills; absolute DSR in excess of cash 0.926. ‡Active return (CAPM alpha vs EW sectors); deflated SR and absolute DSR (0.70) in excess of cash, N = 18. §Active vs exposure-matched static, N = N_eff 7 on active returns (owner rule); 0.36–0.65 under vol- or beta-matched benchmarks. ¶Active vs EW (S005: 18 markets, N_eff 9; S006: 9 sectors, N_eff 11); every config's active SR ≤ 0, so PBO is uninformative. S008 (§): active vs exposure-matched static BTC/ETH + T-bills, N_eff 14 on weekly active residuals (crypto calendar); deflated SR and absolute DSR (0.99) in excess of cash.

**Running trial count:** S001 10 (8 grid + 2 smoke, 1 crashed); S002 6 grid + 4 robustness (+3 benchmark/overlay runs); S003 4 grid + 33 robustness (2 invalid from a lookback bug, re-run) + benchmark runs. S004 4 grid + 46 robustness + 38 benchmark runs. Grid trials across S001–S004: 22; **N_eff on active returns 7** (the DSR N from S004 on, RESEARCH.md §3). S005 4 grid + 38 robustness + 19 benchmark runs; grid trials S001–S005: 26, N_eff 9. S006 4 grid + 33 robustness + 11 benchmark runs; grid trials S001–S006: 30, **N_eff 11**. S008 4 grid + 26 robustness (13 configs, logged twice: a report run before a report-only fix, then the final run) + 9 benchmark runs; grid trials S001–S006 + S008: 34, **N_eff 14** (weekly residuals; 15 on the daily intersection). S007 IDs are reserved by a paused equity thread.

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

**Status:** rejected · **Family:** volatility-regime and trend filters (timing) · **Created:** 2026-12-13 · **Last updated:** 2026-12-13
**Related prior ideas:** S001 (its 200-day gate component; expected return ρ 0.7–0.85) · **Parent (if variant):** S001

#### Pre-registration (frozen before testing; commit hash: 38151f4)
- **Hypothesis & economic rationale:** bear markets persist (under-reaction, vol clustering, forced de-leveraging), so a 200-day trend filter exits before the deepest drawdowns. Requiring a macro confirmation (rising unemployment or widening credit spreads) should cut whipsaws in non-recessionary sell-offs. Full text in `research/ideas/S002.md`.
- **Expected regime:** prolonged recessionary bears (2000–02, 2008–09); loses in V-shaped corrections and chop.
- **Universe, frequency & intended holding period:** SPY (no survivorship bias); secondary informational overlay on the EW `us_large_cap_static` universe (SURVIVORSHIP_BIASED). Monthly or weekly decisions; risk-on 100% SPY, risk-off 100% T-bills.
- **Signal definition & decision-time information:** risk_off = (SPY TR index < 200d SMA) AND macro_bad; macro ∈ {none, UNRATE first-release > 12m mean, BAA10Y > 252d mean (next-day lag)}. Decided at the close, executed next open.
- **Data sources & point-in-time limitations:** Yahoo (spin-off fix applied), ALFRED vintages for UNRATE (latest vintage known at t), FRED market quotes for DTB3/BAA10Y with a one-business-day lag.
- **Benchmark (exposure-matched) & cost assumptions:** static blend of SPY and T-bills at the strategy's average exposure (primary); SPY buy-and-hold. Default costs, ×1.5/×2, delay +1.
- **Entry / exit families (RISK.md §4):** regime exit to cash / re-entry at decision dates.
- **Selection rule for the final configuration:** highest active-return DSR (N = S001+S002 grid trials) among the 6 grid configs (macro × {M, W}), subject to neighbour-median Sharpe ≥ 70% (neighbours include SMA 150/250).
- **Holdout boundary:** 2021-04-06 → 2026-12-08 (`research/holdout.yaml`).
- **Kill criteria:** active DSR < 0.95; absolute DSR < 0.95 or PBO > 0.25; matched excess ≤ 0; costs ×2 DSR < 0.90 or delay +1 active SR ≤ 0; one year > 50% of active log P&L or LOYO active SR not > 0 at 90%; no config stable; EW overlay active SR < 0; DD₉₉ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; 0.7–0.85 with S001's gated configs.

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff: 6 grid + 7 robustness/benchmark runs; N_eff 1 within S002, 2 across S001+S002. DSR uses N = 14 (S001+S002 grid trials).
- Selected (pre-registered rule): macro = unrate, monthly. Sharpe 0.76 total / **0.65 in excess of cash**, CAGR 10.7%, vol 14.9%, max DD 33.7% (COVID 2020; the unemployment filter didn't fire). Avg exposure 83%, 17 switches in 21 years, turnover 0.8×/yr.
- Exposure-matched static (83% SPY + T-bills): Sharpe 0.46, max DD 46%. SPY: 0.44, max DD 54%. Matched excess CAGR +4.4%/yr.
- **Active vs static: Sharpe 0.35 ± 0.19, DSR 0.55** (0.88 at N_eff = 2; PSR 0.944 uncorrected). Absolute DSR 0.969 total / 0.926 excess of cash. PBO 0.284 at S = 16 (0.21–0.32 over S; active-series PBO 0.05).
- Robustness: costs ×2 SR 0.75; delay +1 0.74; SMA 150/250 0.76/0.71; EW-universe overlay active SR 0.25 (same sign). Weekly decisions worse than monthly in every macro setting.
- Concentration: 2008 = 35% of active log P&L; 2001+2002+2008 = 61%; LOYO worst z = 1.45; dropping 2002 and 2008 together z = 1.19.
- Drawdown: σ* = 11.7%; at σ* DD₉₅ 19.9%, DD₉₉ 27.4% (kill 8 as written fails, but that criterion is mis-specified). Bootstrap DD at matched vol only 6% below static; historical max DD 27% below static.
- Flags: none for SPY; EW overlay SURVIVORSHIP_BIASED.
- Report: `research/reports/S002/fd581bf.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|
| 1 | Major | Sharpe/DSR include T-bill interest; in excess of cash Sharpe 0.65, absolute DSR 0.926 (fails). | Accepted; report addendum, decision cites it. Follow-up: make excess-of-cash the metrics convention. | Yes (S002); follow-up for code |
| 2 | Minor | PBO failure is S-sensitive and on absolute, not active, ranks (active PBO 0.05). | Rejection rests on kill 1 and the excess-of-cash DSR, not on PBO. | Yes |
| 3 | Minor | Kill 1 holds for every N (0.47–0.94) and for vol-matched static; only a beta-matched benchmark passes, which mechanically credits timing. | Agreed; average-exposure match kept. | Yes |
| 4 | Minor | Exposure matching and static cash leg checked and consistent. | — | Yes |
| 5 | Minor | No leakage: 0 mismatches over 255 truncated decisions; UNRATE lag 32–52 days. | Truncation test added to tests. | Yes |
| 6 | Minor | "First release" wording vs latest-known vintage; PREREG placeholder. | Fixed. | Yes |
| 7 | Minor | Code was written before the pre-registration commit; unlogged exploration can't be ruled out. | No exploratory runs were made; extra trials could only strengthen a rejection. Next time commit the pre-registration before writing code. | Yes (process) |
| 8 | Minor | DD₉₉ kill criterion carried over despite S001 finding 12; set aside post hoc. | Recorded; S003 will use DD₉₀ at σ* ≤ DD_max, consistent with α = 10%. | Yes (process) |
| 9 | Minor | Spin-off fix correct; edge cases near clean ratios or real >10% specials on split days. | Recorded. | Yes |
| 10 | Minor | Concentration: 61% from three bear years; no decay trend (p = 0.98). | Disclosed; supports rejection. | Yes |

Critic verdict: PASS for the rejection (no leakage; kill 1 robust).

#### Holdout (one-time)
- Not run. Holdout preserved.

#### What went well / what failed
- **Went well:** the timing rule is robust to costs, delay, SMA length and instrument (SPY and EW agree); no leakage; macro data are point in time; monthly beats weekly consistently.
- **Failed:** the timing edge over static exposure isn't significant (active SR 0.35 ± 0.19), caught at development. Root cause: thesis right in direction but the evidence is two recessionary bear markets in 21 years, which can't support significance, and the published edge is small. The unemployment confirmation missed the exogenous COVID crash.
- **Lesson:** judge a timing overlay against a static blend at the same average exposure, with Sharpe in excess of cash. Its drawdown benefit is real but rests on a handful of episodes, so treat it as a risk-layer tool (RISK.md budget conditioning), not an alpha source.

#### Next step
- None for S002 (rejected). Candidate use: a drawdown-conditioning input to the RISK.md budget layer, which needs the owner's view since it touches risk rules.

### S003 · Low-risk sector allocation (betting against beta across sector ETFs)

**Status:** rejected · **Family:** low-volatility / betting-against-beta · **Created:** 2026-12-15 · **Last updated:** 2026-12-15
**Related prior ideas:** S002 (shared market beta only; measured total ρ 0.71, active ρ 0.10; max |ρ| with any S001/S002 grid trial 0.84, so trials are counted in the combined N) · **Parent (if variant):** none

#### Pre-registration (frozen before testing; commit hash: c2a8ec1)
- **Hypothesis & economic rationale:** leverage-constrained and benchmarked investors overpay for high-beta assets, so low-beta sectors earn more than CAPM implies (Black 1972; Frazzini & Pedersen 2014; Asness, Frazzini & Pedersen 2014 across industries). Full text in `research/ideas/S003.md`.
- **Expected regime:** bear markets, high vol and steady markets; lags in beta-led rallies and fast rate rises.
- **Universe, frequency & intended holding period:** the nine original Select Sector SPDRs (no survivorship bias); monthly decisions; fully invested, long-only; holds one to many months.
- **Signal definition & decision-time information:** rank by 252-day vol or shrunk FP beta vs SPY (ρ from 3-day returns over 756 days); hold the k lowest equally. Decided at the close, executed next open.
- **Data sources & point-in-time limitations:** Yahoo `yahoo_sector_etfs` (bars 71f0b3d9, actions 67d5a5bb); FRED DTB3/DGS10 market quotes.
- **Benchmark (exposure-matched) & cost assumptions:** beta-matched blend of EW sectors + T-bills (active = CAPM alpha vs EW sectors); SPY, vol-matched and static-average-weight blends reported. Default costs, ×1.5/×2, delay +1, offsets 0–5.
- **Entry / exit families (RISK.md §4):** rank-based entry/exit at monthly rebalance.
- **Selection rule for the final configuration:** highest active DSR (N = S001+S002+S003 grid trials) among measure ∈ {beta, vol} × k ∈ {3, 4}, subject to neighbour-median active Sharpe ≥ 70%.
- **Holdout boundary:** 2021-04-06 → 2026-12-08 (`research/holdout.yaml`).
- **Kill criteria:** active DSR < 0.95; absolute DSR (excess of cash) < 0.95 or active PBO > 0.25 (S = 16); beta-matched excess ≤ 0; costs ×2 active DSR < 0.90, delay +1 or offset-mean active SR ≤ 0; one year > 50% of active P&L, LOYO z < 1.28 or any leave-one-sector-out active SR ≤ 0; no stable config; rate-adjusted alpha t < 1.65; DD₉₀ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; total-return ρ with S002 ≈ 0.85–0.9, active ρ ≈ 0.

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff: 4 grid + 33 robustness (incl. 2 invalid, re-run) + benchmarks. N_eff 1 (total) / 2 (active) within S003. DSR uses N = 18 (S001+S002+S003 grid).
- Selected (pre-registered rule): measure = vol, k = 3 (vol/k=4 had the top active DSR, 0.40, but stability 0.68 < 0.70). CAGR 7.9%, vol 15.2%, Sharpe 0.48 in excess of cash (EW sectors 0.42, SPY 0.36), max DD 40.5%, β vs EW 0.72. Holds XLP 97% of months, XLV 68%, XLU 65%; median spell 5.5 months; turnover 1.6×/yr, costs 22 bp/yr.
- Beta-matched excess CAGR +1.4%/yr; **active SR 0.23 ± 0.21, active DSR 0.24**; absolute DSR (xs cash) 0.70; deflated SR 0.12. Active PBO 0.59 at S = 16 (0.55–0.69 over S).
- Alpha t (Newey–West): vs EW 1.08; **vs EW + 10y Treasury 0.73** (bond loading t 4.6); vs SPY 1.63; SPY + bond 1.39. MinTRL for the active edge ≈ 52 years.
- Robustness: costs ×2 active SR 0.18; delay +1 0.22; offsets 0–5 0.16–0.27 (mean 0.23); neighbours 0.17–0.33; leave-one-sector-out 0.17–0.34 (all > 0). Active SR vs its own average weights held static 0.12.
- Regimes: active +2.5%/yr in low vol, 0 in high vol, −2.0%/yr when the market is down 12m, −4.8%/yr in 2000–02, +4.3%/yr in 2015–21. Top year 2020 = 43% of active P&L; LOYO min z 0.71 (fails 1.28).
- Drawdown DD₅₀/DD₉₀/DD₉₅/DD₉₉ (raw): 11.6% / 23.8% / 28.4% / 34.5% (EW at matched vol nearly identical). σ* = 3.1% (binding: Kelly on the weak edge); DD₉₀ at σ* 5.2%.
- Flags: none (no survivorship bias).
- Report: `research/reports/S003/b61d21a.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|
| 1 | Major | DSR N convention: N = 18 raw vs N_eff = 2 (total returns) flips the absolute-DSR half of kill 2 (0.70 → 0.96). Total-return N_eff collapses for long-only trials. | Rejection rests on kill 1, PBO, LOYO and kill 7, which hold at any N. Owner decided 2026-12-15: N_eff on active returns from S004 (RESEARCH.md §3). | Yes |
| 2 | Major | Code committed ~3 min after the pre-registration; the order can't be proven from git. | The tree at c2a8ec1 has no S003 code, and the code was written after that commit; no S003 run is logged before 02:09:27. Unlogged exploration could only bias toward a pass. Process fix proposed (commit-order check). | Needs owner acceptance (process) |
| 3 | Minor | Full-sample OLS beta flatters the active return; PIT trailing beta gives active SR 0.14. | Recorded; rejection is conservative. | Yes |
| 4 | Minor | SPY benchmark (most favourable) and vol/k=4 still fail kills 1, 5, 7 and PBO. | Recorded: rejection robust to benchmark, N and config. | Yes |
| 5 | Minor | "Kills 1, 2, 4, 5, 7" overstates independence; costs aren't binding. | Report decision reworded to the binding failures. | Yes |
| 6 | Minor | Lookback fix correct; invalid trials' parquet overwritten (trial_id has no commit); no all-cash sanity flag. | Follow-up: add commit to returns path and an exposure sanity check. | No (follow-up) |
| 7 | Minor | No leakage: truncation and future-corruption tests 0 mismatches; stored series reproduce exactly. | — | Yes |
| 8 | Minor | Data clean over development; small dividend gaps (XLK 2000–01, XLV 2000). | Immaterial (few bp/yr). | Yes |
| 9 | Minor | Pre-registration data check looked at holdout-period corporate actions (data only, no returns). | Window not burned; future data checks limited to development. | Yes (process) |
| 10 | Minor | CPCV restarts leave ~2% of days in cash for both strategy and benchmark; fair. | — | Yes |
| 11 | Minor | STRATEGIES.md hash placeholder; SPY beta-matched blend only as a regression; FF5 and Kupiec missing (disclosed). | Hash filled in. | Yes |
| 12 | Minor | No decay (slope p = 0.89); rolling active SR rises with the falling-rate era, supporting the bond-proxy reading. | — | Yes |

Critic verdict: PASS for the rejection.

#### Holdout (one-time)
- Not run. Holdout preserved.

#### What went well / what failed
- **Went well:** a survivorship-free universe; clean, reproducible data; no leakage; robust to costs, delay, rebalance day, parameters and removing any one sector.
- **Failed:** the alpha over a beta-matched benchmark is small and insignificant (active SR 0.23 ± 0.21, DSR 0.24), about a third of it is rate exposure, and it shows up in calm falling-rate markets rather than in bear markets as the hypothesis predicted. Caught at development. Root cause: thesis too weak in this form. Long-only sector tilts capture a fraction of BAB, and the "low-risk" sectors are bond proxies.
- **Lesson:** for defensive / low-risk ideas, control for rate exposure and check the pre-registered regime; a low-vol tilt that lowers drawdown only by lowering vol is not alpha.

#### Next step
- None for S003 (rejected). DSR N convention fixed by the owner for S004 onward.


### S004 · Trend timing across 18 country equity markets

**Status:** rejected · **Family:** trend / regime timing · **Created:** 2026-12-15 · **Last updated:** 2026-12-15
**Related prior ideas:** S002 (parent; same family), S001 (200-day gate) · **Parent (if variant):** S002

#### Pre-registration (frozen before testing; commit hash: 1d8f62c)
- **Hypothesis & economic rationale:** time-series momentum in national equity markets (Moskowitz, Ooi & Pedersen 2012; Hurst, Ooi & Pedersen 2017). Long-only: in each market when its trend is up, T-bills when down. Breadth across 18 markets supplies the independent bear-market episodes that S002 lacked. Full text in `research/ideas/S004.md`.
- **Expected regime:** prolonged national or global bears; loses in V-shaped rebounds and chop.
- **Universe, frequency & intended holding period:** the 17 original iShares country ETFs (1996) + SPY, fixed set, no survivorship bias; monthly decisions; holds months to years per market.
- **Signal definition & decision-time information:** sma (TR index > 200d SMA) or tsmom (252d return > T-bills); slots equal or inverse-vol; risk-off slots in cash. Decided at the close, executed next open.
- **Data sources & point-in-time limitations:** Yahoo `yahoo_country_etfs` (bars f3ae8866, actions 4dc65c81); early-year illiquidity simulated by the participation cap; DTB3 from `fred_market@e55307e9`.
- **Benchmark (exposure-matched) & cost assumptions:** same weighting fully invested, blended with T-bills at the strategy's average exposure. Default costs, ×1.5/×2, delay +1, offsets 0–5.
- **Entry / exit families (RISK.md §4):** per-market regime exit to cash / re-entry at monthly decisions.
- **Selection rule for the final configuration:** highest active DSR among signal ∈ {sma, tsmom} × weighting ∈ {equal, invvol}, subject to neighbour-median active Sharpe ≥ 70%.
- **Holdout boundary:** 2021-04-06 → 2026-12-08 (`research/holdout.yaml`).
- **Kill criteria:** active DSR < 0.95 (N = N_eff on active returns); absolute DSR xs cash < 0.95 or active PBO > 0.25; matched excess ≤ 0; costs ×2 active DSR < 0.90, delay +1 or offset-mean active SR ≤ 0; one year > 50% of active P&L or LOYO z < 1.28; fewer than 12/18 markets with positive active SR, or any leave-one-market-out active SR ≤ 0; no stable config; DD₉₀ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; total ρ with S002 ≈ 0.7–0.8, active ρ 0.4–0.6.

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff: 4 grid + 46 robustness + 38 benchmark runs. DSR N = N_eff 7 (active-return clustering of all 22 grid trials S001–S004, owner rule).
- Selected (pre-registered rule): signal = sma, weighting = invvol (stability 0.80). CAGR 6.3%, vol 10.8%, Sharpe 0.48 xs cash (static blend 0.31), max DD 19.9% (static 42.0%), average exposure 63%, realised beta 0.36. Turnover 1.8×/yr, costs 30 bp/yr, 374 partial fills (early illiquidity).
- Matched excess CAGR +1.4%/yr; **active SR 0.12 ± 0.20, active DSR 0.24**; absolute DSR xs cash 0.81; active PBO 0.57 (0.33–0.59 over S). Under other benchmarks (critic): vol-matched SR 0.20 (DSR 0.36), beta-matched 0.36 (DSR 0.65, NW t 1.74).
- Robustness: costs ×2 active SR 0.09; delay +1 0.15; offsets 0.04–0.15 (mean 0.09); leave-one-market-out 0.10–0.13 (all > 0); SMA 150/250 0.17/0.09.
- Breadth: 10/18 markets positive alone (14/18 beta-matched); max DD falls in every market.
- Time: 2008 = 112% of active P&L; LOYO min z 0.14; active SR 0.47 (2000–09) vs −0.31 (2010–21).
- Drawdown DD₅₀/DD₉₀/DD₉₅/DD₉₉: 8.7 / 14.8 / 17.0 / 22.2% vs static at matched vol 8.8 / 16.9 / 20.9 / 27.5%. σ* 9.3% (Kelly binding); DD₉₀ at σ* 12.8%.
- Flags: none.
- Report: `research/reports/S004/a3f2b2a.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|
| 1 | Major | Kills 5 and 6 fail only under exposure-matching; realised beta 0.36 vs exposure 0.63. Beta-matched: SR 0.36, top year 34%, LOYO z 1.27, 14/18 markets. | Report §5/§9 reworded: rejection rests on DSR (0.24–0.65 under every benchmark) and PBO. Lesson added; future timing ideas pre-register a beta-matched secondary benchmark. | Yes; benchmark convention for timing needs owner view |
| 2 | Major | Code committed 2 min after the pre-registration; order unverifiable (repeat of S003 #2); proposed check not built. | Code was written after the commit; no S004 trial predates it; pre-registered files unchanged. Could only bias toward a pass. Check to be built before S005. | Needs owner acceptance (process) |
| 3 | Minor | N_eff uses CAPM residuals, while RESEARCH.md §3 says "minus exposure-matched benchmark". N_eff 3–7 across thresholds; PSR 0.71 even at N = 1. | Recorded; doesn't affect the decision. Wording to align in RESEARCH.md. | Yes |
| 4 | Minor | No leakage: 144 real-data truncation/corruption checks, 0 mismatches; T-bill hurdle PIT-correct. | — | Yes |
| 5 | Minor | Partial fills don't distort (at $10k NAV active SR 0.09 vs 0.08). | — | Yes |
| 6 | Minor | Data clean; one bad EWK open (2001-11-19), stale early prices in EWK/EWO, small dividend gaps. | Follow-up: bad-open filter and stale-price flag. | No (follow-up) |
| 7 | Minor | Decay: yearly active SR slope −0.05/yr, t −1.40. | Disclosed. | Yes |
| 8 | Minor | FF5 + HLZ and Kupiec missing (disclosed); PBO low-power with 4 configs but fails at every S. | Carried follow-ups. | No (follow-up) |
| 9 | Minor | Trial log complete; selection and kill values match. | — | Yes |

Critic verdict: REVISE (wording only), REJECT confirmed.

#### Holdout (one-time)
- Not run. Holdout preserved.

#### What went well / what failed
- **Went well:** no survivorship bias, no leakage, complete trial log; the drawdown benefit of trend timing generalises to all 18 markets.
- **Failed:** active return over static exposure is small and insignificant under every benchmark (DSR ≤ 0.65), and negative in 2010–21. Caught at development. Root cause: national bear markets are mostly global, so 18 markets gave little independent evidence; country-specific episodes were choppy and whipsawed.
- **Lesson:** trend timing is a drawdown tool, not an alpha source, in all three tests so far; stop spending trials on timing overlays for alpha.

#### Next step
- None for S004 (rejected).


### S005 · Cross-country momentum across 18 equity markets

**Status:** rejected · **Family:** momentum (cross-sectional, country level) · **Created:** 2026-12-19 · **Last updated:** 2026-12-19
**Related prior ideas:** S001 (stock momentum, rejected), S004 (same universe, timing) · **Parent (if variant):** none (max active ρ with any earlier grid trial 0.36)

#### Pre-registration (frozen before testing; commit hash: e881232, pushed to GitHub 01:37:34Z before code)
- **Hypothesis & economic rationale:** national indices with high 6–12 month returns keep outperforming (Richards 1997; Chan, Hameed & Tong 2000; Asness, Moskowitz & Pedersen 2013): slow cross-border flows, home bias, slow country allocation decisions. Full text in `research/ideas/S005.md`.
- **Expected regime:** trending, dispersed global markets; fails at sharp reversals (2009) and low dispersion.
- **Universe, frequency & intended holding period:** the S004 universe (17 original iShares country ETFs + SPY, survivorship-free); monthly; fully invested; holds 2–6 months.
- **Signal definition & decision-time information:** total return t−L → t−21; hold top n equally. Decided at the close, executed next open.
- **Data sources & point-in-time limitations:** `yahoo_country_etfs` (bars f3ae8866, actions 4dc65c81); early illiquidity in EWK/EWO; no FX hedge.
- **Benchmark (exposure-matched) & cost assumptions:** EW all 18 markets, fully invested (primary); PIT trailing-beta and full-sample-beta CAPM residuals (secondary). Default costs, ×1.5/×2, delay +1, offsets 0–5.
- **Entry / exit families (RISK.md §4):** rank-based entry/exit at monthly rebalance.
- **Selection rule for the final configuration:** highest active DSR among L ∈ {126, 252} × n ∈ {4, 6}, subject to neighbour-median active Sharpe ≥ 70%.
- **Holdout boundary:** 2021-04-06 → 2026-12-08 (`research/holdout.yaml`).
- **Kill criteria:** active DSR < 0.95 (N = N_eff on active returns); absolute DSR xs cash < 0.95 or active PBO > 0.25; excess CAGR vs EW ≤ 0; costs ×2 active DSR < 0.90, delay +1 or offset-mean active SR ≤ 0; one year > 50% or LOYO z < 1.28; any leave-one-market-out active SR ≤ 0; PIT-beta residual SR ≤ 0; no stable config; DD₉₀ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; total ρ with S004 0.7–0.8, active ρ 0.2–0.4.

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff: 4 grid + 38 robustness + 19 benchmark runs; DSR N = N_eff 9 (26 grid trials S001–S005).
- All four grid configs have active SR ≤ 0 vs EW (−0.31 to −0.00, SE ≈ 0.20); all 12 neighbour runs negative too. No stable config (kill 8); fallback to the top active DSR: 12-1, top 4.
- Selected: CAGR 6.3% vs EW 6.1%, Sharpe xs cash 0.33 vs 0.32, max DD 61.5% vs 60.9%. **Active SR −0.00 ± 0.20, active DSR 0.08**; absolute DSR xs cash 0.56; active PBO 0.248.
- Factor proxy: long-short top 4 − bottom 4 +0.4%/yr, t 0.17 (254 months), reproduced independently by the critic. Gross of costs the active return is +0.6%/yr (SR 0.08); turnover 4.8×/yr and costs 92 bp/yr make it slightly negative.
- Robustness: costs ×2 −0.13; delay +1 −0.09; offsets mean −0.08; leave-one-market-out −0.08 to +0.04; LOYO min z −0.39. Beta 0.88; beta-adjusted alpha 0.7%/yr (t 0.53); PIT-beta residual SR 0.21.
- Drawdown DD₅₀/DD₉₀/DD₉₅/DD₉₉ 16.0 / 30.6 / 36.3 / 47.0%; σ* ≈ 0 (Kelly on a zero edge).
- Flags: none.
- Report: `research/reports/S005/2be0a95.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|
| 1 | Major | The new pre-registration test proves commit order and trial times, not that code was written after the push (code committed 2 min after the 01:37:34Z push); test only checked the idea file's first add; `code` list missed tests. | Test now also checks the idea file is unchanged up to the first trial's commit, and `code` includes the test files. Writing time can't be proven from git; for a reject this can only bias toward a pass. | Needs owner acceptance (process) |
| 2 | Major | Macro-sensitivity sector rotation adds nothing: no config beats EW, alpha beyond a sector-momentum proxy t −0.21, rank IC −0.01; loses most at macro turning points (2000–02, 2008–09) | S006 | dev | Sector-level macro timing on 9 ETFs has no detectable edge; don't spend more trials here without new data (e.g. surprise indices) |
| Sector momentum on 9 SPDRs earns nothing over EW (26-week top 4, active SR −0.00) | S006 (proxy) | dev | Industry momentum, if it exists, needs a finer industry cross-section than 9 sectors |
| N_eff benchmark mapping lives ad hoc in each runner; a new runner can silently drop earlier strategies | S006 (critic) | critic | Move strategy→benchmark mapping into one place (registry) and fail loudly on unmapped grid trials, before S007 |
| CPCV groups start flat (~94 days in cash at 9 boundaries); distorts absolute metrics (CAGR 6.4% vs 5.8% continuous), barely active ones (−0.005 vs −0.026). Framework-wide. | Recorded in lessons; fix `cpcv_run.py` before a decision rests on absolute metrics. No decision in S001–S005 flips (all rest on active metrics). | No (follow-up) |
| 3 | Minor | No leakage; skip-month window correct; docstring wording loose. | Docstring fixed. | Yes |
| 4 | Minor | Null is not a bug: independent spread reproduction exact; sort direction right; holdings turn over 20–36% a month. | — | Yes |
| 5 | Minor | Costs turn a +0.6%/yr gross edge (SR 0.08) negative; cost level plausible. | Gross result added to the entry. | Yes |
| 6 | Minor | Report misworded the beta-adjusted residual. | Reworded: small insignificant alpha (t 0.53). | Yes |
| 7 | Minor | N_eff construction sound (26 trials, full sample); at N = 1 best PSR 0.49. | — | Yes |
| 8 | Minor | Neighbour set skipped n = 5; fallback rule not pre-registered. | Neither changes kill 8; future pre-registrations list neighbours explicitly. | Yes (process) |
| 9 | Minor | Not driven by the 2009 crash (ex-2008–09 active SR 0.08). | — | Yes |

Critic verdict: REVISE (process/framework); REJECT upheld.

#### Holdout (one-time)
- Not run. Holdout preserved.

#### What went well / what failed
- **Went well:** the pre-registration was pushed before code; the null was reproduced independently; no leakage; universe survivorship-free.
- **Failed:** no country momentum at all in 2000–21 for these 18 markets (long-short t 0.17), caught at development. Root cause: thesis wrong for this universe and period (consistent with post-2000 weakness of index momentum in the literature), and high turnover in thin early-year ETFs.
- **Lesson:** free ETF data has now been used up for the momentum, low-risk and trend families; the next useful idea needs point-in-time stock data.

#### Next step
- None for S005 (rejected). Owner decision needed on a PIT stock data source before S006.


### S006 · Macro-sensitivity sector rotation

**Status:** rejected · **Family:** macro-regime sector rotation · **Created:** 2026-12-19 · **Last updated:** 2026-12-19
**Related prior ideas:** S003 (same sector ETFs); sector momentum (pre-registered confound proxy) · **Parent (if variant):** none

#### Pre-registration (frozen before testing; commit hash: c89175c, pushed 12:12:53Z before code)
- **Hypothesis & economic rationale:** macro factor trends (10y yield, Baa spread, oil) persist, and sectors with measured sensitivity to a trending factor outperform; investors price sectors on narratives, not factor exposure (Moskowitz, Ooi & Pedersen 2012; Hong, Torous & Valkanov 2007). Full text in `research/ideas/S006.md`.
- **Expected regime:** sustained macro trends (2003–08 oil, 2008 credit, 2014–15 oil, 2020–21 reflation); fails at factor turning points.
- **Universe, frequency & intended holding period:** nine Select Sector SPDRs; monthly; fully invested; top k equally weighted.
- **Signal definition & decision-time information:** trailing 156-week OLS of sector-minus-EW weekly returns on weekly Δy10, Δspread, Δlog oil; score = Σ β × mean factor change over the last M weeks; hold top k. Macro quotes known one business day later.
- **Data sources & point-in-time limitations:** `yahoo_sector_etfs` (71f0b3d9/67d5a5bb); `fred_market_s006@bd3b8f38` (market quotes, not revised); WTI floored at $1.
- **Benchmark (exposure-matched) & cost assumptions:** EW 9 sectors (primary); sector momentum top k over M weeks (confound proxy); PIT-beta residual. Default costs, ×1.5/×2, delay +1, offsets 0–5.
- **Entry / exit families (RISK.md §4):** rank-based at monthly rebalance.
- **Selection rule for the final configuration:** highest active DSR over M ∈ {13, 26} × k ∈ {3, 4}, subject to neighbour-median active Sharpe ≥ 70%.
- **Holdout boundary:** 2021-04-06 → 2026-12-08.
- **Kill criteria:** active DSR < 0.95; absolute DSR < 0.95 or active PBO > 0.25; excess CAGR ≤ 0; costs ×2 DSR < 0.90, delay +1 or offset-mean active SR ≤ 0; one year > 50% or LOYO z < 1.28; any leave-one-sector-out active SR ≤ 0; alpha beyond the momentum proxy t < 1.65; no stable config; DD₉₀ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; active ρ with S003 ≈ 0, with the momentum proxy 0.4–0.6.

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff: 4 grid + 33 robustness + 11 benchmark runs (incl. the momentum proxy); DSR N = N_eff 11 (30 grid trials S001–S006). Pre-run clarification in the code commit: sensitivity window expands 52 → 156 weeks in 2000–01.
- All four configs have active SR < 0 vs EW (−0.26 to −0.04, SE ≈ 0.21); 15 of 16 neighbour runs ≤ 0. No stable config (kill 8); reported config M = 26, k = 4.
- Selected: CAGR 7.7% vs EW 7.9%; Sharpe xs cash 0.41 vs 0.42; max DD 47.1% vs 52.1%. **Active SR −0.04 ± 0.21, active DSR 0.04**; absolute DSR 0.67; active PBO 0.46.
- Momentum confound: active ρ with the sector-momentum proxy 0.50; alpha beyond it −0.2%/yr (t −0.21); the proxy's own active SR −0.00.
- Robustness: costs ×2 −0.13; delay +1 +0.01; offsets mean −0.08; leave-one-sector-out −0.04 to +0.13; LOYO min z −0.65. Market down 12m −5.4%/yr active.
- Drawdown DD₅₀/DD₉₀/DD₉₅/DD₉₉ 14.4 / 26.8 / 31.6 / 40.6%; σ* 1.7%.
- Flags: none.
- Report: `research/reports/S006/2dc8128.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|
| 1 | Minor | Expanding 52→156-week window not in the pre-registration; set before any run and disclosed; from 2002 active SR +0.05. | Acceptable per critic; warm-up rules go in future pre-registrations. | Yes |
| 2 | Minor | EIA WTI spot is published weekly; one-day lag optimistic. A one-week lag leaves picks nearly unchanged (3.74 of 4 overlap). | Use futures settles or ≥ 1-week lag for EIA series in any live macro strategy. | Yes |
| 3 | Minor | On Fridays the last week's factor change runs only to Thursday. | Negligible (1 of 156 weeks). | Yes |
| 4 | Minor | N_eff mapping for S004/S005 is ad hoc in `s006.py`; S007 could silently undercount. | Lesson logged; centralise before S007. | No (follow-up) |
| 5 | Minor | Invariance test cut by effective date, so it couldn't catch an availability leak. | Test now cuts by `available_at`. | Yes |
| 6 | Minor | FF5 + momentum alpha not reported. | Not needed for a reject. | Yes |
| 7 | Minor | 2020 oil weeks are high-leverage points for OLS betas. | Note for any revisit (robust/shrunk regression as a new trial). | Yes |
| 8 | Minor | Code committed 2 min after the pre-registration push; unlogged scratch runs can't be ruled out. | Rule met; can only bias toward a pass. | Yes (process) |

Critic verdict: PASS (REJECT stands). Independent rebuild matches scores to 1e-17, sign checks right, reversed signal no better.

#### Holdout (one-time)
- Not run. Holdout preserved.

#### What went well / what failed
- **Went well:** clean PIT macro pipeline (one-day lag, completed weeks), independent reproduction, explicit momentum-confound test.
- **Failed:** no detectable edge (rank IC −0.01); the signal chases sectors into bear markets at macro turning points. Caught at development. Root cause: thesis too weak at the 9-sector level; noisy OLS sensitivities.
- **Lesson:** sector-level macro and momentum rotation on 9 SPDRs has no edge over equal weight in 2000–21.

#### Next step
- None for S006 (rejected).


### S007 · Short-term reversal across 26 sector and country ETFs

**Status:** paused · **Family:** short-term reversal · **Created:** 2026-12-27 · **Last updated:** 2026-12-27
**Related prior ideas:** S005 (country momentum, opposite direction, longer horizon); S006 momentum proxy · **Parent (if variant):** none

#### Pre-registration (frozen before testing; commit hash: see `prereg_commit` in `research/registry.yaml`)
- **Hypothesis & economic rationale:** over 1–4 weeks, ETFs that fell most relative to peers partly recover, because flow-driven selling is absorbed by liquidity providers who are paid as prices revert (Jegadeesh 1990; Lehmann 1990; Nagel 2012). Prior is weak: industry 1-month returns tend to continue (Moskowitz & Grinblatt 1999). Full text in `research/ideas/S007.md`.
- **Expected regime:** high-volatility, liquidity-stressed markets (2000–02, 2008–09, 2011, 2020); fails in persistent trends.
- **Universe, frequency & intended holding period:** 9 Select Sector SPDRs + 17 iShares country ETFs (26, fixed); weekly; fully invested; bottom-n losers at equal weight; holding 1–4 weeks.
- **Signal definition & decision-time information:** score = −R(t−L−1 → t−1) / (σ₆₃·√L), skipping the last day; hold the n highest scores. Executed at the next open.
- **Data sources & point-in-time limitations:** `yahoo_sector_etfs` (71f0b3d9/67d5a5bb), `yahoo_country_etfs` (f3ae8866/4dc65c81), `fred_market@e55307e9`; EWK/EWO stale before 2002 (2003+ subperiod reported); non-synchronous closes.
- **Benchmark (exposure-matched) & cost assumptions:** EW 26 ETFs (primary); PIT-beta residual; gross long-short reversal spread as factor proxy. Default costs, ×1.5/×2, delay +1, offsets 0–4.
- **Entry / exit families (RISK.md §4):** rank-based at weekly rebalance.
- **Selection rule for the final configuration:** highest active DSR over L ∈ {5, 21} × n ∈ {5, 9}, subject to neighbour-median active Sharpe ≥ 70%.
- **Holdout boundary:** 2021-04-06 → 2026-12-08.
- **Kill criteria:** active DSR < 0.95; absolute DSR < 0.95 or active PBO > 0.25; excess CAGR ≤ 0; costs ×2 DSR < 0.90, delay +1 or offset-mean active SR ≤ 0; one year > 50% or LOYO z < 1.28; dropping the sector or country block gives active SR ≤ 0; PIT-beta residual SR ≤ 0; no stable config; DD₉₀ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; active ρ with S005 ≈ −0.1 to −0.3.

#### Development results (CPCV)
- None run. Paused 2026-12-27 when the owner redirected research to crypto. The strategy (`strategies/reversal.py`, unit and leakage tests) and the grid/report runner (`backtest/s007.py`) are built; no development trial was logged and nothing was looked at beyond a 400-day engine smoke run that wasn't scored. The holdout is untouched.

#### Next step
- To resume: `uv run python -m claudetrade.backtest.run --strategy S007 --split development`, then `uv run python -m claudetrade.backtest.s007 report`, critic, decide. The pre-registration stands unchanged.

---

### S008 · Short-horizon trend timing in bitcoin and ether

**Status:** rejected · **Family:** trend / regime timing (crypto sleeve) · **Created:** 2026-12-27 · **Last updated:** 2026-12-27
**Related prior ideas:** S002, S004 (equity-index trend timing, rejected; reasons this differs are in the idea file) · **Parent (if variant):** none

#### Pre-registration (frozen before testing; commit hash: see registry `prereg_commit`)
- **Hypothesis & economic rationale:** BTC/ETH returns are positively autocorrelated at 1–8 week horizons (Liu & Tsyvinski 2021; Liu, Tsyvinski & Wu 2022) because attention-driven retail flows chase returns and information diffuses slowly; holding each coin only while its trailing L-day return beats cash should beat an exposure-matched static blend. Full text in `research/ideas/S008.md`.
- **Expected regime:** sustained crypto trends (2017, 2018, 2020–21, 2022); fails in chop (2019 H2, 2023 H1) and V-reversals (March 2020).
- **Universe, frequency & intended holding period:** BTC (2014-09-17) and ETH (eligible 2018-02-07), equal slots, weekly Sunday decisions, executing Monday 00:00 UTC; long/cash.
- **Signal definition & decision-time information:** on if the L-day total return beats compounded T-bills over the same days; UTC daily bars available at D+1 00:15 UTC; decisions see bars through D−1 (≥ 25 h stale at execution).
- **Data sources & point-in-time limitations:** Yahoo aggregate prices (not one venue); new snapshot `yahoo_crypto` pinned in the code commit; DTB3 one-business-day lag.
- **Benchmark (exposure-matched) & cost assumptions:** exposure-matched static (all kills); equal-slot buy-and-hold (N_eff market); beta-matched static reported. IBKR/Paxos 18 bp commission + 5 bp half-spread + impact; ×1.5/×2.
- **Entry / exit families (RISK.md §4):** trend-state entry/exit at weekly decisions.
- **Selection rule for the final configuration:** highest active DSR over L ∈ {7, 14, 28, 56}, subject to neighbour-median (L ×0.5, ×2) active Sharpe ≥ 70%; ties to 28, 14, 56, 7.
- **Holdout boundary:** 2024-03-20 → 2026-12-25 (`research/holdout_crypto.yaml`; development 2014-09-17 → 2024-02-27).
- **Kill criteria:** active DSR < 0.95; absolute DSR < 0.95 or active PBO > 0.25; matched excess CAGR ≤ 0; costs ×2 DSR < 0.90, delay +1 or offset-mean active SR ≤ 0; one year > 50% or LOYO z < 1.28; either coin alone active SR ≤ 0; no stable config; DD₉₀ at σ* > 15%.
- **Expected correlation to existing strategies:** none in paper/live; active ρ with S002/S004 ≈ 0.

#### Development results (CPCV)
- Trials run / cluster contribution to N_eff: 4 grid + 26 robustness + 9 benchmark runs; DSR N = N_eff 14 (34 grid trials S001–S006, S008; weekly CAPM residuals; S008 adds ~3 clusters). A full report run at `74c21d4` was seen before a report-only fix (`4bd0bf0`: RISK.md horizon 365 bars, SPY correlation); kills 1–7 and the selection are identical in both.
- Grid active SR vs exposure-matched static: L = 7 0.00, 14 0.63, **28 0.83**, 56 0.70 (SE ≈ 0.33). Selected L = 28 (stable: neighbour ratio 0.80).
- Selected: CAGR 78% vs static 43% and buy-and-hold 67%; Sharpe xs cash 1.33 vs 1.06; max DD 69% vs 73% static, 92% buy-and-hold. **Active +27.7%/yr at 33% TE, active SR 0.83 ± 0.32 (PSR 0.995), active DSR 0.72**; beta-matched 0.81; absolute DSR 0.99; active PBO 0.60 (0.60–0.70 over S 8–20).
- Robustness: costs ×1.5/×2 active SR 0.77/0.72 (DSR 0.66/**0.59**); delay +1 0.59; offsets 0–6 0.66–0.97 (mean 0.76); inverse-vol 0.86; daily decisions 0.85; BTC alone 0.77 ± 0.33, ETH alone 0.53 ± 0.40. 8 of 11 years positive; top year 2017 = 33%; LOYO min z 2.00. Active positive in 2018 and 2022 bears and in 2017/2021 bulls; negative in 2019, 2023, 2024 (2023–24 active SR −0.92). 20 best days = 73% of active log P&L.
- Costs 404 bp/yr at 10.4× turnover (mostly weekly slot re-weighting). Weekly ρ with SPY 0.14.
- Drawdown DD₅₀/DD₉₀/DD₉₉ unscaled 33 / 49 / 70%; σ* 13.9% (drawdown-bound) → DD₉₀ at σ* 15.0% (kill 8 degenerate by construction).
- Flags: none (two-coin universe mildly ex post, disclosed).
- Report: `research/reports/S008/4bd0bf0.md`

#### Critic review
| # | Severity | Finding | Response / evidence | Resolved |
|---|---|---|---|---|
| 1 | Minor | No lookahead: Sunday decisions at 20:15–21:15 UTC can't see the Sunday bar (available Mon 00:15). Independent rebuild: gross active SR 0.88, ρ 0.996 with the engine; one bar of lookahead would give 0.99. | None needed. | Yes |
| 2 | Minor | Cash accrual consistent (DTB3 lagged, /365); discount-yield bias cancels in active. | None needed. | Yes |
| 3 | Minor | Exposure from the continuous run applied to CPCV series (flat group starts) and cost-free static re-balancing: both conservative. | Noted. | Yes |
| 4 | Minor | Report said configs' active returns are "highly correlated"; actually ρ 0.24–0.65, so PBO 0.60 is real ranking instability. | Report corrected. | Yes |
| 5 | Minor | Weekly clustering window shrinks from 1,105 to 338 weeks when S008 is added; prior-only N_eff 12. | Disclosed in the report. | Yes |
| 6 | Minor | An earlier full report run was seen before the report-only fix; only σ* and kill 8 changed. | Disclosed in the report and here. | Yes |
| 7 | Minor | Kill 8 is degenerate (σ_DD is solved so DD₉₀ ≈ 15%). | Not counted as a reason; rewrite for future pre-registrations (e.g. DD₉₉ or a σ* floor). | Yes (follow-up) |
| 8 | Major (follow-ups) | 20 best days carry 73% of active log P&L; year-based kill 5 can't catch day concentration; delay +1 drops active SR to 0.59; decay trend −0.08/yr (p 0.49). | Add a day-level concentration test to successors. | Yes (follow-up) |
| 9 | — | Kill 1 robust to deflation inputs: active DSR 0.80 at N 14, 0.935 at N 4; passes only at N ≤ 2. | Reject is not too harsh. | Yes |

Critic verdict: PASS (REJECT stands). No Critical findings.

#### Holdout (one-time)
- Not run. Crypto holdout (2024-03-20 → 2026-12-25) preserved.

#### What went well / what failed
- **Went well:** first strategy with a large, broad active edge: both coins, 8 of 11 years, bull and bear years, stable neighbours, no lookahead in an independent rebuild. Low correlation with equities (weekly 0.14) and with every earlier trial (≤ 0.16).
- **Failed:** not significant after deflation (active DSR 0.72 at N_eff 14; ten years of one asset class gives SE ±0.32), unstable ranking across L (PBO 0.60), and costs (404 bp/yr) take the double-cost DSR to 0.59. Caught at development. Root cause: thin evidence and high turnover, not a broken thesis.
- **Lesson:** short-horizon crypto trend shows a real-looking active edge where equity-index timing showed none, but a two-coin, ten-year test can't reach DSR 0.95; successors need lower turnover and more independent bets (more coins, or futures at lower cost).

#### Next step
- None for S008 (rejected at this specification). Candidate successor (new pre-registration, own N_eff trials, kimchi-premium signals excluded from this holdout): same rule with a no-trade band and monthly slot re-weighting, executed in CME/Coinbase futures, and widened to more IBKR-tradable coins.
