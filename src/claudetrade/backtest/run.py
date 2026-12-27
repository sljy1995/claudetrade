"""Run a pre-registered strategy's trial grid through CPCV on a split.

uv run python -m claudetrade.backtest.run --strategy S001 --split development

Every configuration run is appended to ``research/trials.jsonl`` (crashed runs too), and
its out-of-sample return series is written next to the report under
``research/reports/<id>/returns/``. Running the holdout needs ``--split holdout`` plus
``--config`` naming the frozen configuration, and refuses to run twice.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import subprocess
import traceback
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

from claudetrade.backtest import metrics
from claudetrade.backtest.costs import CostModel
from claudetrade.backtest.cpcv_run import run_cpcv
from claudetrade.backtest.engine import Engine
from claudetrade.backtest.splits import CPCV
from claudetrade.data.pit import PITStore
from claudetrade.data.snapshots import SnapshotStore
from claudetrade.data.universe import Universe, load_sectors

ROOT = Path(".")
UNIVERSE = "config/universes/us_large_cap_static.yaml"
CV = dict(n_groups=10, k_test=2, label_horizon=21, embargo=21)


def holdout_cfg() -> dict:
    return yaml.safe_load((ROOT / "research/holdout.yaml").read_text())


def load_pit(snapshot_root: str = "data/snapshots") -> PITStore:
    name, h = holdout_cfg()["data_snapshot"].split("@")
    store = SnapshotStore(snapshot_root)
    return PITStore.from_snapshots(
        store, {"bars": (name, h), "actions": ("yahoo_us_equities", store.latest("actions", name))}
    )


def trading_dates(pit: PITStore, start, end) -> pd.DatetimeIndex:
    b = pit.bars[pit.bars["security_id"] == "YF:SPY"]["date"]
    d = pd.DatetimeIndex(sorted(b.unique()))
    return d[(d >= pd.Timestamp(start)) & (d <= pd.Timestamp(end))]


def s001_grid() -> list[dict]:
    return [
        {"lookback": lb, "top_q": q, "gate": g}
        for lb, q, g in itertools.product((126, 252), (0.1, 0.2), (False, True))
    ]


def s001_factory(params: dict, universe: Universe, sectors: dict):
    from claudetrade.strategies.momentum import RiskAdjustedMomentum

    return lambda: RiskAdjustedMomentum(universe, sectors=sectors, **params)


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "src"], capture_output=True)
        return out.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "")
    except OSError:
        return "unknown"


def trial_id(strategy: str, params: dict, extra: dict) -> str:
    blob = json.dumps({"s": strategy, **params, **extra}, sort_keys=True)
    return hashlib.sha1(blob.encode()).hexdigest()[:10]


def append_trial(record: dict) -> None:
    p = ROOT / "research/trials.jsonl"
    with p.open("a") as f:
        f.write(json.dumps(record, default=str) + "\n")


def run_config(
    strategy: str,
    params: dict,
    pit: PITStore,
    dates: pd.DatetimeIndex,
    factory,
    costs: CostModel,
    tag: str = "grid",
    delay: int = 0,
    engine_kw: dict | None = None,
    ids: list[str] | None = None,
    snapshot: str | None = None,
    periods: int = 252,
    delay_ref: str = "YF:SPY",
    split_meta: dict | None = None,
) -> pd.Series | None:
    """CPCV OOS returns for one configuration; logs the trial either way."""
    engine_kw = {"rebalance": "M", **(engine_kw or {})}
    extra = {"cost_mult": costs.multiplier, "delay": delay, "tag": tag}
    tid = trial_id(strategy, params, extra)
    rec = {
        "trial_id": tid,
        "strategy": strategy,
        "hypothesis": f"research/ideas/{strategy}.md",
        "params": params,
        **extra,
        "commit": git_commit(),
        "snapshot": snapshot or holdout_cfg()["data_snapshot"],
        "split": "development",
        **(split_meta or {}),
        "data_range": [str(dates[0].date()), str(dates[-1].date())],
        "cv": CV,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    try:
        engine = Engine(pit, costs=costs, **engine_kw)
        if delay:
            factory = _delayed(factory, delay, delay_ref)
        paths = run_cpcv(engine, factory, dates, CPCV(**CV), ids=ids)
        r = paths.median(axis=1)  # identical paths for rule-based strategies
        out_dir = ROOT / f"research/reports/{strategy}/returns"
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{tid}.parquet"
        paths.to_parquet(path)
        rec.update(
            status="ok",
            returns_path=str(path),
            metrics={k: round(v, 6) for k, v in metrics.summary(r, periods).items()},
        )
        append_trial(rec)
        return r
    except Exception as e:  # noqa: BLE001 - every crash is logged as a trial
        rec.update(status="crashed", error=repr(e), traceback=traceback.format_exc()[-2000:])
        append_trial(rec)
        raise


def _delayed(factory, delay: int, ref: str = "YF:SPY"):
    """Execution delay robustness: decide on data as of ``delay`` trading days earlier."""

    class Delayed:
        def __init__(self, inner):
            self.inner = inner

        def target(self, as_of, pit):
            bars = pit.get_bars(as_of, [ref])
            if len(bars) <= delay:
                return pd.Series(dtype=float)
            from claudetrade.data.schema import eod_available_at

            return self.inner.target(eod_available_at(bars["date"].iloc[-1 - delay]), pit)

    return lambda: Delayed(factory())


def main(argv=None):
    p = argparse.ArgumentParser(prog="claudetrade.backtest.run")
    p.add_argument("--strategy", required=True)
    p.add_argument("--split", choices=["development"], default="development")
    args = p.parse_args(argv)
    if args.strategy == "S002":
        from claudetrade.backtest import s002

        return s002.run_grid()
    if args.strategy == "S003":
        from claudetrade.backtest import s003

        return s003.run_grid()
    if args.strategy == "S004":
        from claudetrade.backtest import s004

        return s004.run_grid()
    if args.strategy == "S005":
        from claudetrade.backtest import s005

        return s005.run_grid()
    if args.strategy == "S006":
        from claudetrade.backtest import s006

        return s006.run_grid()
    if args.strategy == "S007":
        from claudetrade.backtest import s007

        return s007.run_grid()
    if args.strategy == "S008":
        from claudetrade.backtest import s008

        return s008.run_grid()
    if args.strategy != "S001":
        raise SystemExit(f"Unknown strategy {args.strategy}")
    cfg = holdout_cfg()["development"]
    pit = load_pit()
    universe = Universe.from_yaml(UNIVERSE)
    sectors = load_sectors(UNIVERSE)
    dates = trading_dates(pit, cfg["start"], cfg["end"])
    for params in s001_grid():
        r = run_config(
            "S001", params, pit, dates, s001_factory(params, universe, sectors), CostModel()
        )
        print(params, json.dumps({k: round(v, 3) for k, v in metrics.summary(r).items()}))


if __name__ == "__main__":
    main()
