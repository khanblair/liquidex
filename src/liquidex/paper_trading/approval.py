"""The human approval gate (project doc Section 4.5: "Liquidex proposes, the trader confirms")
and Section 2's mandatory human-in-the-loop step before any order is treated as taken.
"""

from __future__ import annotations

from collections.abc import Callable

from liquidex.grading.analyst import SetupGrading
from liquidex.models import CandidateSetup

ApprovalGate = Callable[[CandidateSetup, SetupGrading | None], bool]
"""An approval gate only ever sees a ``CandidateSetup`` and its (optional) grade -- never any
LTF candle that occurs after the setup formed. Giving it access to future price action would
make it an oracle rather than a stand-in for a human deciding *before* the outcome is known,
which defeats the entire point of the Section 2 approval gate.
"""


def cli_approval_gate(setup: CandidateSetup, grading: SetupGrading | None) -> bool:
    print(f"Direction: {setup.direction.value}")
    print(f"Entry ({setup.entry.method}): {setup.entry.price}")
    print(f"Stop loss: {setup.levels.stop_loss}")
    print(f"Take profit 1: {setup.levels.take_profit_1}")
    print(f"Take profit 2: {setup.levels.take_profit_2}")
    if grading is not None:
        print(f"Grade: {grading.grade} (rationale: {grading.rationale})")
    else:
        print("Grade: none")

    answer = input("Approve this setup? [y/N]: ")
    return answer.strip().lower() in ("y", "yes")


def grade_auto_approval_gate(
    approve_grades: frozenset[str] = frozenset({"A", "B"}),
) -> ApprovalGate:
    """Auto-approve iff a grade exists and falls in ``approve_grades``.

    Ungraded setups (``grading is None``) are always rejected: auto-approving a setup nobody
    -- human or Analyst -- ever looked at would silently reintroduce the fully-autonomous
    execution that Section 2 rules out of scope for v1.
    """

    def _gate(setup: CandidateSetup, grading: SetupGrading | None) -> bool:
        return grading is not None and grading.grade in approve_grades

    return _gate
