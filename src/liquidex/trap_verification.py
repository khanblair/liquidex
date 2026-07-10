"""State 2 — Trap Verification, plus Hard Invalidation Rules I-1 and I-2.

CRT guide, State 2 requires the swept candle sequence to close back inside the reference
range. Two invalidation rules bound how that resolves:

- **I-1**: a candle closes at a *deeper* extreme than the sweep itself — a decisive
  continuation, i.e. genuine expansion rather than a manipulation reject. Void immediately.
- **I-2**: the excursion outside the boundary persists for more than 3 consecutive candles
  (guide: "more than 3 consecutive candles outside the boundary"). Void once exceeded.

Callers evaluate one HTF candle at a time, starting with the sweep candle itself
(``outside_streak=0`` going in), and feed the returned ``outside_streak`` back in for the
next candle until ``confirmed`` or ``void_reason`` is set.
"""

from __future__ import annotations

import dataclasses

from liquidex.models import Candle, Direction, ReferenceRange, Sweep

MAX_CONSECUTIVE_OUTSIDE_CANDLES = 3


@dataclasses.dataclass(frozen=True, slots=True)
class TrapEvaluation:
    confirmed: bool
    void_reason: str | None
    outside_streak: int


def _closed_back_inside(reference: ReferenceRange, sweep: Sweep, candle: Candle) -> bool:
    if sweep.direction is Direction.LONG:
        return candle.close > reference.low
    return candle.close < reference.high


def _closed_at_deeper_extreme(sweep: Sweep, candle: Candle) -> bool:
    if sweep.direction is Direction.LONG:
        return candle.close < sweep.extreme
    return candle.close > sweep.extreme


def evaluate_trap_candle(
    reference: ReferenceRange,
    sweep: Sweep,
    candle: Candle,
    outside_streak: int,
) -> TrapEvaluation:
    if _closed_back_inside(reference, sweep, candle):
        return TrapEvaluation(confirmed=True, void_reason=None, outside_streak=0)

    if _closed_at_deeper_extreme(sweep, candle):
        return TrapEvaluation(confirmed=False, void_reason="I-1", outside_streak=outside_streak + 1)

    new_streak = outside_streak + 1
    if new_streak > MAX_CONSECUTIVE_OUTSIDE_CANDLES:
        return TrapEvaluation(confirmed=False, void_reason="I-2", outside_streak=new_streak)

    return TrapEvaluation(confirmed=False, void_reason=None, outside_streak=new_streak)
