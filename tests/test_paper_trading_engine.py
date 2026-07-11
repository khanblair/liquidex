from __future__ import annotations

from datetime import timedelta

import pytest

from liquidex.backtest.data import generate_synthetic_series
from liquidex.grading.analyst import ConfluenceFactors, SetupGrading
from liquidex.journal.store import JournalEntry
from liquidex.killzones import determine_session, to_new_york_time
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

    def __init__(self) -> None:
        self.grade_calls: list[tuple[str | None, str | None]] = []

    def grade(
        self,
        setup: CandidateSetup,
        *,
        symbol: str | None = None,
        killzone_session: str | None = None,
    ) -> SetupGrading:
        self.grade_calls.append((symbol, killzone_session))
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


class FlakyAnalyst:
    """Grades "A" except on the first call, which raises -- for proving one setup's
    grading failure doesn't abort the whole session and lose every other entry."""

    def __init__(self) -> None:
        self._calls = 0

    def grade(
        self,
        setup: CandidateSetup,
        *,
        symbol: str | None = None,
        killzone_session: str | None = None,
    ) -> SetupGrading:
        self._calls += 1
        if self._calls == 1:
            raise RuntimeError("DeepSeek unavailable")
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


def test_one_setup_grading_failure_still_logs_every_setup():
    htf_candles, ltf_candles = generate_synthetic_series()
    journal = FakeJournalStore()

    entries = run_paper_trading_session(
        htf_candles,
        ltf_candles,
        journal=journal,
        approval_gate=grade_auto_approval_gate(),
        analyst=FlakyAnalyst(),
        backtest_kwargs=_BACKTEST_KWARGS,
    )

    assert len(entries) == 2
    assert journal.all_entries() == entries
    # The first setup's grade() call raised -- it must still be logged (ungraded, untaken)
    # rather than dropped, and the second setup must still be graded normally.
    assert entries[0].grading is None
    assert entries[0].outcome.taken is False
    assert entries[1].grading is not None
    assert entries[1].grading.grade == "A"


def test_one_setup_outcome_simulation_failure_still_logs_the_grade(monkeypatch):
    """A failure in ``simulate_outcome`` (not grading) must also degrade to a logged,
    untaken entry rather than lose the setup or the grade that was already computed."""
    import liquidex.paper_trading.engine as paper_trading_engine

    htf_candles, ltf_candles = generate_synthetic_series()
    journal = FakeJournalStore()

    call_count = 0
    real_simulate_outcome = paper_trading_engine.simulate_outcome

    def flaky_simulate_outcome(setup, candles):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("outcome simulation blew up")
        return real_simulate_outcome(setup, candles)

    monkeypatch.setattr(paper_trading_engine, "simulate_outcome", flaky_simulate_outcome)

    entries = run_paper_trading_session(
        htf_candles,
        ltf_candles,
        journal=journal,
        approval_gate=grade_auto_approval_gate(),
        analyst=FixedGradeAnalyst(),
        backtest_kwargs=_BACKTEST_KWARGS,
    )

    assert len(entries) == 2
    assert entries[0].grading is not None  # grading succeeded even though outcome sim didn't
    assert entries[0].grading.grade == "A"
    assert entries[0].outcome.taken is False
    assert entries[1].outcome.taken is True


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
    analyst = FixedGradeAnalyst()

    entries = run_paper_trading_session(
        htf_candles,
        ltf_candles,
        journal=journal,
        approval_gate=grade_auto_approval_gate(),
        analyst=analyst,
        symbol="EUR/USD",
        backtest_kwargs=_BACKTEST_KWARGS,
    )

    assert len(entries) == 2
    for entry in entries:
        assert entry.grading is not None
        assert entry.grading.grade == "A"
        assert entry.outcome is not None
        assert entry.outcome.taken is True

    # symbol/killzone_session must reach the Analyst -- mirrors what live_scan.py already
    # does, computed independently here to prove it's not just threading None through.
    assert len(analyst.grade_calls) == 2
    for entry, (symbol, killzone_session) in zip(entries, analyst.grade_calls, strict=True):
        assert symbol == "EUR/USD"
        expected_session = determine_session(to_new_york_time(entry.setup.sweep.swept_at))
        expected_name = expected_session.name if expected_session is not None else None
        assert killzone_session == expected_name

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
