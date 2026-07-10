"""Section 7 — Risk Management, Target Allocation, and Position Sizing by Setup Grade."""

from __future__ import annotations

from liquidex.models import Direction, ReferenceRange, Sweep, Tier, TradeLevels

_POSITION_SIZE_PCT: dict[Tier, tuple[float, float]] = {
    Tier.A: (1.0, 2.0),
    Tier.B: (0.5, 0.5),
    Tier.C: (0.0, 0.25),
}


def position_size_pct(tier: Tier) -> tuple[float, float]:
    """Return the (min, max) percent-of-equity risk range for ``tier`` (guide Section 7.3)."""
    return _POSITION_SIZE_PCT[tier]


def determine_tier(
    *,
    htf_trend_aligned: bool,
    has_poi_tap: bool,
    in_killzone: bool,
    clean_sweep: bool,
) -> Tier:
    """Bucket a confirmed setup into a risk tier per the guide's Section 7.3 table.

    This is a deterministic mapping of caller-supplied booleans, not a confluence *score* —
    the 0-100 confluence scoring described in the guide's grading table is a DeepSeek-layer
    judgment call, out of Phase 0 scope.
    """
    if not htf_trend_aligned:
        return Tier.C
    if has_poi_tap and in_killzone and clean_sweep:
        return Tier.A
    return Tier.B


def compute_stop_and_targets(
    direction: Direction,
    sweep: Sweep,
    reference: ReferenceRange,
    buffer: float,
) -> TradeLevels:
    """Stop just beyond the sweep wick; TP1 at equilibrium; TP2 at the opposite extreme."""
    if direction is Direction.LONG:
        return TradeLevels(
            stop_loss=sweep.extreme - buffer,
            take_profit_1=reference.equilibrium,
            take_profit_2=reference.high,
        )
    return TradeLevels(
        stop_loss=sweep.extreme + buffer,
        take_profit_1=reference.equilibrium,
        take_profit_2=reference.low,
    )
