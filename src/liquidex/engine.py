"""CRTEngine — the stateful orchestrator wiring the five-state machine together.

Consumes HTF candles (reference range + sweep + trap verification) and LTF candles
(structure shift) one at a time, holding state across calls as required by I-2 and I-3
(see ``trap_verification.py`` and ``ltf_structure.py``). This is deliberately not the
doc's single-candle pure-function pseudocode (guide Section 8) — see the Phase 0 design
doc for why.
"""

from __future__ import annotations

from liquidex.entry import EntryMethod, calculate_entry_zone
from liquidex.indicators import average_true_range
from liquidex.ltf_structure import detect_structure_shift, retested_sweep_extreme
from liquidex.models import (
    CandidateSetup,
    Candle,
    Direction,
    EngineState,
    ReferenceRange,
    StructureShift,
    Sweep,
)
from liquidex.reference_range import validate_reference_candle
from liquidex.risk import compute_stop_and_targets
from liquidex.sweep import detect_sweep
from liquidex.trap_verification import evaluate_trap_candle


class CRTEngine:
    def __init__(
        self,
        *,
        atr_period: int = 14,
        atr_multiplier: float = 0.8,
        max_body_ratio: float = 0.85,
        displacement_multiplier: float = 1.0,
    ) -> None:
        self._atr_period = atr_period
        self._atr_multiplier = atr_multiplier
        self._max_body_ratio = max_body_ratio
        self._displacement_multiplier = displacement_multiplier

        self.state = EngineState.RANGE_INIT
        self.reference: ReferenceRange | None = None
        self.sweep: Sweep | None = None
        self.structure_shift: StructureShift | None = None
        self.last_void_reason: str | None = None

        self._outside_streak = 0
        self._htf_history: list[Candle] = []
        self._ltf_buffer: list[Candle] = []

    def on_htf_candle(self, candle: Candle, *, has_poi_tap: bool) -> None:
        self._htf_history.append(candle)
        # Only ever used for the trailing ATR window below -- keep it bounded rather than
        # growing for the engine's whole lifetime (a long backtest calls this many times).
        del self._htf_history[: -(self._atr_period + 1)]

        if self.reference is None:
            if len(self._htf_history) < self._atr_period + 1:
                return
            atr = average_true_range(self._htf_history, self._atr_period)
            self.reference = validate_reference_candle(
                candle, atr, has_poi_tap, self._atr_multiplier, self._max_body_ratio
            )
            return

        if self.sweep is None:
            sweep = detect_sweep(self.reference, candle)
            if sweep is None:
                return
            self.sweep = sweep
            self.state = EngineState.SWEPT
            self._outside_streak = 0
            self._evaluate_trap(candle)
            return

        if self.state is EngineState.SWEPT:
            self._evaluate_trap(candle)
            return

        if self.state is EngineState.TRAP_CONFIRMED and retested_sweep_extreme(self.sweep, candle):
            self._void("I-3")

    def on_ltf_candle(self, candle: Candle, *, swing_level: float, atr: float | None) -> None:
        if self.state is not EngineState.TRAP_CONFIRMED:
            self._ltf_buffer.clear()
            return

        assert self.reference is not None and self.sweep is not None
        if retested_sweep_extreme(self.sweep, candle):
            self._void("I-3")
            self._ltf_buffer.clear()
            return

        self._ltf_buffer.append(candle)
        if len(self._ltf_buffer) < 3:
            return

        candle_before, displacement_candle, candle_after = self._ltf_buffer[-3:]
        shift = detect_structure_shift(
            candle_before,
            displacement_candle,
            candle_after,
            self.sweep.direction,
            swing_level,
            atr,
            self._displacement_multiplier,
        )
        if shift is None:
            return

        self.structure_shift = shift
        self.state = EngineState.LTF_SHIFT_CONFIRMED
        self._ltf_buffer.clear()

    def build_candidate_setup(
        self,
        *,
        stop_buffer: float,
        entry_method: EntryMethod = "fvg_0_5",
        leg_start: float | None = None,
        leg_end: float | None = None,
        ob_open: float | None = None,
        in_killzone: bool = True,
    ) -> CandidateSetup | None:
        """Finalize State 4 into a mechanically valid, gradeable setup.

        Requires ``state is EngineState.LTF_SHIFT_CONFIRMED``. Resets the engine back to
        RANGE_INIT afterwards so it can look for the next reference range.

        ``in_killzone`` is I-4's caller-supplied signal (guide Section 6: "setup forms
        outside authorized session windows -> invalid"), mirroring how ``has_poi_tap`` is
        supplied to ``on_htf_candle`` rather than computed here -- ``CRTEngine`` has no
        timezone/session knowledge of its own. Defaults to ``True`` (permissive) so callers
        that don't care about session timing see unchanged behavior; pass the real result of
        ``killzones.is_in_any_killzone(killzones.to_new_york_time(...))`` to enforce it.
        Returns ``None`` (voided as ``"I-4"``, see ``last_void_reason``) when ``False``.

        Also returns ``None`` (voided as ``"TP1_BEHIND_ENTRY"``) when TP1 (the reference
        range's equilibrium) is no longer ahead of the computed entry price -- price can run
        past equilibrium between the HTF reference forming and the LTF shift confirming, which
        would otherwise hand back a "take profit" that is actually behind the entry.
        """
        if self.state is not EngineState.LTF_SHIFT_CONFIRMED:
            raise RuntimeError("build_candidate_setup called before LTF shift confirmed")
        assert self.reference is not None
        assert self.sweep is not None
        assert self.structure_shift is not None

        if not in_killzone:
            self._void("I-4")
            return None

        entry = calculate_entry_zone(
            self.structure_shift,
            entry_method,
            leg_start=leg_start,
            leg_end=leg_end,
            ob_open=ob_open,
        )
        levels = compute_stop_and_targets(
            self.sweep.direction, self.sweep, self.reference, stop_buffer
        )

        # TP1 is the reference range's equilibrium, fixed when the HTF reference candle
        # formed -- but entry is the LTF FVG midpoint, computed much later from a swing that
        # can have run well past that equilibrium by the time the LTF shift confirms. If so,
        # TP1 sits behind entry: an order no trader could sensibly place (confirmed against a
        # real live-scan setup where this happened). Not one of the guide's I-1..I-4 rules --
        # those are enforced elsewhere -- this is a level-consistency check on this module's
        # own output.
        tp1_ahead_of_entry = (
            levels.take_profit_1 > entry.price
            if self.sweep.direction is Direction.LONG
            else levels.take_profit_1 < entry.price
        )
        if not tp1_ahead_of_entry:
            self._void("TP1_BEHIND_ENTRY")
            return None

        setup = CandidateSetup(
            direction=self.sweep.direction,
            reference=self.reference,
            sweep=self.sweep,
            structure_shift=self.structure_shift,
            entry=entry,
            levels=levels,
        )
        self.reset()
        return setup

    def reset(self) -> None:
        """Return to RANGE_INIT and clear all in-progress setup state."""
        self.state = EngineState.RANGE_INIT
        self.reference = None
        self.sweep = None
        self.structure_shift = None
        self._outside_streak = 0
        self._ltf_buffer.clear()

    def _evaluate_trap(self, candle: Candle) -> None:
        assert self.reference is not None
        assert self.sweep is not None
        result = evaluate_trap_candle(self.reference, self.sweep, candle, self._outside_streak)
        self._outside_streak = result.outside_streak
        if result.void_reason is not None:
            self._void(result.void_reason)
        elif result.confirmed:
            self.state = EngineState.TRAP_CONFIRMED

    def _void(self, reason: str) -> None:
        self.last_void_reason = reason
        self.reset()
