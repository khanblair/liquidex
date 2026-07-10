"""Phase 2 interface (not implemented) — see docs/liquidex_project_document.md, Section 12.1.

``SetupGrading`` mirrors the JSON schema in the Analyst prompt template exactly, so that
once Phase 2 wires in the DeepSeek API, responses can be parsed straight into this shape.
"""

from __future__ import annotations

import dataclasses
from typing import Literal, Protocol

from liquidex.models import CandidateSetup

Grade = Literal["A", "B", "C", "VOID"]


@dataclasses.dataclass(frozen=True, slots=True)
class ConfluenceFactors:
    poi_quality: int
    htf_trend_alignment: int
    named_liquidity_pool: bool
    killzone_timing: int
    ltf_displacement_quality: int
    smt_divergence: bool | None


@dataclasses.dataclass(frozen=True, slots=True)
class SetupGrading:
    grade: Grade
    confluence_score: int
    factors: ConfluenceFactors
    rationale: str


class Analyst(Protocol):
    """Grades a mechanically valid ``CandidateSetup`` via the DeepSeek Analyst layer."""

    def grade(self, setup: CandidateSetup) -> SetupGrading: ...
