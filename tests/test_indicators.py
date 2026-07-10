import pytest

from liquidex.indicators import average_true_range


def test_average_true_range_computes_sma_of_true_ranges(make_candle):
    candles = [
        make_candle(100, 101, 99, 100.5, minutes=0),
        make_candle(100.5, 101.5, 99.5, 100.8, minutes=1),
        make_candle(100.8, 101.8, 99.8, 101.0, minutes=2),
        make_candle(101.0, 104.0, 101.0, 103.0, minutes=3),
    ]
    assert average_true_range(candles, period=3) == pytest.approx((2 + 2 + 3) / 3)


def test_average_true_range_requires_period_plus_one_candles(make_candle):
    candles = [make_candle(100, 101, 99, 100, minutes=i) for i in range(3)]
    with pytest.raises(ValueError):
        average_true_range(candles, period=3)


def test_average_true_range_rejects_non_positive_period(make_candle):
    candles = [make_candle(100, 101, 99, 100, minutes=i) for i in range(5)]
    with pytest.raises(ValueError):
        average_true_range(candles, period=0)
