"""Tests for toro.quant.sizing."""

from __future__ import annotations

import pytest

from toro.quant.sizing import risk_to_lots, vol_target_scale


def test_risk_to_lots_known_value() -> None:
    # 1% of 10,000 = 100 risk; 100 ticks * 1.0 = 100 per lot -> 1 lot.
    lots = risk_to_lots(
        equity=10_000,
        risk_pct=1.0,
        entry=1.1000,
        stop=1.0900,
        tick_size=0.0001,
        tick_value=1.0,
        volume_min=0.01,
        volume_step=0.01,
        volume_max=100.0,
    )
    assert lots == pytest.approx(1.0)


def test_risk_pct_is_in_percentage_points() -> None:
    # config/risk.yaml uses 0.5 for 0.5% of equity.
    lots = risk_to_lots(
        equity=10_000,
        risk_pct=0.5,
        entry=100.0,
        stop=99.0,
        tick_size=0.01,
        tick_value=1.0,
        volume_min=0.01,
        volume_step=0.01,
        volume_max=100.0,
    )
    assert lots == pytest.approx(0.5)


def test_lot_rounding_is_always_floor() -> None:
    # Risk 10 / (3 ticks * 1.0) = 3.333... lots -> floor at 0.1 step = 3.3.
    lots = risk_to_lots(
        equity=1_000,
        risk_pct=1.0,
        entry=1.03,
        stop=1.00,
        tick_size=0.01,
        tick_value=1.0,
        volume_min=0.01,
        volume_step=0.1,
        volume_max=100.0,
    )
    assert lots == pytest.approx(3.3)


def test_below_volume_min_returns_zero() -> None:
    lots = risk_to_lots(
        equity=100,
        risk_pct=1.0,
        entry=100.0,
        stop=99.0,
        tick_size=0.01,
        tick_value=1.0,
        volume_min=0.1,
        volume_step=0.01,
        volume_max=100.0,
    )
    # Raw size is 1 / 100 ticks = 0.01 lot, below the 0.10 minimum.
    assert lots == 0.0


def test_volume_max_caps_and_stays_on_step() -> None:
    lots = risk_to_lots(
        equity=1_000_000,
        risk_pct=10.0,
        entry=100.0,
        stop=99.0,
        tick_size=0.01,
        tick_value=1.0,
        volume_min=0.01,
        volume_step=0.1,
        volume_max=0.25,
    )
    # The cap is floored to the 0.1 step, never rounded up to 0.25.
    assert lots == pytest.approx(0.2)


def test_zero_stop_distance_returns_zero() -> None:
    lots = risk_to_lots(
        equity=10_000,
        risk_pct=1.0,
        entry=100.0,
        stop=100.0,
        tick_size=0.01,
        tick_value=1.0,
        volume_min=0.01,
        volume_step=0.01,
        volume_max=100.0,
    )
    assert lots == 0.0


def test_vol_target_scale_known_value() -> None:
    assert vol_target_scale(realized_vol=0.10, target_vol=0.20, cap=3.0) == pytest.approx(2.0)
    assert vol_target_scale(realized_vol=0.40, target_vol=0.20, cap=3.0) == pytest.approx(0.5)


def test_vol_target_scale_is_capped() -> None:
    assert vol_target_scale(realized_vol=0.05, target_vol=0.20, cap=1.5) == pytest.approx(1.5)


def test_vol_target_scale_fails_safe_on_invalid_vol() -> None:
    assert vol_target_scale(realized_vol=0.0, target_vol=0.20, cap=2.0) == 0.0
    assert vol_target_scale(realized_vol=-0.10, target_vol=0.20, cap=2.0) == 0.0
    assert vol_target_scale(realized_vol=float("nan"), target_vol=0.20, cap=2.0) == 0.0
