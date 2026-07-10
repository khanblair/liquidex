from __future__ import annotations

from datetime import datetime

import pytest

from liquidex.grading.analyst import ConfluenceFactors, SetupGrading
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
from liquidex.paper_trading.approval import cli_approval_gate, grade_auto_approval_gate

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
        ),
        fvg_high=101.5,
        fvg_low=100.5,
    ),
    entry=EntryZone(method="fvg_0_5", price=101.0),
    levels=TradeLevels(stop_loss=96.5, take_profit_1=105, take_profit_2=110),
)


def _grading(grade: str) -> SetupGrading:
    return SetupGrading(
        grade=grade,  # type: ignore[arg-type]
        confluence_score=80,
        factors=ConfluenceFactors(
            poi_quality=8,
            htf_trend_alignment=7,
            named_liquidity_pool=True,
            killzone_timing=6,
            ltf_displacement_quality=9,
            smt_divergence=None,
        ),
        rationale="Clean displacement through a named pool.",
    )


@pytest.mark.parametrize("raw_input", ["y", "Y", "yes", "YES", "Yes"])
def test_cli_approval_gate_approves_on_yes_variants(monkeypatch, raw_input):
    monkeypatch.setattr("builtins.input", lambda _: raw_input)
    assert cli_approval_gate(_SETUP, None) is True


@pytest.mark.parametrize("raw_input", ["n", "no", "", "   ", "maybe", "yep"])
def test_cli_approval_gate_rejects_on_anything_else(monkeypatch, raw_input):
    monkeypatch.setattr("builtins.input", lambda _: raw_input)
    assert cli_approval_gate(_SETUP, None) is False


def test_cli_approval_gate_prints_setup_and_grade_summary(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "y")
    cli_approval_gate(_SETUP, _grading("A"))
    out = capsys.readouterr().out
    assert "long" in out
    assert "101.0" in out
    assert "96.5" in out
    assert "105" in out
    assert "110" in out
    assert "A" in out


def test_grade_auto_approval_gate_approves_default_grades():
    gate = grade_auto_approval_gate()
    assert gate(_SETUP, _grading("A")) is True
    assert gate(_SETUP, _grading("B")) is True


def test_grade_auto_approval_gate_rejects_grades_outside_the_set():
    gate = grade_auto_approval_gate()
    assert gate(_SETUP, _grading("C")) is False
    assert gate(_SETUP, _grading("VOID")) is False


def test_grade_auto_approval_gate_rejects_when_ungraded():
    gate = grade_auto_approval_gate()
    assert gate(_SETUP, None) is False


def test_grade_auto_approval_gate_respects_custom_grade_set():
    gate = grade_auto_approval_gate(frozenset({"C"}))
    assert gate(_SETUP, _grading("C")) is True
    assert gate(_SETUP, _grading("A")) is False
