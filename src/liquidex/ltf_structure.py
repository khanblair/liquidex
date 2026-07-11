"""State 3 — Lower-Timeframe Structural Confirmation, plus Hard Invalidation Rule I-3.

Phase 0 defines "displacement" (left undefined numerically by the guide) concretely as:
the shift candle's body >= ``displacement_multiplier`` x the LTF ATR, AND it leaves a
3-candle Fair Value Gap. Detecting the "prior swing point" itself (guide State 3) is a
caller responsibility here — Phase 0 does not implement LTF swing-point detection, so
``swing_level`` is supplied by the caller.
"""

from __future__ import annotations

from liquidex.models import Candle, Direction, StructureShift, Sweep


def detect_structure_shift(
    candle_before: Candle,
    displacement_candle: Candle,
    candle_after: Candle,
    direction: Direction,
    swing_level: float,
    atr: float | None,
    displacement_multiplier: float = 1.0,
) -> StructureShift | None:
    """``atr=None`` means the caller has insufficient trailing history to compute a real
    ATR (see ``Backtester._resolve_ltf_atr``) -- this always withholds (returns ``None``)
    rather than treating a missing ATR as a trivially-passing displacement, which would
    silently disable the displacement-quality gate instead of just waiting for more data."""
    if atr is None:
        return None

    broke_structure = (
        displacement_candle.close > swing_level
        if direction is Direction.LONG
        else displacement_candle.close < swing_level
    )
    if not broke_structure:
        return None

    if displacement_candle.body < atr * displacement_multiplier:
        return None

    if direction is Direction.LONG:
        if candle_before.high >= candle_after.low:
            return None
        fvg_low, fvg_high = candle_before.high, candle_after.low
    else:
        if candle_before.low <= candle_after.high:
            return None
        fvg_low, fvg_high = candle_after.high, candle_before.low

    return StructureShift(
        direction=direction,
        displacement_candle=displacement_candle,
        fvg_high=fvg_high,
        fvg_low=fvg_low,
    )


def retested_sweep_extreme(sweep: Sweep, candle: Candle) -> bool:
    """I-3: price re-tests the sweep-wick extreme before the LTF structure shift completes."""
    if sweep.direction is Direction.LONG:
        return candle.low <= sweep.extreme
    return candle.high >= sweep.extreme
