"""Phase 3 interface (not implemented) — see docs/liquidex_project_document.md, Section 4.6."""

from __future__ import annotations

import dataclasses
from datetime import datetime
from typing import Protocol

from liquidex.grading.analyst import SetupGrading
from liquidex.models import CandidateSetup


@dataclasses.dataclass(frozen=True, slots=True)
class TradeOutcome:
    taken: bool
    mae: float | None
    time_to_target: float | None
    slippage: float | None
    r_multiple: float | None


@dataclasses.dataclass(frozen=True, slots=True)
class JournalEntry:
    logged_at: datetime
    setup: CandidateSetup
    grading: SetupGrading | None
    outcome: TradeOutcome | None


class JournalStore(Protocol):
    """Persists ``JournalEntry`` records and supports the reflection loop's analytical
    queries (per-timeframe/session/instrument win rates, factor correlation mining)."""

    def append(self, entry: JournalEntry) -> None: ...

    def all_entries(self) -> list[JournalEntry]: ...
