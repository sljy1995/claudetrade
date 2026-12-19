import numpy as np
import pandas as pd
import pytest

from claudetrade.data.pit import PITStore
from claudetrade.data.schema import end_of_day_utc, eod_available_at
from claudetrade.strategies.macro_rotation import (
    MacroSensitivityRotation,
    factor_changes,
    weekly_last,
)
from tests.conftest import empty_actions
from tests.test_multi_trend import _bars

IDS = ["YF:A", "YF:B", "YF:C"]


def _world(n=1200, oil_drift=0.002, seed=4):
    """Daily data: oil trends; A loads +1 on oil, B −1, C 0."""
    rng = np.random.default_rng(seed)
    d = pd.bdate_range("2010-01-04", periods=n)
    doil = rng.normal(oil_drift, 0.02, n)
    oil = 50 * np.exp(np.cumsum(doil))
    common = rng.normal(0.0003, 0.008, n)
    paths = {}
    for sid, b in zip(IDS, (1.0, -1.0, 0.0), strict=True):
        r = common + b * 0.3 * doil + rng.normal(0, 0.004, n)
        paths[sid] = 100 * np.cumprod(1 + r)
    bars = _bars(paths)
    rows = []
    for sid, vals in {
        "MACRO:DCOILWTICO": oil,
        "MACRO:DGS10": 3 + np.cumsum(rng.normal(0, 0.03, n)),
        "MACRO:BAA10Y": 2 + np.cumsum(rng.normal(0, 0.01, n)),
    }.items():
        for di, v in zip(d, vals, strict=True):
            rows.append((sid, "value", di, float(v), end_of_day_utc(di + pd.offsets.BDay(1)), "t"))
    obs = pd.DataFrame(
        rows, columns=["security_id", "field", "effective_at", "value", "available_at", "source"]
    )
    return PITStore(bars, empty_actions(), obs), d, bars, obs


def test_weekly_last_drops_incomplete_week():
    d = pd.bdate_range("2020-01-06", "2020-01-22")  # ends on a Wednesday
    s = pd.Series(range(len(d)), index=d, dtype=float)
    w = weekly_last(s, pd.Timestamp("2020-01-22"))
    assert list(w.index) == [pd.Timestamp("2020-01-10"), pd.Timestamp("2020-01-17")]


def test_factor_changes_floor_oil():
    lv = pd.DataFrame(
        {"MACRO:DGS10": [1.0, 1.5], "MACRO:BAA10Y": [2.0, 2.0], "MACRO:DCOILWTICO": [10.0, -37.0]}
    )
    f = factor_changes(lv)
    assert f["dy10"].iloc[1] == 0.5 and np.isfinite(f["dlogoil"].iloc[1])


def test_rising_oil_favours_oil_sensitive_sector():
    pit, d, *_ = _world()
    s = MacroSensitivityRotation(IDS, trend_weeks=26, k=1, window=156)
    w = s.target(eod_available_at(d[-1]), pit)
    assert list(w.index) == ["YF:A"]
    assert s.last_scores["YF:A"] > s.last_scores["YF:C"] > s.last_scores["YF:B"]


def test_momentum_proxy_ranks_by_return():
    pit, d, *_ = _world()
    w = MacroSensitivityRotation(IDS, trend_weeks=26, k=1, signal="momentum").target(
        eod_available_at(d[-1]), pit
    )
    assert len(w) == 1


@pytest.mark.parametrize("signal", ["macro", "momentum"])
def test_future_append_invariance(signal):
    pit, d, bars, obs = _world()
    t = d[900]
    s = MacroSensitivityRotation(IDS, trend_weeks=13, k=2, signal=signal)
    full = s.scores(eod_available_at(t), pit)
    # cut by availability (not effective date) so an availability leak would show up
    as_of = eod_available_at(t)
    cut_pit = PITStore(
        bars[bars["available_at"] <= as_of], empty_actions(), obs[obs["available_at"] <= as_of]
    )
    cut = s.scores(eod_available_at(t), cut_pit)
    pd.testing.assert_series_equal(full, cut)


def test_macro_quote_of_decision_day_not_used():
    """A shock to the macro quote dated t (available t+1) must not change the decision at t."""
    pit, d, bars, obs = _world()
    t = d[900]
    o2 = obs.copy()
    o2.loc[o2["effective_at"] == t, "value"] *= 5
    s = MacroSensitivityRotation(IDS, trend_weeks=13, k=2)
    a = s.scores(eod_available_at(t), pit)
    b = s.scores(eod_available_at(t), PITStore(bars, empty_actions(), o2))
    pd.testing.assert_series_equal(a, b)
