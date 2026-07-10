"""Historical candle loading and deterministic synthetic series generation.

Feeds the Phase 1 replay engine (``docs/liquidex_project_document.md``, Section 4.4) with
either real OHLCV data (``load_candles_csv``) or a hand-verified synthetic series
(``generate_synthetic_series``) that is guaranteed to produce a complete bullish and a
complete bearish CRT setup end-to-end. Uses only the stdlib ``csv`` module, not pandas, to
keep this codebase dependency-free per its existing design.
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

from liquidex.models import Candle


def load_candles_csv(path: str | Path) -> list[Candle]:
    """Parse `open_time,open,high,low,close,volume` rows into candles sorted by ``open_time``.

    ``volume`` is optional (defaults to 0.0). Sorting is explicit rather than assumed, since
    historical data exports are not always in chronological order.
    """
    candles: list[Candle] = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            volume_raw = row.get("volume")
            candles.append(
                Candle(
                    open_time=datetime.fromisoformat(row["open_time"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(volume_raw) if volume_raw else 0.0,
                )
            )
    candles.sort(key=lambda c: c.open_time)
    return candles


def _candle(
    base: datetime, minutes: int, open_: float, high: float, low: float, close: float
) -> Candle:
    return Candle(
        open_time=base + timedelta(minutes=minutes), open=open_, high=high, low=low, close=close
    )


def generate_synthetic_series(
    base_time: datetime | None = None,
) -> tuple[list[Candle], list[Candle]]:
    """Build a deterministic (HTF, LTF) candle pair covering one full bullish and one full
    bearish CRT cycle back-to-back.

    The bullish leg reuses the exact numeric pattern from
    ``tests/test_engine.py::_seed_reference`` / ``test_full_bullish_setup_reaches_candidate_setup``
    (candles in the ~100-110 range, small ATR period) since that shape is already proven to
    drive ``CRTEngine`` through reference -> sweep -> trap -> LTF displacement -> entry. The
    bearish leg is a hand-verified mirror of the same shape, continuing immediately after the
    bullish cycle resets the engine back to ``RANGE_INIT``.

    Tuned for ``CRTEngine(atr_period=3)`` and an LTF ATR period of 3 (both cycles only supply
    a handful of warm-up candles per leg) — callers feeding this through the backtester must
    match those periods or the reference range / displacement checks will not fire.
    """
    base = base_time if base_time is not None else datetime(2026, 1, 1, 0, 0)

    htf_candles = [
        _candle(base, 0, 100, 101, 99, 100.5),
        _candle(base, 30, 100.5, 101.5, 99.5, 100.8),
        _candle(base, 60, 100.8, 101.8, 99.8, 101.0),
        _candle(base, 90, 101.0, 110.0, 100.0, 108.0),  # bullish reference range
        _candle(base, 120, 100, 101, 97, 99.5),  # bullish sweep of the low
        _candle(base, 150, 99.5, 102, 98.5, 101.5),  # closes back inside -> TRAP_CONFIRMED
        _candle(base, 180, 103, 104, 95, 96),  # bearish reference range
        _candle(base, 210, 104, 107, 103, 105.5),  # bearish sweep of the high
        _candle(base, 240, 105.5, 106, 100.5, 101),  # closes back inside -> TRAP_CONFIRMED
    ]

    ltf_candles = [
        # Bullish leg: 4 low-volatility warm-up candles (ATR seed) + displacement + FVG close.
        _candle(base, 151, 100, 100.3, 99.8, 100.1),
        _candle(base, 152, 100.1, 100.4, 99.9, 100.2),
        _candle(base, 153, 100.2, 100.5, 100.0, 100.3),
        _candle(base, 154, 100.3, 100.6, 100.0, 100.4),
        _candle(base, 155, 100, 100.5, 99.5, 100.2),
        _candle(base, 156, 100.2, 103.2, 100.0, 103.0),  # displacement, body 2.8
        _candle(base, 157, 103.0, 103.5, 101.5, 103.2),
        # Bearish leg: same shape, mirrored.
        _candle(base, 241, 103, 103.2, 102.7, 102.9),
        _candle(base, 242, 102.9, 103.1, 102.6, 102.8),
        _candle(base, 243, 102.8, 103.0, 102.5, 102.7),
        _candle(base, 244, 102.7, 103.0, 102.4, 102.6),
        _candle(base, 245, 103, 103.5, 102.5, 102.8),
        _candle(base, 246, 102.8, 103.0, 99.8, 100.0),  # displacement, body 2.8
        _candle(base, 247, 100.0, 101.5, 99.5, 99.8),
    ]

    return htf_candles, ltf_candles
