from __future__ import annotations

from datetime import timedelta

import pytest

from liquidex.backtest.data import generate_synthetic_series
from liquidex.grading.analyst import ConfluenceFactors, SetupGrading
from liquidex.journal.store import JournalEntry
from liquidex.models import CandidateSetup, Direction
from liquidex.paper_trading.approval import grade_auto_approval_gate
from liquidex.paper_trading.engine import run_paper_trading_session

_BACKTEST_KWARGS = {
    "engine_kwargs": {"atr_period": 3},
    "ltf_atr_period": 3,
    "ltf_horizon": timedelta(hours=1),
    "stop_buffer": 0.5,
}


class FakeJournalStore:
    def __init__(self) -> None:
        self._entries: list[JournalEntry] = []

    def append(self, entry: JournalEntry) -> None:
        self._entries.append(entry)

    def all_entries(self) -> list[JournalEntry]:
        return list(self._entries)


class FixedGradeAnalyst:
    """A trivial ``Analyst`` stand-in that always grades "A", for tests that don't need
    real DeepSeek confluence scoring."""

    def grade(self, setup: CandidateSetup) -> SetupGrading:
        return SetupGrading(
            grade="A",
            confluence_score=90,
            factors=ConfluenceFactors(
                poi_quality=8,
                htf_trend_alignment=8,
                named_liquidity_pool=True,
                killzone_timing=7,
                ltf_displacement_quality=8,
                smt_divergence=None,
            ),
            rationale="Clean structural confluence across HTF and LTF.",
        )


def test_no_analyst_means_no_grade_means_no_auto_approval():
    htf_candles, ltf_candles = generate_synthetic_series()
    journal = FakeJournalStore()

    entries = run_paper_trading_session(
        htf_candles,
        ltf_candles,
        journal=journal,
        approval_gate=grade_auto_approval_gate(),
        analyst=None,
        backtest_kwargs=_BACKTEST_KWARGS,
    )

    assert len(entries) == 2
    assert journal.all_entries() == entries

    for entry in entries:
        assert entry.grading is None
        assert entry.outcome is not None
        assert entry.outcome.taken is False
        assert entry.outcome.mae is None
        assert entry.outcome.r_multiple is None
        assert entry.setup is not None

    directions = {entry.setup.direction for entry in entries}
    assert directions == {Direction.LONG, Direction.SHORT}


def test_fixed_a_grade_analyst_with_auto_approval_gate_approves_and_resolves(make_candle):
    htf_candles, ltf_candles = generate_synthetic_series()
    # Extend the LTF stream so the LONG setup (entry 101.0, TP1 105) actually resolves.
    # Confirmed by running simulate_outcome directly against generate_synthetic_series's
    # unmodified LTF candles: LONG fills (at minute 156) but never touches stop/TP1/TP2
    # (mae=1.5, unresolved); SHORT already fills and resolves at TP1 unmodified (minute
    # 246 -> 247), so only LONG needs the appended candle below.
    ltf_candles = list(ltf_candles) + [make_candle(100, 106, 99.9, 105.5, minutes=250)]
    journal = FakeJournalStore()

    entries = run_paper_trading_session(
        htf_candles,
        ltf_candles,
        journal=journal,
        approval_gate=grade_auto_approval_gate(),
        analyst=FixedGradeAnalyst(),
        backtest_kwargs=_BACKTEST_KWARGS,
    )

    assert len(entries) == 2
    for entry in entries:
        assert entry.grading is not None
        assert entry.grading.grade == "A"
        assert entry.outcome is not None
        assert entry.outcome.taken is True

    long_entry = next(e for e in entries if e.setup.direction is Direction.LONG)
    short_entry = next(e for e in entries if e.setup.direction is Direction.SHORT)

    # LONG: entry 101.0, stop 96.5, TP1 105 -- fills at the displacement candle (minute 156)
    # and resolves at the appended TP1-touching candle (minute 250).
    assert long_entry.outcome.r_multiple == pytest.approx(4 / 4.5)
    assert long_entry.outcome.time_to_target == 94.0
    assert long_entry.outcome.mae == pytest.approx(1.5)

    # SHORT: entry 102.0, stop 107.5, TP1 99.5 -- fills at the displacement candle (minute 246)
    # and resolves one candle later (minute 247) which touches TP1 exactly.
    assert short_entry.outcome.r_multiple == pytest.approx(2.5 / 5.5)
    assert short_entry.outcome.time_to_target == 1.0
