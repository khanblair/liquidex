from datetime import datetime

from liquidex.ltf_structure import detect_structure_shift, retested_sweep_extreme
from liquidex.models import Direction, Sweep


def test_detects_bullish_structure_shift_with_fvg(make_candle):
    candle_before = make_candle(100, 100.5, 99.5, 100.2, minutes=0)
    displacement = make_candle(100.2, 103.2, 100.0, 103.0, minutes=1)  # body=2.8
    candle_after = make_candle(103.0, 103.5, 101.5, 103.2, minutes=2)

    shift = detect_structure_shift(
        candle_before, displacement, candle_after,
        direction=Direction.LONG, swing_level=101, atr=2, displacement_multiplier=1.0,
    )
    assert shift is not None
    assert shift.direction is Direction.LONG
    assert shift.fvg_low == 100.5  # candle_before.high
    assert shift.fvg_high == 101.5  # candle_after.low


def test_no_shift_when_atr_is_none_regardless_of_displacement_quality(make_candle):
    """``atr=None`` (insufficient trailing history) must always withhold, even for a
    displacement candle that would otherwise clearly pass -- a wide-bodied, clean-FVG
    candle must not be trivially accepted just because ATR couldn't be computed yet."""
    candle_before = make_candle(100, 100.5, 99.5, 100.2, minutes=0)
    displacement = make_candle(100.2, 103.2, 100.0, 103.0, minutes=1)  # body=2.8, clean FVG
    candle_after = make_candle(103.0, 103.5, 101.5, 103.2, minutes=2)

    shift = detect_structure_shift(
        candle_before, displacement, candle_after,
        direction=Direction.LONG, swing_level=101, atr=None, displacement_multiplier=1.0,
    )
    assert shift is None


def test_no_shift_when_structure_not_broken(make_candle):
    candle_before = make_candle(100, 100.5, 99.5, 100.2, minutes=0)
    displacement = make_candle(100.2, 100.9, 100.0, 100.8, minutes=1)  # closes below swing_level
    candle_after = make_candle(100.8, 101.0, 100.6, 100.9, minutes=2)

    shift = detect_structure_shift(
        candle_before, displacement, candle_after,
        direction=Direction.LONG, swing_level=101, atr=0.1, displacement_multiplier=1.0,
    )
    assert shift is None


def test_no_shift_when_displacement_too_small(make_candle):
    candle_before = make_candle(100, 100.5, 99.5, 100.2, minutes=0)
    # body=1.0, breaks swing_level but is smaller than the displacement threshold below
    displacement = make_candle(100.2, 101.3, 100.1, 101.2, minutes=1)
    candle_after = make_candle(101.2, 101.6, 100.6, 101.4, minutes=2)

    shift = detect_structure_shift(
        candle_before, displacement, candle_after,
        direction=Direction.LONG, swing_level=101, atr=2, displacement_multiplier=1.0,
    )
    assert shift is None  # body 1.0 < atr(2) * multiplier(1.0)


def test_no_shift_when_no_fvg_left_behind(make_candle):
    candle_before = make_candle(100, 102.0, 99.5, 100.2, minutes=0)  # high overlaps candle_after
    displacement = make_candle(100.2, 103.2, 100.0, 103.0, minutes=1)
    candle_after = make_candle(103.0, 103.5, 101.5, 103.2, minutes=2)  # low 101.5 <= 102.0

    shift = detect_structure_shift(
        candle_before, displacement, candle_after,
        direction=Direction.LONG, swing_level=101, atr=2, displacement_multiplier=1.0,
    )
    assert shift is None


def test_detects_bearish_structure_shift_with_fvg(make_candle):
    candle_before = make_candle(101, 101.5, 100.5, 100.8, minutes=0)
    displacement = make_candle(100.8, 100.9, 97.8, 98.0, minutes=1)  # body=2.8
    candle_after = make_candle(98.0, 99.4, 97.9, 98.2, minutes=2)

    shift = detect_structure_shift(
        candle_before, displacement, candle_after,
        direction=Direction.SHORT, swing_level=99, atr=2, displacement_multiplier=1.0,
    )
    assert shift is not None
    assert shift.direction is Direction.SHORT
    assert shift.fvg_high == 100.5  # candle_before.low
    assert shift.fvg_low == 99.4  # candle_after.high


def test_no_bearish_shift_when_no_fvg_left_behind(make_candle):
    candle_before = make_candle(101, 101.5, 99.0, 100.8, minutes=0)  # low overlaps candle_after
    displacement = make_candle(100.8, 100.9, 97.8, 98.0, minutes=1)
    candle_after = make_candle(98.0, 99.4, 97.9, 98.2, minutes=2)

    shift = detect_structure_shift(
        candle_before, displacement, candle_after,
        direction=Direction.SHORT, swing_level=99, atr=2, displacement_multiplier=1.0,
    )
    assert shift is None


def test_retested_sweep_extreme_true_when_low_touches_extreme(make_candle):
    sweep = Sweep(direction=Direction.LONG, extreme=99, swept_at=datetime(2026, 1, 1))
    assert retested_sweep_extreme(sweep, make_candle(100, 100.5, 99, 100.2)) is True
    assert retested_sweep_extreme(sweep, make_candle(100, 100.5, 99.5, 100.2)) is False


def test_retested_sweep_extreme_true_when_high_touches_extreme(make_candle):
    sweep = Sweep(direction=Direction.SHORT, extreme=111, swept_at=datetime(2026, 1, 1))
    assert retested_sweep_extreme(sweep, make_candle(110, 111, 109.5, 110.2)) is True
    assert retested_sweep_extreme(sweep, make_candle(110, 110.5, 109.5, 110.2)) is False
