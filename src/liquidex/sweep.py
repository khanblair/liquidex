"""State 1 — The Liquidation Sweep.

CRT guide, State 1 and Checklist item "Sweep pierced exactly one extreme of the range".
"""

from __future__ import annotations

from liquidex.models import Candle, Direction, ReferenceRange, Sweep


def detect_sweep(reference: ReferenceRange, candle: Candle) -> Sweep | None:
    """Detect a liquidation sweep of exactly one extreme of ``reference``.

    A candle piercing both extremes at once is not a clean, single-directional sweep and is
    not reported here (the checklist requires exactly one extreme pierced).
    """
    pierced_low = candle.low < reference.low
    pierced_high = candle.high > reference.high

    if pierced_low and pierced_high:
        return None
    if pierced_low:
        return Sweep(direction=Direction.LONG, extreme=candle.low, swept_at=candle.open_time)
    if pierced_high:
        return Sweep(direction=Direction.SHORT, extreme=candle.high, swept_at=candle.open_time)
    return None
