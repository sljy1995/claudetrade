"""Crypto sleeve (S008): UTC bar conversion, availability, 365-day accrual, percentage
commissions, eligibility, and leakage checks for the crypto trend rule."""

import json

import numpy as np
import pandas as pd
import pytest

from claudetrade.backtest import neff
from claudetrade.backtest.costs import IBKR_CRYPTO, CostModel
from claudetrade.backtest.engine import Engine
from claudetrade.data.pit import PITStore
from claudetrade.data.schema import end_of_day_utc, eod_available_at
from claudetrade.data.sources.yahoo import crypto_available_at, from_yfinance_crypto_history
from claudetrade.data.validate import validate_bars
from claudetrade.strategies.multi_trend import MultiMarketTrend
from tests.conftest import empty_actions


def _hist(n=10, start="2020-01-01", price=100.0, step=1.0):
    idx = pd.date_range(start, periods=n, freq="D", tz="UTC")
    c = price + step * np.arange(n)
    return pd.DataFrame(
        {
            "Open": c - 0.5,
            "High": c + 1,
            "Low": c - 1,
            "Close": c,
            "Volume": c * 1000.0,  # USD volume = 1000 coins
            "Dividends": 0.0,
            "Stock Splits": 0.0,
        },
        index=idx,
    )


def test_crypto_bars_keep_utc_date_and_close_availability():
    bars, acts = from_yfinance_crypto_history(
        "BTC-USD", _hist(), last_complete=pd.Timestamp("2020-01-10")
    )
    assert bars["date"].iloc[0] == pd.Timestamp("2020-01-01")  # not shifted to Dec 31
    # bar for UTC day D closes at D+1 00:00 UTC
    assert bars["available_at"].iloc[0] == pd.Timestamp("2020-01-02 00:15", tz="UTC")
    assert (bars["volume"] == 1000).all()  # USD volume converted to coin units
    assert acts.empty
    assert not [i for i in validate_bars(bars) if i.severity == "error"]


def test_crypto_drops_incomplete_bar():
    bars, _ = from_yfinance_crypto_history(
        "BTC-USD", _hist(), last_complete=pd.Timestamp("2020-01-08")
    )
    assert bars["date"].max() == pd.Timestamp("2020-01-08")


def test_crypto_requires_tz_aware_index():
    h = _hist()
    h.index = h.index.tz_localize(None)
    with pytest.raises(ValueError):
        from_yfinance_crypto_history("BTC-USD", h)


def test_engine_decision_cannot_see_same_day_crypto_bar():
    """The engine decides at eod_available_at(D) (New York close), before D's UTC close."""
    d = pd.Timestamp("2020-01-05")
    assert eod_available_at(d) < crypto_available_at(d)
    assert eod_available_at(d) > crypto_available_at(d - pd.Timedelta(days=1))


def _crypto_bars(paths: dict, start="2019-01-01"):
    rows = []
    for sid, c in paths.items():
        d = pd.date_range(start, periods=len(c), freq="D")
        for di, ci in zip(d, c, strict=True):
            rows.append((sid, di, ci, ci, ci, ci, 10**9, crypto_available_at(di), "t"))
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
            "available_at": pd.to_datetime([end_of_day_utc(x) for x in dates], utc=True),
            "source": "t",
        }
    )


def _strat(**kw):
    return MultiMarketTrend(
        ["C:A", "C:B"],
        signal=kw.pop("signal", "tsmom"),
        lookback=kw.pop("lookback", 28),
        vol_window=90,
        periods_per_year=365,
        min_history=90,
        **kw,
    )


def test_engine_accrues_cash_over_365_days():
    bars = _crypto_bars({"C:A": np.full(366, 100.0)})
    dates = pd.date_range("2019-01-01", periods=366, freq="D")
    rate = pd.Series(0.05, index=dates)
    pit = PITStore(bars, empty_actions(), _obs([], 0.0))

    class Cash:
        def target(self, as_of, pit):
            return pd.Series(dtype=float)

    res = Engine(pit, cash_rate=rate, periods_per_year=365).run(Cash(), dates[0], dates[-1])
    total = res.daily["nav"].iloc[-1] / res.daily["nav"].iloc[0] - 1
    assert total == pytest.approx(np.expm1(365 * np.log1p(0.05 / 365)), rel=1e-9)


def test_percentage_commission():
    c = IBKR_CRYPTO.commission(2.0, 50_000.0)
    assert c == pytest.approx(100_000 * 18e-4)
    assert CostModel().commission(100, 10.0) == pytest.approx(0.35)  # equity default unchanged


def test_min_history_eligibility():
    up = np.linspace(100, 200, 200)
    late = np.linspace(100, 200, 80)  # only 80 days of history at the end
    bars = pd.concat([_crypto_bars({"C:A": up}), _crypto_bars({"C:B": late}, start="2019-05-01")])
    pit = PITStore(bars, empty_actions(), _obs([], 0.0))
    as_of = eod_available_at(pd.Timestamp("2019-07-19"))
    w = _strat().target(as_of, pit)
    assert list(w.index) == ["C:A"] and w["C:A"] == pytest.approx(1.0)
    # with a lookback longer than min_history, eligibility waits for the lookback
    w2 = _strat(lookback=150).target(eod_available_at(pd.Timestamp("2019-07-19")), pit)
    assert "C:B" not in w2.index


def test_future_append_invariance_and_same_day_blindness():
    rng = np.random.default_rng(3)
    a = 100 * np.exp(np.cumsum(rng.normal(0.002, 0.03, 300)))
    b = 50 * np.exp(np.cumsum(rng.normal(-0.001, 0.03, 300)))
    full = _crypto_bars({"C:A": a, "C:B": b})
    d = pd.Timestamp("2019-09-01")
    as_of = eod_available_at(d)
    w_full = _strat().target(as_of, PITStore(full, empty_actions(), _obs([], 0.0)))
    cut = full[full["date"] < d]  # drop bar D and everything after
    w_cut = _strat().target(as_of, PITStore(cut, empty_actions(), _obs([], 0.0)))
    pd.testing.assert_series_equal(w_full.sort_index(), w_cut.sort_index())
    # a crash on day D itself must not change the decision taken on D
    shocked = full.copy()
    m = shocked["date"] >= d
    shocked.loc[m, ["open", "high", "low", "close"]] *= 0.01
    w_shock = _strat().target(as_of, PITStore(shocked, empty_actions(), _obs([], 0.0)))
    pd.testing.assert_series_equal(w_full.sort_index(), w_shock.sort_index())


def test_cash_hurdle_uses_365_day_accrual():
    bars = _crypto_bars({"C:A": np.linspace(100, 100.25, 200)})
    dates = pd.date_range("2018-12-01", "2019-07-31", freq="B")
    obs = _obs(dates, 5.0)  # 5% T-bill
    pit = PITStore(bars, empty_actions(), obs)
    as_of = eod_available_at(pd.Timestamp("2019-07-19"))
    # 28-day coin return ≈ 0.035%; 28 days of 5%/365 ≈ 0.38% → off
    assert _strat().target(as_of, pit).empty


def test_neff_fails_loudly_on_unmapped_strategy(tmp_path):
    p = tmp_path / "r.parquet"
    pd.DataFrame({"path_0": [0.0, 0.01]}, index=pd.date_range("2020-01-01", periods=2)).to_parquet(
        p
    )
    rows = [
        {
            "strategy": "S999",
            "tag": "grid",
            "status": "ok",
            "params": {"x": 1},
            "returns_path": str(p),
        }
    ]
    with pytest.raises(neff.UnmappedStrategyError):
        neff.active_residuals(rows, pd.Series(dtype=float))
    assert neff.active_residuals(rows, pd.Series(dtype=float), require=False) == {}


def test_neff_maps_every_logged_strategy():
    rows = neff.load_trials()
    missing = [s for s in neff.grid_strategies(rows) if s not in neff.BENCHMARKS]
    assert not missing, f"add {missing} to neff.BENCHMARKS"


def test_neff_weekly_matrix_aligns_calendars():
    eq = pd.Series(0.001, index=pd.bdate_range("2020-01-06", periods=20))
    cr = pd.Series(0.001, index=pd.date_range("2020-01-04", periods=28, freq="D"))
    W = neff.weekly_active_matrix({"eq": eq, "cr": cr})
    assert list(W.columns) == ["eq", "cr"] and len(W) == 4
    assert json.dumps(list(W.sum().round(6)))  # finite
