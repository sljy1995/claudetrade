import numpy as np
import pandas as pd
import pytest

from claudetrade.data.schema import eod_available_at
from claudetrade.strategies.xs_momentum import CrossSectionalMomentum, momentum_scores, top_n
from tests.test_multi_trend import _bars, _pit


def test_scores_skip_recent_month():
    d = pd.bdate_range("2010-01-04", periods=300)
    r = pd.DataFrame({"a": 0.0, "b": 0.0}, index=d)
    r.iloc[-10:, 0] = 0.05  # a's gain is in the skipped month
    r.iloc[-100, 1] = 0.10  # b's gain is inside the window
    s = momentum_scores(r, 252, 21)
    assert s["a"] == pytest.approx(0.0) and s["b"] == pytest.approx(0.10)


def test_top_n_ties_by_id():
    assert top_n(pd.Series({"z": 1.0, "a": 1.0, "m": 2.0}), 2) == ["m", "a"]


def test_target_holds_winners():
    up = np.linspace(100, 200, 400)
    flat = np.full(400, 100.0)
    down = np.linspace(200, 100, 400)
    bars = _bars({"YF:A": up, "YF:B": flat, "YF:C": down})
    d = pd.bdate_range("2010-01-04", periods=400)
    s = CrossSectionalMomentum(["YF:A", "YF:B", "YF:C"], lookback=252, skip=21, n=2)
    assert dict(s.target(eod_available_at(d[-1]), _pit(bars))) == {"YF:A": 0.5, "YF:B": 0.5}


def test_future_append_invariance():
    rng = np.random.default_rng(9)
    ids = [f"YF:{c}" for c in "ABCDE"]
    bars = _bars({i: 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, 700)) for i in ids})
    d = pd.bdate_range("2010-01-04", periods=700)
    s = CrossSectionalMomentum(ids, lookback=252, skip=21, n=2)
    for t in (d[400], d[550]):
        full = s.target(eod_available_at(t), _pit(bars))
        cut = s.target(eod_available_at(t), _pit(bars[bars["date"] <= t]))
        pd.testing.assert_series_equal(full, cut)


def test_bad_params():
    with pytest.raises(ValueError):
        CrossSectionalMomentum(["YF:A"], lookback=21, skip=21)


def test_pit_beta_active_uses_only_past_beta():
    from claudetrade.backtest.s005 import pit_beta_active

    rng = np.random.default_rng(2)
    d = pd.bdate_range("2010-01-04", periods=1500)
    m = pd.Series(rng.normal(0.0004, 0.01, len(d)), index=d)
    c = pd.Series(0.0, index=d)
    r = 0.0002 + 0.5 * m + pd.Series(rng.normal(0, 0.003, len(d)), index=d)
    a = pit_beta_active(r, m, c)
    assert abs(a.mean() - 0.0002) < 0.0002
    # changing the last day's returns must not change earlier residuals
    r2 = r.copy()
    r2.iloc[-1] += 0.5
    b = pit_beta_active(r2, m, c)
    pd.testing.assert_series_equal(a.iloc[:-1], b.iloc[:-1])
