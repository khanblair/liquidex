import pytest

from liquidex.engine import CRTEngine
from liquidex.models import Direction, EngineState


def _seed_reference(engine, make_candle):
    """Feed 3 low-volatility candles plus one wide reference candle (ATR period=3)."""
    engine.on_htf_candle(make_candle(100, 101, 99, 100.5, minutes=0), has_poi_tap=True)
    engine.on_htf_candle(make_candle(100.5, 101.5, 99.5, 100.8, minutes=1), has_poi_tap=True)
    engine.on_htf_candle(make_candle(100.8, 101.8, 99.8, 101.0, minutes=2), has_poi_tap=True)
    engine.on_htf_candle(make_candle(101.0, 110.0, 100.0, 108.0, minutes=3), has_poi_tap=True)
    assert engine.reference is not None
    assert engine.reference.high == 110
    assert engine.reference.low == 100
    assert engine.reference.equilibrium == 105


def test_full_bullish_setup_reaches_candidate_setup(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)

    # State 1 + pending State 2: sweeps the low, closes back outside (still pending).
    engine.on_htf_candle(make_candle(100, 101, 97, 99.5, minutes=4), has_poi_tap=True)
    assert engine.state is EngineState.SWEPT

    # State 2 confirmed: candle closes back inside the range.
    engine.on_htf_candle(make_candle(99.5, 102, 98.5, 101.5, minutes=5), has_poi_tap=True)
    assert engine.state is EngineState.TRAP_CONFIRMED

    # State 3: LTF displacement leaving an FVG, breaking the supplied swing level.
    engine.on_ltf_candle(make_candle(100, 100.5, 99.5, 100.2, minutes=6), swing_level=101, atr=2)
    engine.on_ltf_candle(make_candle(100.2, 103.2, 100.0, 103.0, minutes=7), swing_level=101, atr=2)
    engine.on_ltf_candle(make_candle(103.0, 103.5, 101.5, 103.2, minutes=8), swing_level=101, atr=2)
    assert engine.state is EngineState.LTF_SHIFT_CONFIRMED

    # State 4: finalize.
    setup = engine.build_candidate_setup(stop_buffer=0.5)
    assert setup.direction is Direction.LONG
    assert setup.entry.method == "fvg_0_5"
    assert setup.entry.price == 101.0  # (101.5 + 100.5) / 2
    assert setup.levels.stop_loss == 96.5  # sweep extreme (97) - buffer (0.5)
    assert setup.levels.take_profit_1 == 105  # reference equilibrium
    assert setup.levels.take_profit_2 == 110  # reference high

    # Engine resets and is ready for the next cycle.
    assert engine.state is EngineState.RANGE_INIT
    assert engine.reference is None


def test_i1_deeper_close_voids_and_resets(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)

    engine.on_htf_candle(make_candle(100, 101, 97, 98, minutes=4), has_poi_tap=True)
    assert engine.state is EngineState.SWEPT

    engine.on_htf_candle(make_candle(98, 99, 94, 95, minutes=5), has_poi_tap=True)  # close < 97
    assert engine.last_void_reason == "I-1"
    assert engine.state is EngineState.RANGE_INIT
    assert engine.reference is None


def test_i2_sustained_expansion_voids_after_three_outside_candles(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)

    # The sweep candle itself is already the 1st consecutive candle closed outside the range.
    engine.on_htf_candle(make_candle(100, 101, 97, 99, minutes=4), has_poi_tap=True)
    assert engine.state is EngineState.SWEPT

    for minute in (5, 6):  # 2nd and 3rd consecutive candles closed outside: still pending
        engine.on_htf_candle(make_candle(99, 99.8, 98.5, 99.5, minutes=minute), has_poi_tap=True)
        assert engine.last_void_reason is None

    # 4th consecutive candle closed outside exceeds the 3-candle limit (I-2).
    engine.on_htf_candle(make_candle(99, 99.8, 98.5, 99.5, minutes=7), has_poi_tap=True)
    assert engine.last_void_reason == "I-2"
    assert engine.state is EngineState.RANGE_INIT


def test_i3_retest_after_trap_confirmed_voids(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)

    engine.on_htf_candle(make_candle(100, 101, 97, 99.5, minutes=4), has_poi_tap=True)
    engine.on_htf_candle(make_candle(99.5, 102, 98.5, 101.5, minutes=5), has_poi_tap=True)
    assert engine.state is EngineState.TRAP_CONFIRMED

    retest_candle = make_candle(101, 101.5, 96, 100.5, minutes=6)  # low <= sweep extreme (97)
    engine.on_htf_candle(retest_candle, has_poi_tap=True)
    assert engine.last_void_reason == "I-3"
    assert engine.state is EngineState.RANGE_INIT


def test_monitoring_candle_without_sweep_leaves_state_unchanged(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)

    engine.on_htf_candle(make_candle(103, 106, 102, 104, minutes=4), has_poi_tap=True)
    assert engine.sweep is None
    assert engine.state is EngineState.RANGE_INIT
    assert engine.reference is not None


def test_on_ltf_candle_before_trap_confirmed_is_ignored(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)

    engine.on_ltf_candle(make_candle(103, 106, 102, 104, minutes=4), swing_level=101, atr=2)
    assert engine.structure_shift is None
    assert engine.state is EngineState.RANGE_INIT


def test_on_ltf_candle_retest_voids_before_shift_detected(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)
    engine.on_htf_candle(make_candle(100, 101, 97, 99.5, minutes=4), has_poi_tap=True)
    engine.on_htf_candle(make_candle(99.5, 102, 98.5, 101.5, minutes=5), has_poi_tap=True)
    assert engine.state is EngineState.TRAP_CONFIRMED

    retest_candle = make_candle(101, 101.5, 96, 100.5, minutes=6)  # low <= sweep extreme (97)
    engine.on_ltf_candle(retest_candle, swing_level=101, atr=2)
    assert engine.last_void_reason == "I-3"
    assert engine.state is EngineState.RANGE_INIT


def test_on_ltf_candle_no_shift_detected_keeps_waiting(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)
    engine.on_htf_candle(make_candle(100, 101, 97, 99.5, minutes=4), has_poi_tap=True)
    engine.on_htf_candle(make_candle(99.5, 102, 98.5, 101.5, minutes=5), has_poi_tap=True)
    assert engine.state is EngineState.TRAP_CONFIRMED

    # No break of swing_level and no displacement: shift never confirms.
    for minute in (6, 7, 8):
        flat_candle = make_candle(101, 101.2, 100.8, 101.0, minutes=minute)
        engine.on_ltf_candle(flat_candle, swing_level=101, atr=2)
    assert engine.state is EngineState.TRAP_CONFIRMED
    assert engine.structure_shift is None


def test_build_candidate_setup_before_shift_confirmed_raises(make_candle):
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)
    with pytest.raises(RuntimeError):
        engine.build_candidate_setup(stop_buffer=0.5)


def _reach_ltf_shift_confirmed(engine, make_candle):
    _seed_reference(engine, make_candle)
    engine.on_htf_candle(make_candle(100, 101, 97, 99.5, minutes=4), has_poi_tap=True)
    engine.on_htf_candle(make_candle(99.5, 102, 98.5, 101.5, minutes=5), has_poi_tap=True)
    engine.on_ltf_candle(make_candle(100, 100.5, 99.5, 100.2, minutes=6), swing_level=101, atr=2)
    engine.on_ltf_candle(make_candle(100.2, 103.2, 100.0, 103.0, minutes=7), swing_level=101, atr=2)
    engine.on_ltf_candle(make_candle(103.0, 103.5, 101.5, 103.2, minutes=8), swing_level=101, atr=2)
    assert engine.state is EngineState.LTF_SHIFT_CONFIRMED


def test_build_candidate_setup_defaults_permissive_for_in_killzone(make_candle):
    """Default behavior (no ``in_killzone`` passed) must stay unchanged for every caller
    that doesn't care about I-4 -- this is what keeps every other existing test green."""
    engine = CRTEngine(atr_period=3)
    _reach_ltf_shift_confirmed(engine, make_candle)

    setup = engine.build_candidate_setup(stop_buffer=0.5)

    assert setup is not None
    assert setup.direction is Direction.LONG


def test_i4_outside_killzone_voids_and_resets(make_candle):
    engine = CRTEngine(atr_period=3)
    _reach_ltf_shift_confirmed(engine, make_candle)

    setup = engine.build_candidate_setup(stop_buffer=0.5, in_killzone=False)

    assert setup is None
    assert engine.last_void_reason == "I-4"
    assert engine.state is EngineState.RANGE_INIT
    assert engine.reference is None


def test_tp1_behind_entry_voids_setup(make_candle):
    """TP1 is the reference range's equilibrium (fixed when the HTF reference candle formed),
    but entry is the LTF FVG midpoint computed much later. If price has already run past
    equilibrium by the time the LTF shift confirms, TP1 sits behind entry -- an order no
    trader could sensibly place. Reproduces a real live-scan setup (2026-07-27 EUR/USD:
    entry 1.13985 vs. TP1/equilibrium 1.13847, TP1 below entry on a LONG)."""
    engine = CRTEngine(atr_period=3)
    _seed_reference(engine, make_candle)  # reference: high=110, low=100, eq=105
    engine.on_htf_candle(make_candle(100, 101, 97, 99.5, minutes=4), has_poi_tap=True)
    engine.on_htf_candle(make_candle(99.5, 102, 98.5, 101.5, minutes=5), has_poi_tap=True)
    assert engine.state is EngineState.TRAP_CONFIRMED

    # Displacement leg overshoots past equilibrium (105) before the LTF shift confirms --
    # the FVG 0.5 entry lands at 107, above the reference's own equilibrium.
    engine.on_ltf_candle(make_candle(100, 106, 99.5, 100.2, minutes=6), swing_level=101, atr=2)
    engine.on_ltf_candle(make_candle(100.2, 110, 100.0, 109, minutes=7), swing_level=101, atr=2)
    engine.on_ltf_candle(make_candle(109, 109.5, 108, 109.2, minutes=8), swing_level=101, atr=2)
    assert engine.state is EngineState.LTF_SHIFT_CONFIRMED

    setup = engine.build_candidate_setup(stop_buffer=0.5)

    assert setup is None
    assert engine.last_void_reason == "TP1_BEHIND_ENTRY"
    assert engine.state is EngineState.RANGE_INIT
    assert engine.reference is None


def test_tp1_ahead_of_entry_still_builds_setup(make_candle):
    """Sanity check the other direction: when TP1 is correctly ahead of entry (the common
    case), the new guard must not false-positive and void a valid setup."""
    engine = CRTEngine(atr_period=3)
    _reach_ltf_shift_confirmed(engine, make_candle)  # entry=101.0, TP1=105 (eq), ahead of entry

    setup = engine.build_candidate_setup(stop_buffer=0.5)

    assert setup is not None
    assert setup.levels.take_profit_1 == 105
