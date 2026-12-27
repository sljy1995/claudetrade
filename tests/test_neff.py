"""Every strategy with logged grid trials must have a pre-registered benchmark mapping,
so the DSR trial count (RESEARCH.md §3) can't silently drop one."""

import json
from pathlib import Path

from claudetrade.backtest.neff import BENCHMARKS

TRIALS = Path("research/trials.jsonl")


def _grid_strategies() -> set[str]:
    out = set()
    for line in TRIALS.read_text().splitlines():
        r = json.loads(line)
        if r.get("tag") == "grid" and r["strategy"].startswith("S"):
            out.add(r["strategy"])
    return out


def test_every_grid_strategy_has_a_benchmark():
    missing = _grid_strategies() - set(BENCHMARKS)
    assert not missing, f"add {sorted(missing)} to backtest/neff.py BENCHMARKS"


def test_benchmark_params_resolve_for_logged_trials():
    for line in TRIALS.read_text().splitlines():
        r = json.loads(line)
        if r.get("tag") == "grid" and r["strategy"] in BENCHMARKS:
            name, params = BENCHMARKS[r["strategy"]](r["params"])
            assert name.startswith("BENCH_") and isinstance(params, dict)
