import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore
from claudetrade.data.schema import eod_available_at
from claudetrade.data.universe import Universe
from claudetrade.strategies.momentum import (
    SKIP,
    RiskAdjustedMomentum,
    cap_weights,
    momentum_scores,
)
from tests.conftest import empty_actions, make_bars


def _pit(bars):
    obs = pd.DataFrame(
        columns=["security_id", "field", "effective_at", "value", "available_at", "source"]
    )
    return PITStore(bars, empty_actions(), obs)


def _universe(ids):
    df = pd.DataFrame({"security_id": ids, "start": pd.Timestamp("2000-01-01"), "end": pd.NaT})
    return Universe("t", df, False)


def test_scores_skip_last_month():
    idx = pd.bdate_range("2024-01-01", periods=60)
    r = pd.DataFrame({"A": 0.0, "B": 0.0}, index=idx)
    r.iloc[-SKIP:, 0] = 0.05  # A's gains are all in the skipped month
    r.iloc[-SKIP - 5 : -SKIP, 1] = 0.01
    s = momentum_scores(r, lookback=30, risk_adjusted=False)
    assert s["A"] == 0.0
    assert s["B"] > 0.0


def test_scores_need_full_window():
    idx = pd.bdate_range("2024-01-01", periods=60)
    r = pd.DataFrame({"A": 0.001, "B": 0.001}, index=idx)
    r.iloc[10, 1] = np.nan
    assert list(momentum_scores(r, lookback=30).index) == ["A"]


def test_cap_weights_respects_caps_and_never_levers():
    w = pd.Series([0.5, 0.2, 0.1, 0.1, 0.05, 0.05], index=list("abcdef"))
    g = pd.Series(dict(a="X", b="X", c="Y", d="Y", e="Z", f="Z"))
    out = cap_weights(w, g, name_cap=0.25, group_cap=0.4)
    assert out.max() <= 0.25 + 1e-9
    assert out.groupby(g).sum().max() <= 0.4 + 1e-9
    assert out.sum() <= 1 + 1e-9
    assert (out >= 0).all()


def test_cap_weights_leaves_cash_when_infeasible():
    w = pd.Series([0.5, 0.5], index=["a", "b"])
    out = cap_weights(w, None, name_cap=0.1, group_cap=1.0)
    assert np.isclose(out.sum(), 0.2)


def test_target_invariant_to_appending_future_data():
    ids = [f"S{i}" for i in range(12)]
    bars = make_bars(ids=ids, start="2020-01-01", periods=400, seed=3)
    dates = sorted(bars["date"].unique())
    nonempty = 0
    for gate in (False, True):
        strat = RiskAdjustedMomentum(_universe(ids), lookback=126, top_q=0.25, gate=gate)
        for k in (220, 280, 330, 380):
            d = pd.Timestamp(dates[k])
            full = strat.target(eod_available_at(d), _pit(bars))
            trunc = strat.target(eod_available_at(d), _pit(bars[bars["date"] <= d]))
            nonempty += len(full) > 0
            pd.testing.assert_series_equal(full.sort_index(), trunc.sort_index())
    assert nonempty >= 4


def test_future_shock_does_not_change_today():
    ids = [f"S{i}" for i in range(12)]
    bars = make_bars(ids=ids, start="2020-01-01", periods=400, seed=4)
    dates = sorted(bars["date"].unique())
    d = pd.Timestamp(dates[300])
    shocked = bars.copy()
    m = (shocked["security_id"] == "S0") & (shocked["date"] > d)
    shocked.loc[m, ["open", "high", "low", "close"]] *= 10
    strat = RiskAdjustedMomentum(_universe(ids), lookback=126, top_q=0.25)
    a = strat.target(eod_available_at(d), _pit(bars))
    b = strat.target(eod_available_at(d), _pit(shocked))
    pd.testing.assert_series_equal(a.sort_index(), b.sort_index())


def test_gate_goes_to_cash_in_downtrend():
    idx = pd.bdate_range("2020-01-01", periods=300)
    r = pd.DataFrame({"A": 0.001, "B": 0.001}, index=idx)
    r.iloc[-40:] = -0.01
    assert not RiskAdjustedMomentum.trend_on(r)
    assert RiskAdjustedMomentum.trend_on(r.iloc[:-40])
