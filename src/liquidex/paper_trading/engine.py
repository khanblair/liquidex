"""Phase 4 orchestration: wires the Phase 1 replay engine, the optional Phase 2 Analyst, the
human approval gate, and the outcome simulator into one simulated paper-trading session, per
project doc Section 8's Phase 4 roadmap ("Deploy in simulated live mode with a human approval
gate") and Section 4.6 (the journal logs every setup, taken or not).
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import Any

from liquidex.backtest.engine import run_backtest
from liquidex.grading.analyst import Analyst, SetupGrading
from liquidex.journal.store import JournalEntry, JournalStore, TradeOutcome
from liquidex.killzones import determine_session, to_new_york_time
from liquidex.models import Candle
from liquidex.paper_trading.approval import ApprovalGate
from liquidex.paper_trading.outcome import simulate_outcome

_UNTAKEN = TradeOutcome(taken=False, mae=None, time_to_target=None, slippage=None, r_multiple=None)


def run_paper_trading_session(
    htf_candles: Sequence[Candle],
    ltf_candles: Sequence[Candle],
    *,
    journal: JournalStore,
    approval_gate: ApprovalGate,
    analyst: Analyst | None = None,
    symbol: str | None = None,
    backtest_kwargs: dict[str, Any] | None = None,
) -> list[JournalEntry]:
    result = run_backtest(htf_candles, ltf_candles, **(backtest_kwargs or {}))

    entries: list[JournalEntry] = []
    for setup in result.setups:
        # Grading and outcome simulation are guarded independently so one setup's failure
        # degrades to an ungraded/untaken log entry instead of aborting the whole session
        # and losing every remaining setup -- per doc Section 4.6's "every setup, taken or
        # not, is logged" invariant, a failure must never mean "not logged at all."
        grading: SetupGrading | None = None
        try:
            if analyst is not None:
                session = determine_session(to_new_york_time(setup.sweep.swept_at))
                grading = analyst.grade(
                    setup,
                    symbol=symbol,
                    killzone_session=session.name if session is not None else None,
                )
        except Exception as exc:
            # Degrade to an ungraded entry (see the module docstring) -- but still trace it,
            # so a real bug here isn't indistinguishable from "no Analyst configured."
            print(f"Setup grading failed, logging ungraded: {exc}", file=sys.stderr)
            grading = None

        outcome = _UNTAKEN
        try:
            if approval_gate(setup, grading):
                outcome = simulate_outcome(setup, ltf_candles)
        except Exception as exc:
            print(f"Outcome simulation failed, logging as untaken: {exc}", file=sys.stderr)
            outcome = _UNTAKEN

        entry = JournalEntry(
            logged_at=setup.structure_shift.displacement_candle.open_time,
            setup=setup,
            grading=grading,
            outcome=outcome,
        )
        journal.append(entry)
        entries.append(entry)

    return entries
