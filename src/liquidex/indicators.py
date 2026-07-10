"""Volatility indicators used by the CRT rule engine."""

from __future__ import annotations

from collections.abc import Sequence

from liquidex.models import Candle


def average_true_range(candles: Sequence[Candle], period: int = 14) -> float:
    """Simple-moving-average True Range over the last ``period`` candles.

    ``candles`` must be in chronological order and contain at least ``period + 1`` entries
    (the extra candle supplies the previous close for the first True Range calculation).
    """
    if period < 1:
        raise ValueError("period must be >= 1")
    if len(candles) < period + 1:
        raise ValueError(f"need at least {period + 1} candles, got {len(candles)}")

    true_ranges = []
    for prev, cur in zip(candles[:-1], candles[1:], strict=True):
        true_ranges.append(
            max(
                cur.high - cur.low,
                abs(cur.high - prev.close),
                abs(cur.low - prev.close),
            )
        )
    return sum(true_ranges[-period:]) / period
