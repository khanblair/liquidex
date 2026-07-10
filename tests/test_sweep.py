from datetime import datetime

from liquidex.models import Direction, ReferenceRange
from liquidex.sweep import detect_sweep

REFERENCE = ReferenceRange(high=110, low=100, equilibrium=105, formed_at=datetime(2026, 1, 1))


def test_detects_bullish_sweep_of_low(make_candle):
    candle = make_candle(101, 105, 99, 102)
    sweep = detect_sweep(REFERENCE, candle)
    assert sweep is not None
    assert sweep.direction is Direction.LONG
    assert sweep.extreme == 99


def test_detects_bearish_sweep_of_high(make_candle):
    candle = make_candle(105, 111, 101, 104)
    sweep = detect_sweep(REFERENCE, candle)
    assert sweep is not None
    assert sweep.direction is Direction.SHORT
    assert sweep.extreme == 111


def test_no_sweep_when_candle_stays_inside(make_candle):
    candle = make_candle(102, 108, 101, 105)
    assert detect_sweep(REFERENCE, candle) is None


def test_no_sweep_when_both_extremes_pierced(make_candle):
    candle = make_candle(105, 111, 99, 105)
    assert detect_sweep(REFERENCE, candle) is None
