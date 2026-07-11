"""Core data types shared across the CRT rule engine.

Field names and semantics follow ``docs/candle_range_theory_comprehensive_guide.md``.
"""

from __future__ import annotations

import dataclasses
import enum
from datetime import datetime


class Direction(enum.Enum):
    LONG = "long"
    SHORT = "short"


class EngineState(enum.Enum):
    """The observable states of the CRT state machine (guide, Section 3).

    A void (any hard invalidation rule I-1..I-4 firing) resets the engine straight back to
    RANGE_INIT per the guide ("the system resets to State 0. No exceptions."), so VOID is not
    a state callers ever observe on ``CRTEngine.state`` — check ``last_void_reason`` instead.
    State 4 (Entry Optimization) is represented by ``CRTEngine.build_candidate_setup()``
    returning a ``CandidateSetup`` rather than by a distinct enum member, since Phase 0 does
    not track live order fills.

    I-1, I-2, and I-3 are enforced internally by ``CRTEngine`` itself. I-4 (session/killzone
    timing) is enforced from a caller-supplied signal instead, exactly like ``has_poi_tap`` --
    ``CRTEngine`` has no timezone knowledge of its own. Pass ``in_killzone`` to
    ``build_candidate_setup`` (see its docstring) to enforce it; the default is permissive.
    """

    RANGE_INIT = "range_init"
    SWEPT = "swept"
    TRAP_CONFIRMED = "trap_confirmed"
    LTF_SHIFT_CONFIRMED = "ltf_shift_confirmed"


class Tier(enum.Enum):
    """Setup grade per the CRT guide, Section 7.3."""

    A = "A"
    B = "B"
    C = "C"


@dataclasses.dataclass(frozen=True, slots=True)
class Candle:
    open_time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    @property
    def true_range_hint(self) -> float:
        """High-low range of this candle alone (not the full True Range formula)."""
        return self.high - self.low

    @property
    def body(self) -> float:
        return abs(self.close - self.open)


@dataclasses.dataclass(frozen=True, slots=True)
class ReferenceRange:
    """A validated HTF reference range (CRT guide, Section 2)."""

    high: float
    low: float
    equilibrium: float
    formed_at: datetime


@dataclasses.dataclass(frozen=True, slots=True)
class Sweep:
    """A liquidation sweep of one extreme of the reference range (CRT guide, State 1)."""

    direction: Direction
    extreme: float
    swept_at: datetime


@dataclasses.dataclass(frozen=True, slots=True)
class StructureShift:
    """An LTF Market Structure Shift / Break of Structure with displacement (State 3)."""

    direction: Direction
    displacement_candle: Candle
    fvg_high: float
    fvg_low: float


@dataclasses.dataclass(frozen=True, slots=True)
class EntryZone:
    """A calculated entry price and the method used to derive it (State 4)."""

    method: str
    price: float


@dataclasses.dataclass(frozen=True, slots=True)
class TradeLevels:
    stop_loss: float
    take_profit_1: float
    take_profit_2: float


@dataclasses.dataclass(frozen=True, slots=True)
class CandidateSetup:
    """A fully formed, mechanically valid CRT setup, ready for grading (out of Phase 0 scope)."""

    direction: Direction
    reference: ReferenceRange
    sweep: Sweep
    structure_shift: StructureShift
    entry: EntryZone
    levels: TradeLevels
