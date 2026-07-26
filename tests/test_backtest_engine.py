from datetime import timedelta

from liquidex.backtest.data import generate_synthetic_series
from liquidex.backtest.engine import (
    default_killzone_oracle,
    default_poi_oracle,
    default_swing_oracle,
    run_backtest,
)
from liquidex.models import Direction


def test_default_poi_oracle_flags_new_extreme_as_tapped(make_candle):
    history = [
        make_candle(100, 101, 99, 100.5, minutes=0),
        make_candle(100.5, 101.5, 99.5, 100.8, minutes=1),
    ]
    new_high_candle = make_candle(101, 110, 100, 108, minutes=2)

    oracle = default_poi_oracle(lookback=20)

    assert oracle(new_high_candle, history) is True


def test_default_poi_oracle_rejects_candle_inside_prior_range(make_candle):
    history = [
        make_candle(100, 101, 99, 100.5, minutes=0),
        make_candle(100.5, 101.5, 99.5, 100.8, minutes=1),
    ]
    unremarkable_candle = make_candle(100.5, 101.0, 99.7, 100.6, minutes=2)

    oracle = default_poi_oracle(lookback=20)

    assert oracle(unremarkable_candle, history) is False


def test_default_poi_oracle_treats_empty_history_as_tapped(make_candle):
    oracle = default_poi_oracle(lookback=20)
    candle = make_candle(100, 101, 99, 100.5, minutes=0)

    assert oracle(candle, []) is True


def test_default_swing_oracle_bullish_is_min_low_of_lookback(make_candle):
    history = [
        make_candle(100, 100.5, 99.5, 100.2, minutes=0),
        make_candle(100.2, 103.2, 100.0, 103.0, minutes=1),
        make_candle(103.0, 103.5, 101.5, 103.2, minutes=2),
    ]
    oracle = default_swing_oracle(lookback=5)

    assert oracle(history, Direction.LONG) == 99.5


def test_default_swing_oracle_bearish_is_max_high_of_lookback(make_candle):
    history = [
        make_candle(103, 103.5, 102.5, 102.8, minutes=0),
        make_candle(102.8, 103.0, 99.8, 100.0, minutes=1),
    ]
    oracle = default_swing_oracle(lookback=5)

    assert oracle(history, Direction.SHORT) == 103.5


def test_default_swing_oracle_empty_history_falls_back_to_permissive_extreme():
    oracle = default_swing_oracle(lookback=5)

    assert oracle([], Direction.LONG) == float("-inf")
    assert oracle([], Direction.SHORT) == float("inf")


def test_default_killzone_oracle_is_permissive(make_candle):
    oracle = default_killzone_oracle()
    assert oracle(make_candle(100, 101, 99, 100.5, minutes=0)) is True


def test_run_backtest_voids_setups_outside_killzone_via_oracle():
    """A real (non-permissive) killzone oracle must actually withhold setups -- proving I-4
    is wired through the backtester into ``build_candidate_setup``, not just accepted and
    ignored."""
    htf_candles, ltf_candles = generate_synthetic_series()

    result = run_backtest(
        htf_candles,
        ltf_candles,
        engine_kwargs={"atr_period": 3},
        ltf_atr_period=3,
        ltf_horizon=timedelta(hours=1),
        stop_buffer=0.5,
        killzone_oracle=lambda candle: False,
    )

    assert result.setups == []


def test_run_backtest_withholds_setup_when_ltf_atr_history_insufficient(make_candle):
    """Before the fix, insufficient LTF ATR history silently fell back to ``atr=0.0``,
    which trivially passes ``detect_structure_shift``'s displacement-quality check --
    accepting any nonzero-body candle instead of withholding until real history
    accumulates. Only 2 LTF warm-up candles are supplied here, far short of the default
    ``ltf_atr_period(14) + 1 = 15`` candles ``_resolve_ltf_atr`` needs for a real ATR, so
    this must withhold (produce no setup) rather than falsely confirm."""
    htf_candles = [
        make_candle(100, 101, 99, 100.5, minutes=0),
        make_candle(100.5, 101.5, 99.5, 100.8, minutes=1),
        make_candle(100.8, 101.8, 99.8, 101.0, minutes=2),
        make_candle(101.0, 110.0, 100.0, 108.0, minutes=3),  # reference range
        make_candle(100, 101, 97, 99.5, minutes=4),  # sweep
        make_candle(99.5, 102, 98.5, 101.5, minutes=5),  # closes back inside -> TRAP_CONFIRMED
    ]
    ltf_candles = [
        make_candle(100, 100.3, 99.8, 100.1, minutes=6),
        make_candle(100.1, 100.4, 99.9, 100.2, minutes=7),
        make_candle(100.2, 103.2, 100.0, 103.0, minutes=8),  # would-be displacement, body 2.8
        make_candle(103.0, 103.5, 101.5, 103.2, minutes=9),
    ]

    result = run_backtest(
        htf_candles,
        ltf_candles,
        engine_kwargs={"atr_period": 3},
        ltf_horizon=timedelta(hours=1),
        stop_buffer=0.5,
    )

    assert result.setups == []


def test_run_backtest_end_to_end_finds_both_directions():
    htf_candles, ltf_candles = generate_synthetic_series()

    result = run_backtest(
        htf_candles,
        ltf_candles,
        engine_kwargs={"atr_period": 3},
        ltf_atr_period=3,
        ltf_horizon=timedelta(hours=1),
        stop_buffer=0.5,
    )

    assert result.htf_candles_processed == len(htf_candles)
    assert len(result.setups) == 2
    directions = {setup.direction for setup in result.setups}
    assert directions == {Direction.LONG, Direction.SHORT}
    assert result.counts_by_direction[Direction.LONG] == 1
    assert result.counts_by_direction[Direction.SHORT] == 1

    long_setup = next(s for s in result.setups if s.direction is Direction.LONG)
    short_setup = next(s for s in result.setups if s.direction is Direction.SHORT)

    # Same numbers as tests/test_engine.py::test_full_bullish_setup_reaches_candidate_setup --
    # this leg is that exact scenario replayed through the backtester's oracles.
    assert long_setup.entry.price == 101.0
    assert long_setup.levels.stop_loss == 96.5
    assert long_setup.levels.take_profit_1 == 105
    assert long_setup.levels.take_profit_2 == 110

    # Hand-verified mirror of the bullish leg (see generate_synthetic_series docstring).
    assert short_setup.entry.price == 102.0
    assert short_setup.levels.stop_loss == 107.5
    assert short_setup.levels.take_profit_1 == 99.5
    assert short_setup.levels.take_profit_2 == 95


def test_run_backtest_with_fixed_ltf_atr_still_finds_setups():
    htf_candles, ltf_candles = generate_synthetic_series()

    result = run_backtest(
        htf_candles,
        ltf_candles,
        engine_kwargs={"atr_period": 3},
        fixed_ltf_atr=2.0,
        ltf_horizon=timedelta(hours=1),
        stop_buffer=0.5,
    )

    assert len(result.setups) == 2


def test_run_backtest_recovers_after_an_expired_ltf_window(make_candle):
    """A setup whose LTF window expires without confirming must not permanently stick the
    engine at TRAP_CONFIRMED and block every later, independent setup for the rest of the run.
    """

    def cycle(offset):
        return [
            make_candle(100, 101, 99, 100.5, minutes=offset + 0),
            make_candle(100.5, 101.5, 99.5, 100.8, minutes=offset + 1),
            make_candle(100.8, 101.8, 99.8, 101.0, minutes=offset + 2),
            make_candle(101.0, 110.0, 100.0, 108.0, minutes=offset + 3),
            make_candle(100, 101, 97, 99.5, minutes=offset + 4),
            make_candle(99.5, 102, 98.5, 101.5, minutes=offset + 5),
        ]

    htf_candles = cycle(0) + cycle(10)  # two independent, identical, valid bullish cycles

    # LTF candles for cycle 2's window ONLY -- cycle 1's window gets none, so it expires
    # unresolved. Without the engine.reset() on expiry, cycle 2 would never be detected.
    # Includes one extra warm-up candle (minute 15) so a real LTF ATR (period=3 needs 4
    # trailing candles) is available by the time the displacement candle (17) is evaluated,
    # rather than relying on the insufficient-history withhold this test isn't about.
    ltf_candles = [
        make_candle(100, 100.3, 99.8, 100.1, minutes=15),
        make_candle(100, 100.5, 99.5, 100.2, minutes=16),
        make_candle(100.2, 103.2, 100.0, 103.0, minutes=17),
        make_candle(103.0, 103.5, 101.5, 103.2, minutes=18),
    ]

    result = run_backtest(
        htf_candles,
        ltf_candles,
        engine_kwargs={"atr_period": 3},
        ltf_atr_period=3,
        ltf_horizon=timedelta(minutes=5),
        stop_buffer=0.5,
    )

    assert len(result.setups) == 1
    assert result.setups[0].direction is Direction.LONG


def test_run_backtest_does_not_void_i3_on_the_sweep_candles_own_ltf_subcandles(make_candle):
    """Root-cause regression for the "zero setups ever, on real market data" bug.

    ``sweep.extreme`` is, by definition, the wick of the HTF sweep candle itself. If the LTF
    window is anchored AT the sweep candle's own ``open_time``, the LTF sub-candles that make
    up that very HTF candle get fed into I-3's retest check -- and since one of them
    necessarily touches the extreme it created, I-3 fires almost immediately, voiding the
    setup before any genuine post-sweep price action is ever evaluated. This reproduces that
    exact shape: an LTF candle at minute 121 (inside the sweep's own [120, 150) HTF span)
    touches the sweep extreme (97), while a clean, valid bullish MSS + FVG sequence exists
    entirely *after* the sweep candle's span (minutes 151-157, reusing the proven-working
    shape from ``generate_synthetic_series``'s bullish leg). The window must start after the
    sweep candle's own span elapses, so the minute-121 candle is never even considered.
    """
    htf_candles = [
        make_candle(100, 101, 99, 100.5, minutes=0),
        make_candle(100.5, 101.5, 99.5, 100.8, minutes=30),
        make_candle(100.8, 101.8, 99.8, 101.0, minutes=60),
        make_candle(101.0, 110.0, 100.0, 108.0, minutes=90),  # reference range
        make_candle(100, 101, 97, 99.5, minutes=120),  # sweep of the low, extreme=97
        make_candle(99.5, 102, 98.5, 101.5, minutes=150),  # closes back inside -> TRAP_CONFIRMED
    ]
    ltf_candles = [
        # Inside the sweep candle's own [120, 150) HTF span -- touches the sweep extreme.
        # Real M15 data always includes a candle like this, since it's what created the
        # extreme in the first place.
        make_candle(99.5, 99.8, 96.5, 97.5, minutes=121),
        # After the sweep candle's span: a clean, valid bullish MSS + FVG (proven shape).
        make_candle(100, 100.3, 99.8, 100.1, minutes=151),
        make_candle(100.1, 100.4, 99.9, 100.2, minutes=152),
        make_candle(100.2, 100.5, 100.0, 100.3, minutes=153),
        make_candle(100.3, 100.6, 100.0, 100.4, minutes=154),
        make_candle(100, 100.5, 99.5, 100.2, minutes=155),
        make_candle(100.2, 103.2, 100.0, 103.0, minutes=156),  # displacement, body 2.8
        make_candle(103.0, 103.5, 101.5, 103.2, minutes=157),
    ]

    result = run_backtest(
        htf_candles,
        ltf_candles,
        engine_kwargs={"atr_period": 3},
        ltf_atr_period=3,
        ltf_horizon=timedelta(hours=1),
        stop_buffer=0.5,
    )

    assert len(result.setups) == 1
    assert result.setups[0].direction is Direction.LONG


def test_run_backtest_returns_empty_when_no_poi_taps():
    htf_candles, ltf_candles = generate_synthetic_series()

    result = run_backtest(
        htf_candles,
        ltf_candles,
        engine_kwargs={"atr_period": 3},
        poi_oracle=lambda candle, history: False,
        ltf_atr_period=3,
        stop_buffer=0.5,
    )

    assert result.setups == []
    assert result.counts_by_direction == {Direction.LONG: 0, Direction.SHORT: 0}
