from datetime import datetime

from liquidex.models import Direction, ReferenceRange, Sweep
from liquidex.trap_verification import evaluate_trap_candle

REFERENCE = ReferenceRange(high=110, low=100, equilibrium=105, formed_at=datetime(2026, 1, 1))
SWEEP = Sweep(direction=Direction.LONG, extreme=99, swept_at=datetime(2026, 1, 1))
SHORT_SWEEP = Sweep(direction=Direction.SHORT, extreme=111, swept_at=datetime(2026, 1, 1))


def test_close_back_inside_confirms_trap(make_candle):
    candle = make_candle(99.5, 102, 99, 101)  # closes above reference.low (100)
    result = evaluate_trap_candle(REFERENCE, SWEEP, candle, outside_streak=0)
    assert result.confirmed is True
    assert result.void_reason is None
    assert result.outside_streak == 0


def test_deeper_close_voids_with_i1(make_candle):
    candle = make_candle(98, 99, 94, 95)  # closes below sweep.extreme (99)
    result = evaluate_trap_candle(REFERENCE, SWEEP, candle, outside_streak=1)
    assert result.confirmed is False
    assert result.void_reason == "I-1"


def test_still_outside_but_not_deeper_is_pending(make_candle):
    candle = make_candle(99, 99.8, 98.5, 99.5)  # outside boundary, not below sweep extreme
    result = evaluate_trap_candle(REFERENCE, SWEEP, candle, outside_streak=0)
    assert result.confirmed is False
    assert result.void_reason is None
    assert result.outside_streak == 1


def test_more_than_three_consecutive_outside_candles_voids_with_i2(make_candle):
    candle = make_candle(99, 99.8, 98.5, 99.5)
    result = evaluate_trap_candle(REFERENCE, SWEEP, candle, outside_streak=3)
    assert result.confirmed is False
    assert result.void_reason == "I-2"
    assert result.outside_streak == 4


def test_bearish_close_back_inside_confirms_trap(make_candle):
    candle = make_candle(110.5, 111, 108, 109)  # closes below reference.high (110)
    result = evaluate_trap_candle(REFERENCE, SHORT_SWEEP, candle, outside_streak=0)
    assert result.confirmed is True
    assert result.void_reason is None


def test_bearish_deeper_close_voids_with_i1(make_candle):
    candle = make_candle(111, 113, 111, 112)  # closes above sweep.extreme (111)
    result = evaluate_trap_candle(REFERENCE, SHORT_SWEEP, candle, outside_streak=1)
    assert result.confirmed is False
    assert result.void_reason == "I-1"
