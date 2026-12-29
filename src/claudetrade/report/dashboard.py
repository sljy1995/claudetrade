"""Static HTML dashboard of every strategy's development results.

    uv run python -m claudetrade.report.dashboard            # -> research/dashboard.html

Inputs (all under ``research/``): ``registry.yaml`` (status, decision, reason),
``reports/<id>/headline.json`` (see ``headline.py``), ``reports/<id>/selected_series.parquet``
and ``trials.jsonl`` (trial counts). A strategy listed in the registry without a headline
still appears, with its status and reason only.

Holdout safety (RESEARCH.md §2): the dashboard never reads holdout data. Any series with
a date on or after the holdout start, or any trial logged on a non-development split,
raises ``HoldoutLeakError`` instead of being plotted or counted.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from claudetrade.backtest.metrics import drawdown_series
from claudetrade.report.headline import load_headline

TEMPLATE = Path(__file__).with_name("dashboard_template.html")
GATES = {"active_dsr": 0.95, "pbo": 0.25}


class HoldoutLeakError(RuntimeError):
    """Raised when a dashboard input contains holdout-period data."""


def _holdout(research: Path, file: str = "holdout.yaml") -> dict:
    """A sleeve's holdout window. Each registry entry may name its own ``holdout_file``
    (the crypto sleeve uses ``research/holdout_crypto.yaml``); the default is the equity one."""
    h = yaml.safe_load((research / Path(file).name).read_text())
    return {
        "dev_start": str(h["development"]["start"]),
        "dev_end": str(h["development"]["end"]),
        "start": str(h["holdout"]["start"]),
        "end": str(h["holdout"]["end"]),
    }


def _monthly(r: pd.Series) -> dict:
    """Month-end growth of $1, drawdown and the month labels for one daily return series."""
    r = r.fillna(0.0)
    growth = (1.0 + r).cumprod()
    dd = -drawdown_series(r).abs()
    g = growth.resample("ME").last()
    d = dd.resample("ME").min()
    return {"growth": g.round(5).tolist(), "dd": d.round(5).tolist()}


def _yearly(r: pd.Series) -> dict[str, float]:
    y = (1.0 + r.fillna(0.0)).groupby(r.index.year).prod() - 1.0
    return {str(k): round(float(v), 5) for k, v in y.items()}


def _series(spec, repo: Path, holdout_start: pd.Timestamp) -> dict | None:
    df = pd.read_parquet(repo / spec.path)
    idx = pd.DatetimeIndex(df.index)
    if len(idx) and idx.max() >= holdout_start:
        raise HoldoutLeakError(
            f"{spec.path} has data on or after the holdout start {holdout_start.date()}"
        )
    df.index = idx
    bench_col = spec.benchmark or spec.benchmark_label
    out = {"months": [d.strftime("%Y-%m") for d in df.resample("ME").last().index]}
    s = _monthly(df[spec.strategy])
    out["strategy"] = s
    yearly = {"strategy": _yearly(df[spec.strategy])}
    if bench_col:
        out["benchmark"] = _monthly(df[bench_col])
        yearly["benchmark"] = _yearly(df[bench_col])
    if spec.active:
        a = df[spec.active].fillna(0.0)
        out["active"] = ((1.0 + a).cumprod() - 1.0).resample("ME").last().round(5).tolist()
        yearly["active"] = _yearly(df[spec.active])
    out["yearly"] = yearly
    out["first"] = idx.min().strftime("%Y-%m-%d")
    out["last"] = idx.max().strftime("%Y-%m-%d")
    return out


def _trial_counts(research: Path) -> dict[str, dict[str, int]]:
    counts: dict[str, Counter] = {}
    p = research / "trials.jsonl"
    if not p.exists():
        return {}
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        t = json.loads(line)
        if t.get("split") != "development":
            raise HoldoutLeakError(
                f"trial {t.get('trial_id')} is on split {t.get('split')!r}; the dashboard "
                "only reads development trials"
            )
        counts.setdefault(t["strategy"], Counter())[t.get("tag") or "untagged"] += 1
    return {k: dict(v) for k, v in counts.items()}


def _clean(x):
    if isinstance(x, float) and not np.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    return x


def collect(repo: Path = Path(".")) -> dict:
    research = repo / "research"
    hold = _holdout(research)
    registry = yaml.safe_load((research / "registry.yaml").read_text())["strategies"] or {}
    trials = _trial_counts(research)
    strategies = []
    for sid, meta in registry.items():
        h = load_headline(sid, research / "reports")
        row = {
            "id": sid,
            "name": meta.get("name"),
            "family": meta.get("family"),
            "status": meta.get("status"),
            "decided": str(meta.get("decided") or ""),
            "created": str(meta.get("created") or ""),
            "reason": meta.get("reason"),
            "parent": meta.get("parent"),
            "holdout_used": bool(meta.get("holdout_used", False)),
            "idea": meta.get("idea"),
            "trials": trials.get(sid, {}),
            "headline": None,
            "series": None,
        }
        if h is not None:
            hd = {k: v for k, v in h.__dict__.items() if k != "series"}
            row["report"] = hd.pop("report")
            row["headline"] = hd
            if h.series is not None:
                own = _holdout(research, meta["holdout_file"]) if meta.get("holdout_file") else hold
                row["holdout"] = own
                row["series"] = _series(h.series, repo, pd.Timestamp(own["start"]))
        strategies.append(row)
    # one development/holdout window per sleeve (equity: holdout.yaml; others name a file)
    sleeves: dict[str, dict] = {}
    for sid, meta in registry.items():
        name = meta.get("sleeve", "equity")
        if name not in sleeves:
            w = _holdout(research, meta["holdout_file"]) if meta.get("holdout_file") else hold
            sleeves[name] = {"name": name, **w, "ids": []}
        sleeves[name]["ids"].append(sid)
    bench_trials = sum(sum(v.values()) for k, v in trials.items() if k not in registry)
    return _clean(
        {
            "generated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
            "holdout": hold,
            "sleeves": list(sleeves.values()),
            "gates": GATES,
            "strategies": strategies,
            "benchmark_trials": bench_trials,
        }
    )


def render(data: dict) -> str:
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    return TEMPLATE.read_text().replace("/*__DATA__*/null", payload)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, default=Path("."))
    ap.add_argument("--out", type=Path, default=Path("research/dashboard.html"))
    a = ap.parse_args(argv)
    html = render(collect(a.repo))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(html)
    print(f"wrote {a.out} ({len(html) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
