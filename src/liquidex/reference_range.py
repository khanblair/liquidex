"""State 0 — Reference Range Boundary Initialization.

Implements the validation rules from the CRT guide, Section 2.3. Rule 4 ("Directional
Context") is advisory in the source guide (macro premium/discount alignment is a soft
preference for which setups to *pursue*, not a numeric gate on range validity) and is
intentionally not enforced here — see the Phase 0 design doc.
"""

from __future__ import annotations

from liquidex.models import Candle, ReferenceRange


def validate_reference_candle(
    candle: Candle,
    atr: float,
    has_poi_tap: bool,
    atr_multiplier: float = 0.8,
    max_body_ratio: float = 0.85,
) -> ReferenceRange | None:
    """Validate a closed HTF candle as a CRT reference range.

    ``has_poi_tap`` is the caller-supplied answer to guide Rule 1 (Structural Confluence):
    whether this candle's high or low interacts with a documented HTF Point of Interest.
    Phase 0 does not implement POI detection (Order Blocks / FVGs / Breaker Blocks) itself.
    """
    if not has_poi_tap:
        return None

    candle_range = candle.true_range_hint
    if candle_range < atr * atr_multiplier:
        return None

    if candle_range > 0 and (candle.body / candle_range) > max_body_ratio:
        return None

    equilibrium = (candle.high + candle.low) / 2.0
    return ReferenceRange(
        high=candle.high,
        low=candle.low,
        equilibrium=equilibrium,
        formed_at=candle.open_time,
    )
