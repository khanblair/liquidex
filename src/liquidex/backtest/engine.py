"""Phase 1 historical replay engine.

Implements the "Build the historical replay engine. Run the Rule Engine alone (no DeepSeek)
across a multi-year sample to establish a raw baseline" step from
``docs/liquidex_project_document.md`` Section 8 (Phase 1 roadmap), and the core of Section
4.4 "Backtest & Simulation Engine": replay historical HTF/LTF candles through ``CRTEngine``
to produce a distribution of ``CandidateSetup``s.

This module is Phase 1 *core* only. Walk-forward windowing, per-timeframe/session/instrument
breakdowns, and slippage/spread modeling at the sweep-wick extreme — all named in Section
4.4's fuller vision for this component — are noted here as Phase 1 follow-ups, not built yet.

``CRTEngine`` has no built-in POI or LTF swing-point detection (Phase 0 design doc's stated
simplification: both are caller-supplied). A backtester has no live discretionary trader to
supply them candle-by-candle, so this module injects them via swappable oracle callables with
simple, explicitly-labelled-as-approximate default implementations.
"""

from __future__ import annotations

import bisect
import dataclasses
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Any

from liquidex.engine import CRTEngine
from liquidex.entry import EntryMethod
from liquidex.indicators import average_true_range
from liquidex.models import CandidateSetup, Candle, Direction, EngineState

POIOracle = Callable[[Candle, Sequence[Candle]], bool]
SwingOracle = Callable[[Sequence[Candle], Direction], float]
KillzoneOracle = Callable[[Candle], bool]

_DEFAULT_LTF_HORIZON = timedelta(hours=1)


def _infer_htf_candle_duration(htf_candles: Sequence[Candle]) -> timedelta:
    """The nominal spacing between consecutive HTF candles.

    Used to anchor the LTF window strictly *after* the sweep candle's own span, rather than
    at its ``open_time`` -- ``sweep.extreme`` is, by definition, the wick of that very HTF
    candle, so an LTF window starting at its open feeds in that candle's own LTF sub-candles,
    one of which necessarily touches the extreme it created. That trips I-3 (a "retest of the
    sweep extreme") almost immediately, before any genuine post-sweep price action is ever
    evaluated -- see ``Backtester``'s class docstring.

    Uses the minimum consecutive delta rather than e.g. the first pair, since weekend/holiday
    gaps in real market data are always *larger* than the regular interval, never smaller, so
    the minimum reliably recovers the true candle interval even if a gap happens to fall right
    at the start of the series.
    """
    deltas = [
        b.open_time - a.open_time for a, b in zip(htf_candles, htf_candles[1:], strict=False)
    ]
    positive = [d for d in deltas if d > timedelta(0)]
    return min(positive) if positive else timedelta(0)


def default_killzone_oracle() -> KillzoneOracle:
    """Permissive default for I-4 (guide Section 6): treats every candle as inside an
    authorized killzone, preserving existing behavior for callers that don't supply one.

    A caller that wants I-4 actually enforced passes an oracle built on
    ``killzones.is_in_any_killzone(killzones.to_new_york_time(candle.open_time))`` -- real
    session-timing detection is out of scope for the backtester itself, same as
    ``default_poi_oracle`` being a proxy rather than real POI detection.
    """

    def _oracle(candle: Candle) -> bool:
        return True

    return _oracle


def default_poi_oracle(lookback: int = 20) -> POIOracle:
    """Liquidity-pool proxy for guide Rule 1 (Structural Confluence).

    Treats a candle as POI-tapped if its high or low is a new extreme over the trailing
    ``lookback`` candles. This is a stand-in for real Order Block / FVG / Breaker Block
    detection, which is its own subsystem and out of scope here (per the Phase 0 design doc,
    POI detection is Phase 1+ work) — it only approximates "this candle interacted with a
    liquidity pool", not structural confluence.
    """

    def _oracle(candle: Candle, history: Sequence[Candle]) -> bool:
        window = history[-lookback:] if lookback > 0 else history
        if not window:
            return True
        new_high = candle.high >= max(c.high for c in window)
        new_low = candle.low <= min(c.low for c in window)
        return new_high or new_low

    return _oracle


def default_swing_oracle(lookback: int = 5) -> SwingOracle:
    """Naive prior-swing-point proxy for guide State 3.

    Returns the min (bullish) / max (bearish) extreme of the trailing ``lookback`` LTF
    candles. Real swing-point detection is a caller responsibility per the Phase 0 design doc
    (``swing_level`` is supplied, not computed, by ``CRTEngine``); this is the simplest
    possible stand-in, not a claim that recent min/max is structurally significant.
    """

    def _oracle(history: Sequence[Candle], direction: Direction) -> float:
        window = history[-lookback:] if lookback > 0 else history
        if not window:
            return float("-inf") if direction is Direction.LONG else float("inf")
        if direction is Direction.LONG:
            return min(c.low for c in window)
        return max(c.high for c in window)

    return _oracle


@dataclasses.dataclass(frozen=True, slots=True)
class BacktestResult:
    setups: list[CandidateSetup]
    counts_by_direction: dict[Direction, int]
    htf_candles_processed: int


class Backtester:
    """Replays one HTF/LTF candle stream pair through a single ``CRTEngine`` instance.

    LTF windowing: once the engine reaches ``TRAP_CONFIRMED`` for a given sweep, every LTF
    candle with ``open_time`` in ``[window_start, window_start + ltf_horizon)`` is fed to
    ``on_ltf_candle`` in order (using ``swing_oracle``/ATR recomputed at each step) until the
    shift confirms, I-3 voids it, or the window is exhausted -- where ``window_start`` is
    ``sweep.swept_at`` plus one inferred HTF-candle duration (see
    ``_infer_htf_candle_duration``), NOT ``sweep.swept_at`` itself.

    This one-candle offset matters: ``sweep.extreme`` is, by definition, the wick of the HTF
    sweep candle. An LTF window starting at that candle's own ``open_time`` would feed in the
    LTF sub-candles that make up that very HTF candle -- one of which necessarily touches the
    extreme it created -- tripping I-3 (a "retest of the sweep extreme") almost immediately,
    before any genuine post-sweep price action is ever evaluated. Confirmed empirically: on
    ~7.5 weeks of real EUR/USD and Gold M15/H1 data, this voided 70 of 74 trap-confirmed
    sweeps within the sweep candle's own first few LTF sub-candles, and produced zero setups
    end to end. Skipping the sweep candle's own span before I-3 starts checking for retests
    fixed both.
    """

    def __init__(
        self,
        *,
        engine_kwargs: dict[str, Any] | None = None,
        poi_oracle: POIOracle | None = None,
        swing_oracle: SwingOracle | None = None,
        killzone_oracle: KillzoneOracle | None = None,
        poi_lookback: int = 20,
        swing_lookback: int = 5,
        ltf_horizon: timedelta = _DEFAULT_LTF_HORIZON,
        ltf_atr_period: int = 14,
        fixed_ltf_atr: float | None = None,
        stop_buffer: float,
        entry_method: EntryMethod = "fvg_0_5",
    ) -> None:
        self._engine = CRTEngine(**(engine_kwargs or {}))
        self._poi_oracle = (
            poi_oracle if poi_oracle is not None else default_poi_oracle(poi_lookback)
        )
        self._swing_oracle = (
            swing_oracle if swing_oracle is not None else default_swing_oracle(swing_lookback)
        )
        self._killzone_oracle = (
            killzone_oracle if killzone_oracle is not None else default_killzone_oracle()
        )
        self._ltf_horizon = ltf_horizon
        self._ltf_atr_period = ltf_atr_period
        self._fixed_ltf_atr = fixed_ltf_atr
        self._stop_buffer = stop_buffer
        self._entry_method = entry_method

    def run(self, htf_candles: Sequence[Candle], ltf_candles: Sequence[Candle]) -> BacktestResult:
        setups: list[CandidateSetup] = []
        htf_history: list[Candle] = []
        last_ltf_pass_for: datetime | None = None
        htf_candle_duration = _infer_htf_candle_duration(htf_candles)

        for candle in htf_candles:
            has_poi_tap = self._poi_oracle(candle, htf_history)
            htf_history.append(candle)
            self._engine.on_htf_candle(candle, has_poi_tap=has_poi_tap)

            sweep = self._engine.sweep
            if (
                self._engine.state is EngineState.TRAP_CONFIRMED
                and sweep is not None
                and sweep.swept_at != last_ltf_pass_for
            ):
                last_ltf_pass_for = sweep.swept_at
                window_start = sweep.swept_at + htf_candle_duration
                setup = self._run_ltf_window(window_start, sweep.direction, ltf_candles)
                if setup is not None:
                    setups.append(setup)

        counts: dict[Direction, int] = {Direction.LONG: 0, Direction.SHORT: 0}
        for setup in setups:
            counts[setup.direction] += 1
        return BacktestResult(
            setups=setups, counts_by_direction=counts, htf_candles_processed=len(htf_candles)
        )

    def _run_ltf_window(
        self,
        start: datetime,
        direction: Direction,
        ltf_candles: Sequence[Candle],
    ) -> CandidateSetup | None:
        window_end = start + self._ltf_horizon
        window = [c for c in ltf_candles if start <= c.open_time < window_end]

        for i, candle in enumerate(window):
            swing_level = self._swing_oracle(window[:i], direction)
            atr = self._resolve_ltf_atr(candle, ltf_candles)
            self._engine.on_ltf_candle(candle, swing_level=swing_level, atr=atr)

            if self._engine.state is EngineState.LTF_SHIFT_CONFIRMED:
                assert self._engine.structure_shift is not None
                in_killzone = self._killzone_oracle(
                    self._engine.structure_shift.displacement_candle
                )
                return self._engine.build_candidate_setup(
                    stop_buffer=self._stop_buffer,
                    entry_method=self._entry_method,
                    in_killzone=in_killzone,
                )
            if self._engine.state is not EngineState.TRAP_CONFIRMED:
                return None

        # Window exhausted with no shift and no I-3 void: the engine would otherwise stay
        # stuck at TRAP_CONFIRMED forever, silently blocking every later reference range for
        # the rest of the backtest. A backtester has a hard horizon (unlike a live trader who
        # might keep waiting), so give up on this setup and free the engine to look again.
        self._engine.reset()
        return None

    def _resolve_ltf_atr(self, candle: Candle, ltf_candles: Sequence[Candle]) -> float | None:
        """Returns ``None`` when there isn't enough trailing history to compute a real ATR,
        rather than a ``0.0`` placeholder -- a ``0.0`` ATR trivially passes
        ``detect_structure_shift``'s displacement-quality check (any nonzero body clears
        it), silently disabling the gate instead of withholding the setup until real
        history accumulates. ``detect_structure_shift`` withholds on ``None`` itself.

        ``ltf_candles`` is the caller's full LTF stream for the whole backtest (ascending by
        ``open_time``, same precondition every other candle source in this codebase already
        guarantees -- see ``load_candles_csv``/``TwelveDataClient.fetch_series``), not just
        the current window, so a linear re-filter of the whole thing on every LTF candle
        processed would cost O(total LTF candles) per call. ``bisect`` finds the same
        trailing slice in O(log n) instead, relying on that ascending order.
        """
        if self._fixed_ltf_atr is not None:
            return self._fixed_ltf_atr

        end = bisect.bisect_right(ltf_candles, candle.open_time, key=lambda c: c.open_time)
        trailing = ltf_candles[max(0, end - (self._ltf_atr_period + 1)) : end]
        if len(trailing) < self._ltf_atr_period + 1:
            return None
        return average_true_range(trailing, self._ltf_atr_period)


def run_backtest(
    htf_candles: Sequence[Candle],
    ltf_candles: Sequence[Candle],
    *,
    engine_kwargs: dict[str, Any] | None = None,
    poi_oracle: POIOracle | None = None,
    swing_oracle: SwingOracle | None = None,
    killzone_oracle: KillzoneOracle | None = None,
    poi_lookback: int = 20,
    swing_lookback: int = 5,
    ltf_horizon: timedelta = _DEFAULT_LTF_HORIZON,
    ltf_atr_period: int = 14,
    fixed_ltf_atr: float | None = None,
    stop_buffer: float,
    entry_method: EntryMethod = "fvg_0_5",
) -> BacktestResult:
    """One-shot convenience wrapper around ``Backtester`` for a single replay run."""
    backtester = Backtester(
        engine_kwargs=engine_kwargs,
        poi_oracle=poi_oracle,
        swing_oracle=swing_oracle,
        killzone_oracle=killzone_oracle,
        poi_lookback=poi_lookback,
        swing_lookback=swing_lookback,
        ltf_horizon=ltf_horizon,
        ltf_atr_period=ltf_atr_period,
        fixed_ltf_atr=fixed_ltf_atr,
        stop_buffer=stop_buffer,
        entry_method=entry_method,
    )
    return backtester.run(htf_candles, ltf_candles)
