from __future__ import annotations

import pytest

from liquidex.models import (
    CandidateSetup,
    Candle,
    Direction,
    EntryZone,
    ReferenceRange,
    StructureShift,
    Sweep,
    TradeLevels,
)
from liquidex.paper_trading.outcome import simulate_outcome


def _setup(
    direction: Direction,
    entry_price: float,
    stop_loss: float,
    take_profit_1: float,
    take_profit_2: float,
    displacement_candle: Candle,
) -> CandidateSetup:
    return CandidateSetup(
        direction=direction,
        reference=ReferenceRange(
            high=110, low=90, equilibrium=100, formed_at=displacement_candle.open_time
        ),
        sweep=Sweep(
            direction=direction, extreme=entry_price, swept_at=displacement_candle.open_time
        ),
        structure_shift=StructureShift(
            direction=direction,
            displacement_candle=displacement_candle,
            fvg_high=entry_price + 1,
            fvg_low=entry_price - 1,
        ),
        entry=EntryZone(method="fvg_0_5", price=entry_price),
        levels=TradeLevels(
            stop_loss=stop_loss, take_profit_1=take_profit_1, take_profit_2=take_profit_2
        ),
    )


def test_long_setup_fills_then_resolves_at_take_profit_1(make_candle):
    displacement = make_candle(98, 99, 97, 98.5, minutes=0)
    setup = _setup(Direction.LONG, 100, 95, 110, 120, displacement)

    candles = [
        displacement,
        make_candle(100, 100.5, 99.5, 100.2, minutes=1),  # fill: 99.5 <= 100 <= 100.5
        make_candle(101, 103, 101, 102, minutes=2),  # no stop/TP touch
        make_candle(109, 111, 108, 110.5, minutes=3),  # touches TP1 (110), not TP2 (120)
    ]

    outcome = simulate_outcome(setup, candles)

    assert outcome.taken is True
    # risk = |100 - 95| = 5; r_multiple = (110 - 100) / 5 = 2.0
    assert outcome.r_multiple == 2.0
    # fill candle at minute 1, resolution candle at minute 3 -> 2 minutes
    assert outcome.time_to_target == 2.0
    # MAE = max(100-99.5, 100-101 [clamped 0], 100-108 [clamped 0]) = 0.5
    assert outcome.mae == 0.5
    assert outcome.slippage is None


def test_long_setup_fills_then_resolves_at_stop_loss(make_candle):
    displacement = make_candle(98, 99, 97, 98.5, minutes=0)
    setup = _setup(Direction.LONG, 100, 95, 110, 120, displacement)

    candles = [
        displacement,
        make_candle(100, 100.5, 99.5, 100.2, minutes=1),  # fill
        make_candle(99, 99, 94, 95.5, minutes=2),  # touches stop (95), not TP1/TP2
    ]

    outcome = simulate_outcome(setup, candles)

    assert outcome.taken is True
    assert outcome.r_multiple == -1.0
    assert outcome.time_to_target == 1.0
    # MAE = max(100-99.5, 100-94) = 6
    assert outcome.mae == 6.0


def test_short_setup_fills_and_resolves_at_take_profit_is_positive_r_multiple(make_candle):
    displacement = make_candle(102, 103, 101, 102.5, minutes=0)
    setup = _setup(Direction.SHORT, 100, 105, 90, 80, displacement)

    candles = [
        displacement,
        make_candle(100, 100.5, 99.5, 100.2, minutes=1),  # fill: 99.5 <= 100 <= 100.5
        make_candle(94, 95, 89, 90.5, minutes=2),  # touches TP1 (90), not stop (105) or TP2 (80)
    ]

    outcome = simulate_outcome(setup, candles)

    assert outcome.taken is True
    # risk = |100 - 105| = 5; r_multiple = (100 - 90) / 5 = 2.0 (positive: favorable resolution)
    assert outcome.r_multiple == 2.0
    assert outcome.r_multiple > 0
    assert outcome.time_to_target == 1.0
    # MAE = max(100.5-100, 95-100 [clamped 0]) = 0.5
    assert outcome.mae == 0.5


def test_setup_never_fills_returns_untaken_outcome(make_candle):
    displacement = make_candle(110, 112, 109, 111, minutes=0)
    setup = _setup(Direction.LONG, 100, 90, 110, 120, displacement)

    candles = [
        displacement,
        make_candle(112, 115, 113, 114, minutes=1),  # never brackets 100
        make_candle(116, 118, 115, 117, minutes=2),
    ]

    outcome = simulate_outcome(setup, candles)

    assert outcome.taken is False
    assert outcome.mae is None
    assert outcome.time_to_target is None
    assert outcome.slippage is None
    assert outcome.r_multiple is None


def test_setup_fills_but_never_resolves(make_candle):
    displacement = make_candle(105, 107, 104, 106, minutes=0)
    setup = _setup(Direction.LONG, 100, 90, 110, 120, displacement)

    candles = [
        displacement,
        make_candle(100, 100.5, 99.5, 100.2, minutes=1),  # fill
        make_candle(100.2, 101, 100.2, 100.8, minutes=2),  # no stop/TP touch
        make_candle(101, 102, 98, 101.5, minutes=3),  # no stop/TP touch
    ]

    outcome = simulate_outcome(setup, candles)

    assert outcome.taken is True
    assert outcome.r_multiple is None
    assert outcome.time_to_target is None
    # MAE = max(100-99.5, 100-100.2 [clamped 0], 100-98) = 2.0
    assert outcome.mae == 2.0


def test_same_candle_touching_both_stop_and_take_profit_resolves_as_stop(make_candle):
    displacement = make_candle(110, 112, 109, 111, minutes=0)
    setup = _setup(Direction.LONG, 100, 95, 105, 110, displacement)

    candles = [
        displacement,
        make_candle(100, 100.5, 99.5, 100.2, minutes=1),  # fill, no stop/TP touch yet
        make_candle(107, 108, 90, 91, minutes=2),  # range [90, 108] spans stop (95) and TP1 (105)
    ]

    outcome = simulate_outcome(setup, candles)

    assert outcome.taken is True
    assert outcome.r_multiple == -1.0  # conservative tie-break: stop assumed hit first
    # MAE = max(100-99.5, 100-90) = 10
    assert outcome.mae == 10.0


def test_zero_risk_setup_raises_value_error_on_resolution(make_candle):
    displacement = make_candle(105, 107, 104, 106, minutes=0)
    setup = _setup(Direction.LONG, 100, 100, 110, 120, displacement)  # stop == entry

    candles = [
        displacement,
        make_candle(100, 100.5, 99.5, 100.2, minutes=1),  # fill AND touches stop (100 == entry)
    ]

    with pytest.raises(ValueError):
        simulate_outcome(setup, candles)
