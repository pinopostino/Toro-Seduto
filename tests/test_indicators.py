"""Tests for toro.quant.indicators.

Every indicator is checked for (a) a known value on a synthetic series,
(b) the exact number of leading NaNs, and (c) no look-ahead: changing future
bars must not change past values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from toro.quant.indicators import (
    atr,
    donchian_high,
    donchian_low,
    efficiency_ratio,
    realized_vol,
    sma,
    tsmom_vote,
)


def _assert_leading_nan(series: pd.Series, expected: int) -> None:
    values = series.to_numpy()
    assert np.isnan(values[:expected]).all()
    if expected < len(values):
        assert not np.isnan(values[expected])
        assert not np.isnan(values[expected:]).any()


def test_sma_known_values() -> None:
    result = sma([1, 2, 3, 4, 5], window=3)
    np.testing.assert_allclose(result.to_numpy(), [np.nan, np.nan, 2.0, 3.0, 4.0], equal_nan=True)
    _assert_leading_nan(result, expected=2)


def test_sma_accepts_numpy_and_preserves_series_index() -> None:
    values = pd.Series([10, 20, 30, 40], index=[5, 6, 7, 8])
    result = sma(values, window=2)
    assert result.index.tolist() == [5, 6, 7, 8]
    np.testing.assert_allclose(result.to_numpy(), [np.nan, 15.0, 25.0, 35.0], equal_nan=True)

    numpy_result = sma(np.array([1.0, 2.0, 3.0]), window=2)
    np.testing.assert_allclose(numpy_result.to_numpy(), [np.nan, 1.5, 2.5], equal_nan=True)


def test_atr_wilder_known_values() -> None:
    high = [10, 12, 13, 15, 14, 16]
    low = [8, 9, 10, 11, 10, 12]
    close = [9, 11, 12, 14, 11, 15]

    result = atr(high, low, close, window=3)

    # TR = [nan, 3, 3, 4, 4, 5]; seed = mean(3, 3, 4) = 10/3.
    expected = [
        np.nan,
        np.nan,
        np.nan,
        10 / 3,
        ((3 - 1) * (10 / 3) + 4) / 3,
        ((3 - 1) * (((3 - 1) * (10 / 3) + 4) / 3) + 5) / 3,
    ]
    np.testing.assert_allclose(result.to_numpy(), expected, rtol=1e-12, equal_nan=True)
    _assert_leading_nan(result, expected=3)


def test_atr_short_series_is_all_nan() -> None:
    result = atr([10, 11], [9, 10], [9.5, 10.5], window=14)
    assert result.isna().all()


def test_donchian_channels_known_values() -> None:
    values = [1, 3, 2, 5, 4, 6]

    high = donchian_high(values, window=3)
    low = donchian_low(values, window=3)

    np.testing.assert_allclose(high.to_numpy(), [np.nan, np.nan, 3, 5, 5, 6], equal_nan=True)
    np.testing.assert_allclose(low.to_numpy(), [np.nan, np.nan, 1, 2, 2, 4], equal_nan=True)
    _assert_leading_nan(high, expected=2)
    _assert_leading_nan(low, expected=2)


def test_realized_vol_annualized_known_value() -> None:
    close = pd.Series([100.0, 110.0, 99.0, 108.9])
    result = realized_vol(close, window=2, periods_per_year=252)

    first_window = np.std([np.log(1.1), np.log(0.9)], ddof=1) * np.sqrt(252)
    second_window = np.std([np.log(0.9), np.log(1.1)], ddof=1) * np.sqrt(252)
    np.testing.assert_allclose(
        result.to_numpy(),
        [np.nan, np.nan, first_window, second_window],
        rtol=1e-12,
        equal_nan=True,
    )
    _assert_leading_nan(result, expected=2)


def test_realized_vol_constant_returns_is_zero() -> None:
    close = pd.Series(100.0 * 1.01 ** np.arange(10))
    result = realized_vol(close, window=3)
    _assert_leading_nan(result, expected=3)
    np.testing.assert_allclose(result.iloc[3:].to_numpy(), 0.0, atol=1e-12)


def test_efficiency_ratio_known_values() -> None:
    straight = efficiency_ratio([1, 2, 3, 4, 5], window=3)
    assert straight.iloc[3] == pytest.approx(1.0)
    assert straight.iloc[4] == pytest.approx(1.0)
    _assert_leading_nan(straight, expected=3)

    # At index 3: |4 - 1| / (|1-3| + |3-2| + |2-4|) = 3 / 5.
    choppy = efficiency_ratio([1, 3, 2, 4, 3], window=3)
    assert choppy.iloc[3] == pytest.approx(3 / 5)


def test_efficiency_ratio_flat_series_is_nan() -> None:
    result = efficiency_ratio([5, 5, 5, 5], window=2)
    assert result.iloc[2:].isna().all()


def test_tsmom_vote_monotonic_series() -> None:
    up = tsmom_vote(np.arange(1, 11, dtype=float), lookbacks=(2, 3))
    _assert_leading_nan(up, expected=3)
    np.testing.assert_allclose(up.iloc[3:].to_numpy(), 1.0)

    down = tsmom_vote(np.arange(10, 0, -1, dtype=float), lookbacks=(2, 3))
    _assert_leading_nan(down, expected=3)
    np.testing.assert_allclose(down.iloc[3:].to_numpy(), -1.0)


def test_tsmom_vote_equal_weight_signs() -> None:
    # lookbacks (1, 2): at t=3 the votes are +1 and 0 -> mean -0.5.
    result = tsmom_vote([1, 2, 3, 2, 4, 5], lookbacks=(1, 2))
    np.testing.assert_allclose(
        result.to_numpy(),
        [np.nan, np.nan, 1.0, -0.5, 1.0, 1.0],
        equal_nan=True,
    )
    _assert_leading_nan(result, expected=2)


def test_tsmom_vote_converts_days_to_bars() -> None:
    close = [1, 2, 3, 4]
    result = tsmom_vote(close, lookbacks=(1,), bars_per_day=2)
    np.testing.assert_allclose(result.to_numpy(), [np.nan, np.nan, 1.0, 1.0], equal_nan=True)


def test_tsmom_vote_rejects_invalid_input() -> None:
    with pytest.raises(ValueError):
        tsmom_vote([1, 2, 3], lookbacks=())
    with pytest.raises(ValueError):
        tsmom_vote([1, 2, 3], bars_per_day=0)


@pytest.mark.parametrize("window", [1, 5, 20])
def test_indicators_leave_input_unchanged(window: int) -> None:
    close = pd.Series(np.linspace(100, 120, 40))
    original = close.copy()
    sma(close, window)
    donchian_high(close, window)
    donchian_low(close, window)
    realized_vol(close, window)
    efficiency_ratio(close, window)
    tsmom_vote(close, lookbacks=(1, window))
    pd.testing.assert_series_equal(close, original)


def test_no_lookahead_future_values_do_not_change_past() -> None:
    n = 200
    cutoff = 150
    rng = np.random.default_rng(7)
    close = pd.Series(100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, n))))
    high = close + 1.0 + rng.random(n)
    low = close - 1.0 - rng.random(n)

    modified_close = close.copy()
    modified_high = high.copy()
    modified_low = low.copy()
    modified_close.iloc[cutoff + 1 :] *= 3.0
    modified_high.iloc[cutoff + 1 :] *= 3.0
    modified_low.iloc[cutoff + 1 :] *= 3.0

    def assert_same_past(original: pd.Series, changed: pd.Series) -> None:
        np.testing.assert_allclose(
            original.iloc[: cutoff + 1].to_numpy(),
            changed.iloc[: cutoff + 1].to_numpy(),
            rtol=0,
            atol=0,
            equal_nan=True,
        )

    assert_same_past(sma(close, 20), sma(modified_close, 20))
    assert_same_past(
        atr(high, low, close, 14),
        atr(modified_high, modified_low, modified_close, 14),
    )
    assert_same_past(donchian_high(high, 20), donchian_high(modified_high, 20))
    assert_same_past(donchian_low(low, 20), donchian_low(modified_low, 20))
    assert_same_past(realized_vol(close, 20), realized_vol(modified_close, 20))
    assert_same_past(efficiency_ratio(close, 20), efficiency_ratio(modified_close, 20))
    # Default config lookbacks (20, 60, 120 days) on daily bars.
    assert_same_past(tsmom_vote(close), tsmom_vote(modified_close))


def test_default_nan_warmup_matches_windows() -> None:
    close = pd.Series(np.linspace(100, 200, 300))

    assert sma(close, 20).isna().sum() == 19
    assert atr(close + 1, close - 1, close, 14).isna().sum() == 14
    assert donchian_high(close, 20).isna().sum() == 19
    assert donchian_low(close, 20).isna().sum() == 19
    assert realized_vol(close, 20).isna().sum() == 20
    assert efficiency_ratio(close, 20).isna().sum() == 20
    assert tsmom_vote(close).isna().sum() == 120
