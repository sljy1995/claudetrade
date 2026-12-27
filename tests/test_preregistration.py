"""Process check (S002–S004 critic findings): a strategy's pre-registration is committed
before its code, and no trial of the strategy ran before the pre-registration commit.

Uses ``prereg_commit`` and ``code`` from ``research/registry.yaml``. Skipped outside a git
checkout. Git can only show commit order and self-reported run times; it cannot prove when code
was written in the working tree. The pre-registration is also pushed before code is
committed, so GitHub's push time is independent evidence of the commit order.
"""

import json
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _git(*args) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def _has_git() -> bool:
    try:
        _git("rev-parse", "HEAD")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def _entries():
    reg = yaml.safe_load((ROOT / "research/registry.yaml").read_text())["strategies"]
    return [(k, v) for k, v in reg.items() if v.get("prereg_commit") and v.get("code")]


@pytest.mark.skipif(not _has_git(), reason="needs a git checkout")
@pytest.mark.parametrize("sid,entry", _entries())
def test_prereg_commit_precedes_code(sid, entry):
    pre = _git("rev-parse", entry["prereg_commit"])
    # the idea file is added in the pre-registration commit
    first_idea = _git("log", "--diff-filter=A", "--format=%H", "--", entry["idea"]).split()[-1]
    assert first_idea == pre, f"{sid}: idea file first added in {first_idea[:7]}, not {pre[:7]}"
    for path in entry["code"]:
        first = _git("log", "--diff-filter=A", "--format=%H", "--", path).split()[-1]
        assert first != pre, f"{sid}: {path} was committed with the pre-registration"
        anc = subprocess.run(["git", "merge-base", "--is-ancestor", pre, first], cwd=ROOT)
        assert anc.returncode == 0, f"{sid}: {path} first committed before the pre-registration"


@pytest.mark.skipif(not _has_git(), reason="needs a git checkout")
@pytest.mark.parametrize("sid,entry", _entries())
def test_idea_unchanged_until_first_trial(sid, entry):
    """The pre-registered idea file must not change between its commit and the commit of
    the strategy's first logged trial (S005 critic finding 1)."""
    rows = [json.loads(x) for x in (ROOT / "research/trials.jsonl").read_text().splitlines() if x]
    runs = sorted((r["run_at"], r["commit"]) for r in rows if r["strategy"] == sid)
    if not runs and entry.get("status") == "paused":
        pytest.skip(f"{sid} paused before any trial")
    assert runs, f"{sid}: no trials logged"
    first_commit = runs[0][1].removesuffix("-dirty")
    diff = _git("diff", entry["prereg_commit"], first_commit, "--", entry["idea"])
    assert diff == "", f"{sid}: idea file changed before the first trial"


@pytest.mark.skipif(not _has_git(), reason="needs a git checkout")
@pytest.mark.parametrize("sid,entry", _entries())
def test_no_trial_before_prereg(sid, entry):
    t_pre = datetime.fromisoformat(_git("show", "-s", "--format=%cI", entry["prereg_commit"]))
    rows = [json.loads(x) for x in (ROOT / "research/trials.jsonl").read_text().splitlines() if x]
    runs = [datetime.fromisoformat(r["run_at"]) for r in rows if r["strategy"] == sid]
    if not runs and entry.get("status") == "paused":
        pytest.skip(f"{sid} paused before any trial")
    assert runs, f"{sid}: no trials logged"
    assert min(runs) > t_pre, f"{sid}: a trial ran before the pre-registration commit"
