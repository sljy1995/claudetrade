"""Pricing checks for the announcement study (offline; no market data needed)."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

P = Path(__file__).parents[1] / "research/studies/announcements/pricing.py"
spec = importlib.util.spec_from_file_location("ann_pricing", P)
pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pr)
ROW = dict(spx=7000.0, vix1d=15.0, vix9d=16.0, vix=18.0, vix3m=20.0, irx=4.0, gap=1)


def test_put_call_parity():
    t, r = 30 / 365, 0.04
    c, p = (pr.price(ROW, 7100, cp, 30, 21) for cp in "CP")
    assert c - p == pytest.approx(7000 * np.exp(-pr.Q * t) - 7100 * np.exp(-r * t), abs=1e-6)


def test_total_variance_hits_vix_points():
    assert pr.total_var(ROW, 30) == pytest.approx(0.18**2 * 30 / 365)
    assert pr.total_var(ROW, 1) == pytest.approx(0.15**2 / 252)
    assert pr.total_var(ROW | {"gap": 3}, 3) == pytest.approx(
        0.15**2 / 252
    )  # weekend adds no session


def test_downside_strikes_are_richer():
    assert pr.smile(-1.5, 21) > pr.smile(0.0, 21) > pr.smile(1.0, 21)
