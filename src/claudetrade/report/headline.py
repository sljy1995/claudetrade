"""Standard per-strategy headline record (``research/reports/<id>/headline.json``).

Per-strategy reports (``run.json``) grow their own keys as the protocol evolves, so the
dashboard does not read them. Every report instead writes one ``headline.json`` with the
fields below, and a ``selected_series.parquet`` of daily development-period returns for
the selected configuration. Adding a strategy to the dashboard = writing these two files
and the ``registry.yaml`` entry.

Only development-split numbers belong here until the strategy's single holdout test has
run (RESEARCH.md §2). The dashboard refuses any series that reaches the holdout.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

REPORTS = Path("research/reports")


@dataclass
class SeriesSpec:
    """Columns of ``selected_series.parquet`` (daily simple returns)."""

    path: str
    strategy: str = "strategy"
    benchmark: str | None = None  # the benchmark the active test is run against
    active: str | None = None  # strategy minus benchmark, as used for active SR / DSR
    benchmark_label: str | None = None  # if the plotted benchmark differs from `benchmark`


@dataclass
class Headline:
    strategy: str
    report: str  # path of the human-readable report
    benchmark: str  # what the active test compares against, in words
    chosen: dict
    # Absolute performance of the selected configuration (development, CPCV paths).
    sharpe: float
    cagr: float
    vol: float
    max_dd: float
    # Significance against the benchmark (the deciding statistics since S001).
    active_sr: float | None
    active_sr_se: float | None
    active_dsr: float | None
    dsr_n: float | None  # number of trials used to deflate (N or N_eff)
    dsr_n_rule: str | None  # e.g. "N_eff on active returns, rho > 0.7"
    pbo_active: float | None = None
    pbo_total: float | None = None
    sharpe_excess_cash: float | None = None
    dsr_excess_cash: float | None = None
    turnover_ann: float | None = None
    mintrl_days_active: float | None = None
    grid_trials: int | None = None
    series: SeriesSpec | None = None
    notes: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, default=float) + "\n"


def headline_path(strategy: str, reports: Path = REPORTS) -> Path:
    return reports / strategy / "headline.json"


def write_headline(h: Headline, reports: Path = REPORTS) -> Path:
    p = headline_path(h.strategy, reports)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(h.to_json())
    return p


def load_headline(strategy: str, reports: Path = REPORTS) -> Headline | None:
    p = headline_path(strategy, reports)
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    s = d.pop("series", None)
    return Headline(**d, series=SeriesSpec(**s) if s else None)
