import json

import numpy as np
import pandas as pd
import pytest
import yaml

from claudetrade.report.dashboard import HoldoutLeakError, collect, render
from claudetrade.report.headline import Headline, SeriesSpec, load_headline, write_headline

DEV_END = "2021-03-04"
HOLD_START = "2021-04-06"


def _repo(tmp_path, series_end=DEV_END, trial_split="development", headline=True):
    r = tmp_path / "research"
    (r / "reports" / "X001").mkdir(parents=True)
    (r / "holdout.yaml").write_text(
        yaml.safe_dump(
            {
                "development": {"start": "2019-01-02", "end": DEV_END},
                "holdout": {"start": HOLD_START, "end": "2026-12-08"},
            }
        )
    )
    (r / "registry.yaml").write_text(
        yaml.safe_dump(
            {
                "strategies": {
                    "X001": {"name": "Test", "family": "f", "status": "rejected"},
                    "X002": {"name": "No headline yet", "family": "f", "status": "idea"},
                }
            }
        )
    )
    trials = [
        {"trial_id": "a", "strategy": "X001", "tag": "grid", "split": trial_split},
        {"trial_id": "b", "strategy": "BENCH", "tag": "benchmark", "split": "development"},
    ]
    (r / "trials.jsonl").write_text("\n".join(json.dumps(t) for t in trials) + "\n")
    idx = pd.bdate_range("2019-01-02", series_end)
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {"strategy": rng.normal(3e-4, 0.01, len(idx)), "bench": rng.normal(2e-4, 0.01, len(idx))},
        index=idx,
    )
    df["active"] = df["strategy"] - df["bench"]
    path = "research/reports/X001/selected_series.parquet"
    df.to_parquet(tmp_path / path)
    if headline:
        write_headline(
            Headline(
                strategy="X001",
                report="research/reports/X001/r.md",
                benchmark="B",
                chosen={"k": 1},
                sharpe=0.5,
                cagr=0.05,
                vol=0.1,
                max_dd=0.2,
                active_sr=0.2,
                active_sr_se=0.2,
                active_dsr=0.3,
                dsr_n=3,
                dsr_n_rule="test",
                series=SeriesSpec(path=path, benchmark="bench", active="active"),
            ),
            r / "reports",
        )
    return tmp_path


def test_headline_roundtrip(tmp_path):
    repo = _repo(tmp_path)
    h = load_headline("X001", repo / "research" / "reports")
    assert h.series.benchmark == "bench" and h.active_dsr == 0.3
    assert load_headline("X002", repo / "research" / "reports") is None


def test_collect_and_render(tmp_path):
    data = collect(_repo(tmp_path))
    by_id = {s["id"]: s for s in data["strategies"]}
    assert by_id["X001"]["trials"] == {"grid": 1}
    assert data["benchmark_trials"] == 1
    s = by_id["X001"]["series"]
    assert len(s["months"]) == len(s["strategy"]["growth"]) == len(s["active"])
    assert max(s["strategy"]["dd"]) <= 0
    assert by_id["X002"]["headline"] is None and by_id["X002"]["series"] is None
    html = render(data)
    assert "/*__DATA__*/null" not in html and '"X001"' in html


def test_refuses_series_reaching_holdout(tmp_path):
    with pytest.raises(HoldoutLeakError):
        collect(_repo(tmp_path, series_end="2021-04-06"))


def test_refuses_non_development_trials(tmp_path):
    with pytest.raises(HoldoutLeakError):
        collect(_repo(tmp_path, trial_split="holdout"))
