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


def project_pnl_range(
    direction: Direction,
    entry_price: float,
    levels: TradeLevels,
    tier: Tier,
    account_size: float,
) -> dict[str, tuple[float, float]]:
    """Dollar P&L at stop/TP1/TP2, sized across ``tier``'s min-max risk-per-trade range
    (Section 7.3), IF that exact level is the one that gets hit.

    This is pure position-sizing arithmetic (the same R-multiple math as
    ``paper_trading/outcome.py``'s outcome simulation) -- it answers "how much is at stake",
    not "how likely is this outcome". A high dollar figure on TP2 says nothing about the
    probability of reaching it; stop_loss's amount is exactly -1R at every tier by
    construction, since position size itself is derived from the stop distance.
    """
    stop_distance = abs(entry_price - levels.stop_loss)
    if stop_distance <= 0:
        raise ValueError(
            "cannot project P&L: stop_loss equals entry price (zero risk distance)"
        )

    def r_multiple(level: float) -> float:
        if direction is Direction.LONG:
            return (level - entry_price) / stop_distance
        return (entry_price - level) / stop_distance

    risk_pct_min, risk_pct_max = position_size_pct(tier)
    risk_min = account_size * (risk_pct_min / 100.0)
    risk_max = account_size * (risk_pct_max / 100.0)

    def scaled(level: float) -> tuple[float, float]:
        r = r_multiple(level)
        low, high = r * risk_min, r * risk_max
        return (low, high) if low <= high else (high, low)

    return {
        "stop_loss": (-risk_max, -risk_min),
        "take_profit_1": scaled(levels.take_profit_1),
        "take_profit_2": scaled(levels.take_profit_2),
    }
