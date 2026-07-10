from __future__ import annotations

from datetime import datetime

from liquidex.grading.analyst import ConfluenceFactors, SetupGrading
from liquidex.journal.store import JournalEntry, SqliteJournalStore, TradeOutcome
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

_SETUP = CandidateSetup(
    direction=Direction.LONG,
    reference=ReferenceRange(high=110, low=100, equilibrium=105, formed_at=datetime(2026, 1, 1)),
    sweep=Sweep(direction=Direction.LONG, extreme=97, swept_at=datetime(2026, 1, 1, 0, 4)),
    structure_shift=StructureShift(
        direction=Direction.LONG,
        displacement_candle=Candle(
            open_time=datetime(2026, 1, 1, 0, 7),
            open=100.2,
            high=103.2,
            low=100.0,
            close=103.0,
            volume=42.0,
        ),
        fvg_high=101.5,
        fvg_low=100.5,
    ),
    entry=EntryZone(method="fvg_0_5", price=101.0),
    levels=TradeLevels(stop_loss=96.5, take_profit_1=105, take_profit_2=110),
)

_GRADING = SetupGrading(
    grade="A",
    confluence_score=82,
    factors=ConfluenceFactors(
        poi_quality=8,
        htf_trend_alignment=7,
        named_liquidity_pool=True,
        killzone_timing=6,
        ltf_displacement_quality=9,
        smt_divergence=None,
    ),
    rationale="Strong HTF alignment with a clean displacement leg through a named pool.",
)

_OUTCOME = TradeOutcome(taken=True, mae=0.3, time_to_target=45.0, slippage=0.1, r_multiple=2.5)


def test_append_and_all_entries_round_trips_full_nested_entry():
    with SqliteJournalStore(":memory:") as store:
        entry = JournalEntry(
            logged_at=datetime(2026, 1, 1, 0, 10),
            setup=_SETUP,
            grading=_GRADING,
            outcome=_OUTCOME,
        )

        store.append(entry)
        entries = store.all_entries()

        assert len(entries) == 1
        assert entries[0] == entry


def test_append_entry_with_no_grading_or_outcome_round_trips_as_none():
    with SqliteJournalStore(":memory:") as store:
        entry = JournalEntry(
            logged_at=datetime(2026, 1, 1, 0, 10),
            setup=_SETUP,
            grading=None,
            outcome=None,
        )

        store.append(entry)
        entries = store.all_entries()

        assert len(entries) == 1
        assert entries[0] == entry
        assert entries[0].grading is None
        assert entries[0].outcome is None


def test_multiple_appends_preserve_insertion_order():
    with SqliteJournalStore(":memory:") as store:
        entry_1 = JournalEntry(
            logged_at=datetime(2026, 1, 1, 0, 10), setup=_SETUP, grading=None, outcome=None
        )
        entry_2 = JournalEntry(
            logged_at=datetime(2026, 1, 1, 0, 20), setup=_SETUP, grading=_GRADING, outcome=None
        )
        entry_3 = JournalEntry(
            logged_at=datetime(2026, 1, 1, 0, 5), setup=_SETUP, grading=None, outcome=_OUTCOME
        )

        store.append(entry_1)
        store.append(entry_2)
        store.append(entry_3)

        entries = store.all_entries()
        expected = [entry_1.logged_at, entry_2.logged_at, entry_3.logged_at]
        assert [e.logged_at for e in entries] == expected


def test_store_persists_across_instances_reopened_against_same_file(tmp_path):
    db_path = tmp_path / "journal.sqlite3"
    entry = JournalEntry(
        logged_at=datetime(2026, 1, 1, 0, 10),
        setup=_SETUP,
        grading=_GRADING,
        outcome=_OUTCOME,
    )

    with SqliteJournalStore(db_path) as first_store:
        first_store.append(entry)

    with SqliteJournalStore(db_path) as second_store:
        entries = second_store.all_entries()

    assert len(entries) == 1
    assert entries[0] == entry


def test_count_by_grade_tallies_graded_entries_only():
    with SqliteJournalStore(":memory:") as store:
        store.append(
            JournalEntry(
                logged_at=datetime(2026, 1, 1), setup=_SETUP, grading=_GRADING, outcome=None
            )
        )
        store.append(
            JournalEntry(
                logged_at=datetime(2026, 1, 1), setup=_SETUP, grading=_GRADING, outcome=None
            )
        )
        store.append(
            JournalEntry(logged_at=datetime(2026, 1, 1), setup=_SETUP, grading=None, outcome=None)
        )

        counts = store.count_by_grade()

        assert counts == {"A": 2}
