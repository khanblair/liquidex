"""Simulates what happened to one approved (or hypothetically approved) ``CandidateSetup``
against real LTF price action, per the CRT guide's Performance Journaling Protocols
(``docs/candle_range_theory_comprehensive_guide.md``, Section 11): MAE tracking and
R:R outcome classification, plus project doc Section 7's stop/TP1/TP2 target structure.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from liquidex.journal.store import TradeOutcome
from liquidex.models import CandidateSetup, Candle, Direction

_UNFILLED = TradeOutcome(taken=False, mae=None, time_to_target=None, slippage=None, r_multiple=None)

_ResolutionLevel = Literal["stop", "tp1", "tp2"]


def _adverse_excursion(direction: Direction, entry_price: float, candle: Candle) -> float:
    if direction is Direction.LONG:
        return max(0.0, entry_price - candle.low)
    return max(0.0, candle.high - entry_price)


def _touches(low: float, high: float, level: float) -> bool:
    return low <= level <= high


def simulate_outcome(setup: CandidateSetup, ltf_candles: Sequence[Candle]) -> TradeOutcome:
    """Scan ``ltf_candles`` forward to find the fill and, if filled, the resolution.

    Same-candle tie-break: if one candle's range touches both the stop-loss AND a take-profit
    level, the stop is assumed to have been hit first. OHLC data alone cannot reveal intra-candle
    sequencing, and assuming the worse outcome avoids overstating the strategy's performance --
    the standard conservative convention (guide Section 11).
    """
    entry_price = setup.entry.price
    direction = setup.direction
    stop_loss = setup.levels.stop_loss
    take_profit_1 = setup.levels.take_profit_1
    take_profit_2 = setup.levels.take_profit_2
    start = setup.structure_shift.displacement_candle.open_time

    window = [c for c in ltf_candles if c.open_time >= start]

    fill_index: int | None = None
    for i, candle in enumerate(window):
        if _touches(candle.low, candle.high, entry_price):
            fill_index = i
            break

    if fill_index is None:
        return _UNFILLED

    fill_candle = window[fill_index]
    mae = 0.0
    resolution_candle: Candle | None = None
    resolution_level: _ResolutionLevel | None = None

    for candle in window[fill_index:]:
        mae = max(mae, _adverse_excursion(direction, entry_price, candle))

        if _touches(candle.low, candle.high, stop_loss):
            resolution_candle = candle
            resolution_level = "stop"
            break
        if _touches(candle.low, candle.high, take_profit_1):
            resolution_candle = candle
            resolution_level = "tp1"
            break
        if _touches(candle.low, candle.high, take_profit_2):
            resolution_candle = candle
            resolution_level = "tp2"
            break

    if resolution_candle is None or resolution_level is None:
        return TradeOutcome(
            taken=True, mae=mae, time_to_target=None, slippage=None, r_multiple=None
        )

    risk = abs(entry_price - stop_loss)
    if risk == 0:
        raise ValueError(
            "cannot compute r_multiple: stop_loss equals entry price (zero risk distance)"
        )

    if resolution_level == "stop":
        r_multiple = -1.0
    else:
        level_value = take_profit_1 if resolution_level == "tp1" else take_profit_2
        if direction is Direction.LONG:
            r_multiple = (level_value - entry_price) / risk
        else:
            r_multiple = (entry_price - level_value) / risk

    time_to_target = (resolution_candle.open_time - fill_candle.open_time).total_seconds() / 60.0

    return TradeOutcome(
        taken=True,
        mae=mae,
        time_to_target=time_to_target,
        slippage=None,
        r_multiple=r_multiple,
    )
