# Study: SPX after Trump, Fed and US military announcements (20 Jan 2025 to 31 Dec 2026)

Exploratory event study requested by the owner on 2027-01-02. **Not a strategy validation**: it has no
STRATEGIES.md ID, promotes nothing, and every number is in-sample.

## Holdout consequence (read first)
The window lies inside the equity holdout (`2021-04-06..2026-12-08`, `research/holdout.yaml` on the research
branches). No existing strategy was evaluated here. But for any SPX announcement, index-volatility, index-option
or SPX/SPY market-timing idea, **this window is now seen**. Such an idea can't use it as a holdout; it needs
prospective paper trading instead (RESEARCH.md §2). Cross-sectional equity ideas keep their formal one-time
holdout, with the caveat that the index path and its main shocks are now known.

## Plan (fixed before any return was computed)
**Events.** `events.csv`. Included on importance, not market reaction: a new or withdrawn US tariff on a G20-size
partner, a whole sector or all partners; US force or blockade used, or formally announced/called off; every
scheduled FOMC decision; a few Fed-independence/chair events (`fed_other`, descriptive only). `t0` is the first
cash session able to react. `confidence=med` means the release session could not be confirmed.
Limitation: the list was compiled from retrospectives, which over-represent events that moved markets.

**Entry.** Unscheduled events: close of t0 (news is public, so tradable), stressed to the close of t0+1.
FOMC: also the close *before* the meeting, the one case where a pre-announcement trade is possible.

**Option prices are modelled**, since no historical SPX chain is available: Black-Scholes, total variance
interpolated from VIX1D/VIX9D/VIX/VIX3M, ATM level and skew calibrated to real SPX option closes that Yahoo
still serves (unexpired contracts only). Held to expiry, cash settled. Cost per leg 1% of premium + 0.10 points.

**Structures (tenors 5 and 21 sessions):** long straddle, short straddle, short iron condor (short 1 sd, long
2 sd), long call, long put, call debit spread and put debit spread (ATM / 1 sd), short put spread (1 sd / 2 sd).

**Primary hypotheses (Holm-adjusted together):**
- H1 FOMC: a 1-session ATM straddle sold at the prior close makes money.
- H2 After escalation (trade + military), SPX rebounds over 5 sessions versus matched days.
- H3 After de-escalation, SPX keeps rising over 5 sessions versus matched days.
- H4 After escalation, a 21-session short iron condor beats matched days.
- H5 After de-escalation, a 21-session short iron condor beats matched days.
Everything else is exploratory and labelled so.

**Inference.** Each event is compared with the 20 non-event sessions closest in VIX; p-values from 10,000 random
draws of one control per event (two-sided). CIs by calendar-month cluster bootstrap. Windows past 31 Dec 2026 are
dropped.
**Robustness:** high-confidence events only; entry +1 session; costs x2; IV level ±10%; drop best/worst event;
2025 vs 2026.

## Results (2027-01-02, Yahoo data to 2026-12-31)
**Nothing passes.** No primary hypothesis is significant after Holm adjustment:

| | Event mean | Matched control | 90% CI | p | Holm p | Cluster-aware p |
|---|---|---|---|---|---|---|
| H1 short 1-session straddle into FOMC (n=16) | +23 bp | +6 bp | 2 to 42 | 0.069 (vs zero) | 0.35 | 0.15 |
| H2 SPX 5d after escalation (n=43) | +66 bp | +9 bp | 21 to 123 | 0.098 | 0.39 | 0.19 |
| H3 SPX 5d after de-escalation (n=30) | +54 bp | +37 bp | -15 to 121 | 0.64 | 1.00 | 0.40 |
| H4 21d condor after escalation (n=43) | +16 bp | +3 bp | -20 to 48 | 0.44 | 1.00 | 0.36 |
| H5 21d condor after de-escalation (n=29) | -21 bp | -14 bp | -70 to 19 | 0.78 | 1.00 | 0.40 |

Exploratory: 12 of 136 option cells have raw p < 0.05 (about 7 expected by chance); none survives adjustment.
Best-looking: long calls/call spreads after military de-escalation (n=12, clustered in Mar-Jun 2026).
H1 needs about 37 meetings (4-5 years) at the observed effect size for 80% power.

**Deviations from the plan.** The calendar-shift test (`results/clustered.csv`) was added after the first run,
because the planned control draws ignore overlapping windows and overstate significance. H1 is tested against
zero, as its wording says; its p versus matched days is 0.12.

**Trials.** 136 option cells + 32 index-return cells + 5 primaries. They are not in `research/trials.jsonl`; any strategy
derived from this study must count them in its N_eff.

**Pricing limits.** 21- and 5-session prices use a smile fitted to 891 real closes from Nov-Dec 2026 only, assumed
constant over two years. The 1-session ATM level rests on one real straddle (31 Dec 2026).

## Follow-up: stops, wings and call spreads (2027-01-02, owner question; `followup.py`)
Run after the first results, so all of it is exploratory. Trials to count on top: 3 stop levels (x2 fills, x2
schedules), 4 wing widths, 27 call-spread cells.

Short 1-session straddle into FOMC, n=16, modelled. Ranges span two fill rules and two variance schedules:

| | Mean | Win rate | Worst |
|---|---|---|---|
| No stop | +23 bp | 69% | -82 bp |
| Stop at 2x credit | +23 bp | 69% | -79 to -81 bp |
| Stop at 1.5x credit | +20 to +23 bp | 62% | -58 to -60 bp |
| Stop at 1.25x credit | +15 to +20 bp | 50-56% | -32 to -39 bp |
| Wings at 1 sd (iron butterfly), no stop | +12 bp | 62% | -41 bp |

**Stops are only approximated.** SPX bars are hourly and option marks are modelled, so a jump and the fill inside
the 14:00 announcement bar can't be observed. Real slippage could be worse than both fill rules.

Call spreads: buying them into FOMC lost 16 bp; selling 1 sd / 2 sd calls won 16 of 16 for +5 bp, but the sample
never contained a rally beyond 1 sd, and p is 0.15. Nothing survives adjustment.

## Dollar metrics (`metrics.py`, `results/metrics.csv`, `results/fomc_trades.csv`)
One contract per trade at the SPX level on each entry date. Drawdown is closed-trade for the one-day trades and
marked daily for the overlapping 21-session spreads. Margin is an estimate, not a broker quote.

## Run
```bash
uv run python research/studies/announcements/fetch.py     # Yahoo; old option contracts vanish as they expire
uv run python research/studies/announcements/pricing.py   # smile calibration
uv run python research/studies/announcements/study.py     # writes results/
uv run python research/studies/announcements/followup.py  # stops, wings, call spreads
uv run python research/studies/announcements/metrics.py   # dollar P&L, drawdown, size
```
Event sources: CFR trade calendar 2025 and military-actions guide, RTE and Shapiro tariff timelines, PBS and Wikipedia
Iran timelines, CBS, CNBC, petersworld.org (FOMC). Some 2025 release times are from general knowledge, not a source.
