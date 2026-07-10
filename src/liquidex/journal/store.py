"""Phase 3: the journal & performance database — doc Section 4.6.

``TradeOutcome``, ``JournalEntry``, and the ``JournalStore`` Protocol define the shape
every candidate setup is logged in, taken or not, graded or void. ``SqliteJournalStore``
is the concrete Phase 3 implementation of that Protocol.
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from liquidex.grading.analyst import ConfluenceFactors, Grade, SetupGrading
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


def _serialize_candle(candle: Candle) -> dict[str, Any]:
    return {
        "open_time": candle.open_time.isoformat(),
        "open": candle.open,
        "high": candle.high,
        "low": candle.low,
        "close": candle.close,
        "volume": candle.volume,
    }


def _deserialize_candle(data: dict[str, Any]) -> Candle:
    return Candle(
        open_time=datetime.fromisoformat(data["open_time"]),
        open=data["open"],
        high=data["high"],
        low=data["low"],
        close=data["close"],
        volume=data["volume"],
    )


def _serialize_reference_range(reference: ReferenceRange) -> dict[str, Any]:
    return {
        "high": reference.high,
        "low": reference.low,
        "equilibrium": reference.equilibrium,
        "formed_at": reference.formed_at.isoformat(),
    }


def _deserialize_reference_range(data: dict[str, Any]) -> ReferenceRange:
    return ReferenceRange(
        high=data["high"],
        low=data["low"],
        equilibrium=data["equilibrium"],
        formed_at=datetime.fromisoformat(data["formed_at"]),
    )


def _serialize_sweep(sweep: Sweep) -> dict[str, Any]:
    return {
        "direction": sweep.direction.value,
        "extreme": sweep.extreme,
        "swept_at": sweep.swept_at.isoformat(),
    }


def _deserialize_sweep(data: dict[str, Any]) -> Sweep:
    return Sweep(
        direction=Direction(data["direction"]),
        extreme=data["extreme"],
        swept_at=datetime.fromisoformat(data["swept_at"]),
    )


def _serialize_structure_shift(shift: StructureShift) -> dict[str, Any]:
    return {
        "direction": shift.direction.value,
        "displacement_candle": _serialize_candle(shift.displacement_candle),
        "fvg_high": shift.fvg_high,
        "fvg_low": shift.fvg_low,
    }


def _deserialize_structure_shift(data: dict[str, Any]) -> StructureShift:
    return StructureShift(
        direction=Direction(data["direction"]),
        displacement_candle=_deserialize_candle(data["displacement_candle"]),
        fvg_high=data["fvg_high"],
        fvg_low=data["fvg_low"],
    )


def _serialize_entry_zone(entry: EntryZone) -> dict[str, Any]:
    return {"method": entry.method, "price": entry.price}


def _deserialize_entry_zone(data: dict[str, Any]) -> EntryZone:
    return EntryZone(method=data["method"], price=data["price"])


def _serialize_levels(levels: TradeLevels) -> dict[str, Any]:
    return {
        "stop_loss": levels.stop_loss,
        "take_profit_1": levels.take_profit_1,
        "take_profit_2": levels.take_profit_2,
    }


def _deserialize_levels(data: dict[str, Any]) -> TradeLevels:
    return TradeLevels(
        stop_loss=data["stop_loss"],
        take_profit_1=data["take_profit_1"],
        take_profit_2=data["take_profit_2"],
    )


def _serialize_candidate_setup(setup: CandidateSetup) -> dict[str, Any]:
    """Round-trippable (unlike ``grading.analyst._serialize_setup``, which drops
    datetimes on purpose for the Analyst prompt) so ``all_entries()`` can fully
    reconstruct the original ``CandidateSetup`` losslessly."""
    return {
        "direction": setup.direction.value,
        "reference": _serialize_reference_range(setup.reference),
        "sweep": _serialize_sweep(setup.sweep),
        "structure_shift": _serialize_structure_shift(setup.structure_shift),
        "entry": _serialize_entry_zone(setup.entry),
        "levels": _serialize_levels(setup.levels),
    }


def _deserialize_candidate_setup(data: dict[str, Any]) -> CandidateSetup:
    return CandidateSetup(
        direction=Direction(data["direction"]),
        reference=_deserialize_reference_range(data["reference"]),
        sweep=_deserialize_sweep(data["sweep"]),
        structure_shift=_deserialize_structure_shift(data["structure_shift"]),
        entry=_deserialize_entry_zone(data["entry"]),
        levels=_deserialize_levels(data["levels"]),
    )


def _serialize_grading(grading: SetupGrading | None) -> dict[str, Any] | None:
    if grading is None:
        return None
    return {
        "grade": grading.grade,
        "confluence_score": grading.confluence_score,
        "factors": dataclasses.asdict(grading.factors),
        "rationale": grading.rationale,
    }


def _deserialize_grading(data: dict[str, Any] | None) -> SetupGrading | None:
    if data is None:
        return None
    factors_data = data["factors"]
    factors = ConfluenceFactors(
        poi_quality=factors_data["poi_quality"],
        htf_trend_alignment=factors_data["htf_trend_alignment"],
        named_liquidity_pool=factors_data["named_liquidity_pool"],
        killzone_timing=factors_data["killzone_timing"],
        ltf_displacement_quality=factors_data["ltf_displacement_quality"],
        smt_divergence=factors_data["smt_divergence"],
    )
    grade: Grade = data["grade"]
    return SetupGrading(
        grade=grade,
        confluence_score=data["confluence_score"],
        factors=factors,
        rationale=data["rationale"],
    )


def _serialize_outcome(outcome: TradeOutcome | None) -> dict[str, Any] | None:
    if outcome is None:
        return None
    return dataclasses.asdict(outcome)


def _deserialize_outcome(data: dict[str, Any] | None) -> TradeOutcome | None:
    if data is None:
        return None
    return TradeOutcome(**data)


def _serialize_entry_payload(entry: JournalEntry) -> dict[str, Any]:
    return {
        "logged_at": entry.logged_at.isoformat(),
        "setup": _serialize_candidate_setup(entry.setup),
        "grading": _serialize_grading(entry.grading),
        "outcome": _serialize_outcome(entry.outcome),
    }


def _deserialize_entry_payload(data: dict[str, Any]) -> JournalEntry:
    return JournalEntry(
        logged_at=datetime.fromisoformat(data["logged_at"]),
        setup=_deserialize_candidate_setup(data["setup"]),
        grading=_deserialize_grading(data["grading"]),
        outcome=_deserialize_outcome(data["outcome"]),
    )


_SCHEMA = """
CREATE TABLE IF NOT EXISTS journal_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_at TEXT NOT NULL,
    direction TEXT NOT NULL,
    grade TEXT,
    taken INTEGER,
    r_multiple REAL,
    payload TEXT NOT NULL
)
"""


class SqliteJournalStore:
    """Concrete ``JournalStore`` backed by Python's stdlib ``sqlite3``.

    Phase 3 simplification: doc Section 9 suggests PostgreSQL for the journal/performance
    database, but that requires standing up an external DB service. ``sqlite3`` needs
    nothing beyond the standard library and is durable to a single file on disk, which is
    sufficient for a single-process research tool — the same tradeoff Phase 1 made
    choosing a CSV loader over a live broker feed. Swapping in PostgreSQL later is a
    drop-in replacement since callers only ever depend on the ``JournalStore`` Protocol.

    Schema: ``logged_at``, ``direction``, ``grade``, ``taken``, and ``r_multiple`` are
    pulled out as their own indexable columns because those are exactly the dimensions
    the reflection loop (doc Section 4.7) slices by — win rate by direction, by grade,
    filtering to taken trades, aggregating R-multiples. The full nested
    ``CandidateSetup``/``SetupGrading``/``TradeOutcome`` payload is stored as a single
    JSON blob column (``payload``) rather than flattened further, since those dataclasses
    nest enums and datetimes that Phase 3 doesn't need to query at the SQL level — only
    to reconstruct losslessly via ``all_entries()``.
    """

    def __init__(self, db_path: str | Path) -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(_SCHEMA)
        self._conn.commit()

    def append(self, entry: JournalEntry) -> None:
        payload = json.dumps(_serialize_entry_payload(entry))
        grade = entry.grading.grade if entry.grading is not None else None
        taken = entry.outcome.taken if entry.outcome is not None else None
        r_multiple = entry.outcome.r_multiple if entry.outcome is not None else None
        self._conn.execute(
            "INSERT INTO journal_entries "
            "(logged_at, direction, grade, taken, r_multiple, payload) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                entry.logged_at.isoformat(),
                entry.setup.direction.value,
                grade,
                None if taken is None else int(taken),
                r_multiple,
                payload,
            ),
        )
        self._conn.commit()

    def all_entries(self) -> list[JournalEntry]:
        rows = self._conn.execute(
            "SELECT payload FROM journal_entries ORDER BY id ASC"
        ).fetchall()
        return [_deserialize_entry_payload(json.loads(row[0])) for row in rows]

    def count_by_grade(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT grade, COUNT(*) FROM journal_entries "
            "WHERE grade IS NOT NULL GROUP BY grade"
        ).fetchall()
        return {grade: count for grade, count in rows}

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> SqliteJournalStore:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
