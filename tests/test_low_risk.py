import numpy as np
import pandas as pd
import pytest

from claudetrade.backtest.engine import Engine, _rebalance_mask
from claudetrade.data.pit import PITStore
from claudetrade.data.schema import eod_available_at
from claudetrade.strategies.low_risk import LowRiskSectors, pick_lowest, risk_scores
from tests.conftest import empty_actions

IDS = ["YF:A", "YF:B", "YF:C", "YF:D"]


def _synthetic(n=900, seed=3):
    """Market plus four names with known betas (0.5, 0.8, 1.2, 1.6) and equal idio vol."""
    rng = np.random.default_rng(seed)
    d = pd.bdate_range("2010-01-04", periods=n)
    m = rng.normal(0.0003, 0.01, n)
    rets = {"YF:SPY": m}
    for sid, b in zip(IDS, (0.5, 0.8, 1.2, 1.6), strict=True):
        rets[sid] = b * m + rng.normal(0, 0.006, n)
    rows = []
    for sid, r in rets.items():
        c = 100 * np.cumprod(1 + r)
        for di, ci in zip(d, c, strict=True):
            rows.append((sid, di, ci, ci, ci, ci, 10**8, eod_available_at(di), "t"))
    bars = pd.DataFrame(
        rows,
        columns=[
            "security_id",
            "date",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "available_at",
            "source",
        ],
    )
    return bars, d


def _pit(bars):
    obs = pd.DataFrame(
        {
            "security_id": pd.Series(dtype=str),
            "field": pd.Series(dtype=str),
            "effective_at": pd.Series(dtype="datetime64[ns]"),
            "value": pd.Series(dtype=float),
            "available_at": pd.Series(dtype="datetime64[ns, UTC]"),
            "source": pd.Series(dtype=str),
        }
    )
    return PITStore(bars, empty_actions(), obs)


def test_beta_and_vol_rank_known_betas():
    bars, d = _synthetic()
    pit = _pit(bars)
    as_of = eod_available_at(d[-1])
    for measure in ("beta", "vol"):
        s = LowRiskSectors(IDS, measure=measure, k=2).scores(as_of, pit)
        assert list(s.sort_values().index) == IDS
    b = LowRiskSectors(IDS, measure="beta").scores(as_of, pit)
    raw = (b - 0.4) / 0.6  # undo shrinkage
    assert np.allclose(raw.to_numpy(), [0.5, 0.8, 1.2, 1.6], atol=0.12)


def test_target_holds_k_lowest_equal_weight():
    bars, d = _synthetic()
    w = LowRiskSectors(IDS, measure="beta", k=2).target(eod_available_at(d[-1]), _pit(bars))
    assert dict(w) == {"YF:A": 0.5, "YF:B": 0.5}


def test_min_history_excludes_and_empty_when_too_few():
    bars, d = _synthetic(n=300)
    pit = _pit(bars)
    s = LowRiskSectors(IDS, measure="vol", k=3, min_history=400)
    assert s.target(eod_available_at(d[-1]), pit).empty


def test_ties_broken_by_id():
    assert pick_lowest(pd.Series({"YF:Z": 1.0, "YF:A": 1.0, "YF:M": 0.5}), 2) == ["YF:M", "YF:A"]


def test_unknown_measure():
    with pytest.raises(ValueError):
        risk_scores(pd.DataFrame(), IDS, "momentum")


@pytest.mark.parametrize("measure", ["beta", "vol"])
def test_future_append_invariance(measure):
    """Leakage: scores at t must not change when data after t are added."""
    bars, d = _synthetic(n=900)
    t = d[700]
    full = _pit(bars)
    trunc = _pit(bars[bars["date"] <= t])
    s = LowRiskSectors(IDS, measure=measure, k=2)
    a = s.scores(eod_available_at(t), full)
    b = s.scores(eod_available_at(t), trunc)
    pd.testing.assert_series_equal(a, b)


def test_shift_forward_does_not_help():
    """Leakage: deciding on data one day stale must not be identical-or-better by
    construction; here simply check that a decision at t ignores the bar of t+1."""
    bars, d = _synthetic(n=900)
    t = d[800]
    pert = bars.copy()
    mask = (pert["date"] == d[801]) & (pert["security_id"] == "YF:A")
    pert.loc[mask, ["open", "high", "low", "close"]] *= 3.0  # huge shock after t
    s = LowRiskSectors(IDS, measure="vol", k=2)
    a = s.scores(eod_available_at(t), _pit(bars))
    b = s.scores(eod_available_at(t), _pit(pert))
    pd.testing.assert_series_equal(a, b)


def test_rebalance_offset_mask():
    d = pd.bdate_range("2020-01-01", "2020-04-30")
    base = _rebalance_mask(d, "M")
    off = _rebalance_mask(d, "M", 2)
    assert off.sum() == base.sum()
    for i in np.flatnonzero(off):
        assert base[i + 2]


def test_engine_runs_fully_invested():
    bars, d = _synthetic(n=900)
    pit = _pit(bars)
    res = Engine(pit, rebalance="M").run(
        LowRiskSectors(IDS, measure="beta", k=2), d[300], d[-1], ids=IDS
    )
    g = res.daily["gross"].iloc[5:]
    assert (g > 0.97).all() and (g <= 1.0 + 1e-9).all()


def test_beta_active_and_newey_west():
    from claudetrade.backtest.s003 import beta_active, newey_west_ols

    rng = np.random.default_rng(0)
    d = pd.bdate_range("2010-01-04", periods=3000)
    m = pd.Series(rng.normal(0.0004, 0.01, len(d)), index=d)
    cash = pd.Series(0.0001, index=d)
    r = cash + 0.0002 + 0.6 * (m - cash) + pd.Series(rng.normal(0, 0.002, len(d)), index=d)
    a, b = beta_active(r, m, cash)
    assert abs(b - 0.6) < 0.02
    assert abs(a.mean() - 0.0002) < 0.0001
    reg = newey_west_ols(r - cash, pd.DataFrame({"m": m - cash}))
    assert abs(reg["coef"]["m"] - 0.6) < 0.02
    assert reg["t"]["alpha"] > 3


def test_short_vol_window_still_reads_min_history():
    """Regression: a vol window shorter than min_history must not starve the lookback
    (S003 wmult=0.5 runs held cash because only ~150 days were read)."""
    bars, d = _synthetic(n=900)
    w = LowRiskSectors(IDS, measure="vol", k=2, vol_window=126, corr_window=378).target(
        eod_available_at(d[-1]), _pit(bars)
    )
    assert dict(w) == {"YF:A": 0.5, "YF:B": 0.5}
