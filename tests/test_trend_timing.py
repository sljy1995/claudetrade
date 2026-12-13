import numpy as np
import pandas as pd

from claudetrade.data.pit import PITStore
from claudetrade.data.schema import end_of_day_utc, eod_available_at
from claudetrade.strategies.trend_timing import TrendTiming, macro_bad, price_bad
from tests.conftest import empty_actions


def _bars(closes, sid="YF:SPY", start="2010-01-04"):
    d = pd.bdate_range(start, periods=len(closes))
    c = np.asarray(closes, float)
    return pd.DataFrame(
        {
            "security_id": sid,
            "date": d,
            "open": c,
            "high": c,
            "low": c,
            "close": c,
            "volume": 10**9,
            "available_at": [eod_available_at(x) for x in d],
            "source": "t",
        }
    )


def _obs(sid, eff, vals, avail):
    return pd.DataFrame(
        {
            "security_id": sid,
            "field": "value",
            "effective_at": pd.to_datetime(eff),
            "value": vals,
            "available_at": [end_of_day_utc(a) for a in avail],
            "source": "t",
        }
    )


def _empty_obs():
    return _obs("X", [], [], [])


def _pit(bars, obs=None):
    return PITStore(bars, empty_actions(), obs if obs is not None else _empty_obs())


def test_price_and_macro_rules():
    assert price_bad(pd.Series([1.0, 2.0, 3.0]), 3) is False
    assert price_bad(pd.Series([3.0, 2.0, 1.0]), 3) is True
    assert price_bad(pd.Series([1.0, 2.0]), 3) is None
    assert macro_bad(pd.Series([4.0, 4.0, 5.0]), 3) is True
    assert macro_bad(pd.Series([5.0, 5.0, 4.0]), 3) is False


def test_goes_to_cash_below_sma_and_back():
    up = np.linspace(100, 200, 250)
    down = np.linspace(200, 120, 60)
    b = _bars(np.concatenate([up, down]))
    pit = _pit(b)
    s = TrendTiming({"YF:SPY": 1.0}, sma=200)
    d = pd.DatetimeIndex(b["date"])
    assert s.target(eod_available_at(d[249]), pit).sum() == 1.0
    assert s.target(eod_available_at(d[-1]), pit).empty


def test_future_append_invariance():
    rng = np.random.default_rng(1)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 400)))
    full = _bars(c)
    cut = full.iloc[:300]
    d = pd.DatetimeIndex(full["date"])
    for i in (220, 260, 299):
        a = TrendTiming({"YF:SPY": 1.0}, sma=200).risk_off(eod_available_at(d[i]), _pit(full))
        b = TrendTiming({"YF:SPY": 1.0}, sma=200).risk_off(eod_available_at(d[i]), _pit(cut))
        assert a == b


def test_macro_uses_vintage_known_at_decision():
    # Price trend is bad at the end. UNRATE for the latest month is first released low
    # (no confirmation) and revised up a month later; the decision must use the first print.
    c = np.concatenate([np.linspace(100, 200, 250), np.linspace(200, 150, 30)])
    b = _bars(c)
    d = pd.DatetimeIndex(b["date"])
    months = pd.date_range("2009-01-01", periods=12, freq="MS").append(
        pd.DatetimeIndex([d[-1].replace(day=1) - pd.offsets.MonthBegin(1)])
    )
    vals = [5.0] * 12 + [4.0]
    avail = [m + pd.Timedelta(days=35) for m in months[:-1]] + [d[-5]]
    obs = _obs("MACRO:UNRATE", months, vals, avail)
    revised = _obs("MACRO:UNRATE", [months[-1]], [6.0], [d[-1] + pd.Timedelta(days=10)])
    pit = _pit(b, pd.concat([obs, revised], ignore_index=True))
    s = TrendTiming({"YF:SPY": 1.0}, sma=200, macro="unrate")
    assert s.risk_off(eod_available_at(d[-1]), pit) is False  # first print 4.0 < mean
    assert s.last_state["price_bad"] is True
    assert s.last_state["macro_bad"] is False


def test_macro_decision_invariant_to_truncating_future_observations():
    """Truncation test: dropping every bar and observation published after as_of must not
    change the decision (RESEARCH.md §1; S001 critic finding 9)."""
    rng = np.random.default_rng(5)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, 500)))
    b = _bars(c)
    d = pd.DatetimeIndex(b["date"])
    months = pd.date_range("2009-01-01", d[-1], freq="MS")
    vals = 5 + np.cumsum(rng.normal(0, 0.2, len(months)))
    obs = _obs("MACRO:UNRATE", months, vals, [m + pd.Timedelta(days=36) for m in months])
    full = _pit(b, obs)
    for i in range(210, 500, 17):
        as_of = eod_available_at(d[i])
        cut = _pit(b[b["available_at"] <= as_of], obs[obs["available_at"] <= as_of])
        s1 = TrendTiming({"YF:SPY": 1.0}, macro="unrate")
        s2 = TrendTiming({"YF:SPY": 1.0}, macro="unrate")
        assert s1.risk_off(as_of, full) == s2.risk_off(as_of, cut)
        assert s1.last_state == s2.last_state
