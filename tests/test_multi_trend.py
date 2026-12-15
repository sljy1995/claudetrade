import numpy as np
import pandas as pd
import pytest

from claudetrade.backtest.engine import Engine
from claudetrade.data.pit import PITStore
from claudetrade.data.schema import end_of_day_utc, eod_available_at
from claudetrade.strategies.multi_trend import MultiMarketTrend, slot_weights, trend_up
from tests.conftest import empty_actions


def _bars(paths: dict, start="2010-01-04"):
    rows = []
    for sid, c in paths.items():
        d = pd.bdate_range(start, periods=len(c))
        for di, ci in zip(d, c, strict=True):
            rows.append((sid, di, ci, ci, ci, ci, 10**8, eod_available_at(di), "t"))
    return pd.DataFrame(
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


def _obs(dates, rate_pct):
    return pd.DataFrame(
        {
            "security_id": "MACRO:DTB3",
            "field": "value",
            "effective_at": pd.DatetimeIndex(dates),
            "value": float(rate_pct),
            "available_at": [end_of_day_utc(x) for x in dates],
            "source": "t",
        }
    )


def _pit(bars, obs=None):
    if obs is None:
        obs = _obs([], 0.0)
    return PITStore(bars, empty_actions(), obs)


UP = np.linspace(100, 200, 400)
DOWN = np.concatenate([np.linspace(100, 200, 250), np.linspace(200, 120, 150)])


def test_trend_rules():
    r_up = pd.Series(UP).pct_change().dropna()
    r_dn = pd.Series(DOWN).pct_change().dropna()
    assert trend_up(r_up, "sma") and trend_up(r_up, "tsmom")
    assert not trend_up(r_dn, "sma")
    assert not trend_up(r_dn, "tsmom")
    assert trend_up(r_dn.iloc[:50], "sma")  # not enough history -> invested
    with pytest.raises(ValueError):
        trend_up(r_up, "bogus")


def test_tsmom_hurdle_is_cash():
    # +3% over the year but cash paid 5%: risk off
    r = pd.Series(
        np.full(252, 1.03 ** (1 / 252) - 1), index=pd.bdate_range("2010-01-04", periods=252)
    )
    cash = pd.Series(0.05 / 252, index=r.index)
    assert trend_up(r, "tsmom")
    assert not trend_up(r, "tsmom", cash_daily=cash)


def test_target_drops_downtrend_slot_to_cash():
    bars = _bars({"YF:A": UP, "YF:B": DOWN})
    d = pd.bdate_range("2010-01-04", periods=400)
    s = MultiMarketTrend(["YF:A", "YF:B"], signal="sma", weighting="equal")
    w = s.target(eod_available_at(d[-1]), _pit(bars))
    assert dict(w) == {"YF:A": 0.5}


def test_invvol_weights_sum_to_one():
    rng = np.random.default_rng(1)
    r = pd.DataFrame({"a": rng.normal(0, 0.01, 300), "b": rng.normal(0, 0.02, 300)})
    w = slot_weights(r, ["a", "b"], "invvol")
    assert abs(w.sum() - 1) < 1e-12 and w["a"] > 1.8 * w["b"]


@pytest.mark.parametrize("signal", ["sma", "tsmom"])
def test_future_append_invariance(signal):
    rng = np.random.default_rng(5)
    paths = {
        s: 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, 700)) for s in ("YF:A", "YF:B", "YF:C")
    }
    bars = _bars(paths)
    d = pd.bdate_range("2010-01-04", periods=700)
    obs = _obs(d, 2.0)
    t = d[500]
    s = MultiMarketTrend(["YF:A", "YF:B", "YF:C"], signal=signal, weighting="invvol")
    full = s.target(eod_available_at(t), _pit(bars, obs))
    cut = s.target(
        eod_available_at(t), _pit(bars[bars["date"] <= t], obs[obs["effective_at"] <= t])
    )
    pd.testing.assert_series_equal(full, cut)


def test_engine_exposure_follows_trend():
    bars = _bars({"YF:A": UP, "YF:B": DOWN})
    d = pd.bdate_range("2010-01-04", periods=400)
    res = Engine(_pit(bars), rebalance="M").run(
        MultiMarketTrend(["YF:A", "YF:B"], signal="sma"), d[0], d[-1], ids=["YF:A", "YF:B"]
    )
    g = res.daily["gross"]
    assert g.iloc[-1] < 0.6  # B is out by the end
    assert g.iloc[100:240].min() > 0.95  # both in during the joint uptrend
