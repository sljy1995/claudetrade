import numpy as np
import pandas as pd
import pytest

from claudetrade.data.schema import eod_available_at
from claudetrade.strategies.reversal import ShortTermReversal, reversal_scores, top_n
from tests.test_multi_trend import _bars, _pit


def test_scores_skip_last_day_and_scale_by_vol():
    d = pd.bdate_range("2010-01-04", periods=100)
    rng = np.random.default_rng(1)
    r = pd.DataFrame({"a": rng.normal(0, 0.01, 100), "b": rng.normal(0, 0.02, 100)}, index=d)
    r.iloc[-6:-1] = 0.0
    r.iloc[-1, 0] = -0.2  # a's big drop is on the skipped last day
    r.iloc[-3, 1] = -0.05  # b's drop is inside the 5-day window
    s = reversal_scores(r, 5)
    assert s["a"] == pytest.approx(0.0)
    sig_b = np.std(r["b"].to_numpy()[-63:], ddof=1)
    assert s["b"] == pytest.approx(0.05 / (sig_b * np.sqrt(5)))


def test_needs_history():
    r = pd.DataFrame({"a": np.zeros(60) + 0.001}, index=pd.bdate_range("2010-01-04", periods=60))
    assert reversal_scores(r, 5).empty


def test_top_n_ties_by_id():
    assert top_n(pd.Series({"z": 1.0, "a": 1.0, "m": 2.0}), 2) == ["m", "a"]


def test_target_buys_losers():
    rng = np.random.default_rng(3)
    n = 200
    base = {k: 100 * np.cumprod(1 + rng.normal(0, 0.01, n)) for k in "ABC"}
    base["A"][-6:] *= 0.85  # A fell over the last week (before the skipped day)
    base["C"][-6:] *= 1.15  # C rose
    bars = _bars({f"YF:{k}": v for k, v in base.items()})
    d = pd.bdate_range("2010-01-04", periods=n)
    s = ShortTermReversal(["YF:A", "YF:B", "YF:C"], lookback=5, n=1)
    assert dict(s.target(eod_available_at(d[-1]), _pit(bars))) == {"YF:A": 1.0}


def test_future_append_invariance():
    rng = np.random.default_rng(9)
    ids = [f"YF:{c}" for c in "ABCDE"]
    bars = _bars({i: 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, 400)) for i in ids})
    d = pd.bdate_range("2010-01-04", periods=400)
    s = ShortTermReversal(ids, lookback=21, n=2)
    for t in (d[150], d[300]):
        full = s.target(eod_available_at(t), _pit(bars))
        cut = s.target(eod_available_at(t), _pit(bars[bars["date"] <= t]))
        pd.testing.assert_series_equal(full, cut)


def test_bad_params():
    with pytest.raises(ValueError):
        ShortTermReversal(["YF:A"], lookback=0)
