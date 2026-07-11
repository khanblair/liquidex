from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from liquidex.grading.analyst import ConfluenceFactors, SetupGrading
from liquidex.journal.reviewer import DeepSeekReviewer, ReflectionError
from liquidex.journal.store import JournalEntry, TradeOutcome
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

_ENTRIES = [
    JournalEntry(
        logged_at=datetime(2026, 1, 1, 0, 10), setup=_SETUP, grading=_GRADING, outcome=_OUTCOME
    ),
    JournalEntry(logged_at=datetime(2026, 1, 2), setup=_SETUP, grading=None, outcome=None),
]

_VALID_PAYLOAD = {
    "sample_size": 2,
    "findings": [
        {
            "factor": "named_liquidity_pool",
            "observed_effect": "Trades with a named pool won 1/1 in this sample.",
            "confidence": "low",
        }
    ],
    "proposed_changes": [
        {
            "parameter": "smt_divergence_weight",
            "current_value": "0.15",
            "proposed_value": "0.05",
            "justification": "Sample too small to justify current weighting.",
        }
    ],
    "flags_for_human_review": ["Sample size is far below the 100-trade target."],
}


def _fake_response(content: str) -> Any:
    response = MagicMock()
    response.choices = [MagicMock(message=MagicMock(content=content))]
    return response


def _fake_client(*contents: str) -> Any:
    client = MagicMock()
    client.chat.completions.create.side_effect = [_fake_response(c) for c in contents]
    return client


def _fake_response_with_empty_choices() -> Any:
    response = MagicMock()
    response.choices = []
    return response


def test_reflect_raises_reflection_error_when_choices_is_empty():
    """An empty ``choices`` list must be treated as a retryable malformed response, not
    crash with an unhandled IndexError."""
    client = MagicMock()
    client.chat.completions.create.side_effect = [
        _fake_response_with_empty_choices(),
        _fake_response_with_empty_choices(),
    ]
    reviewer = DeepSeekReviewer(client=client)

    with pytest.raises(ReflectionError):
        reviewer.reflect(_ENTRIES)

    assert client.chat.completions.create.call_count == 2


def test_reflect_returns_populated_reflection_report_on_valid_response():
    client = _fake_client(json.dumps(_VALID_PAYLOAD))
    reviewer = DeepSeekReviewer(client=client)

    report = reviewer.reflect(_ENTRIES)

    assert report.sample_size == 2
    assert report.findings[0].factor == "named_liquidity_pool"
    assert report.findings[0].confidence == "low"
    assert report.proposed_changes[0].parameter == "smt_divergence_weight"
    assert report.flags_for_human_review == _VALID_PAYLOAD["flags_for_human_review"]
    assert client.chat.completions.create.call_count == 1


def test_reflect_retries_once_on_malformed_first_response():
    client = _fake_client("not json", json.dumps(_VALID_PAYLOAD))
    reviewer = DeepSeekReviewer(client=client)

    report = reviewer.reflect(_ENTRIES)

    assert report.sample_size == 2
    assert client.chat.completions.create.call_count == 2


def test_reflect_raises_reflection_error_after_two_malformed_responses():
    client = _fake_client("not json", "still not json")
    reviewer = DeepSeekReviewer(client=client)

    with pytest.raises(ReflectionError):
        reviewer.reflect(_ENTRIES)

    assert client.chat.completions.create.call_count == 2


def test_reflect_raises_on_response_missing_required_fields():
    incomplete = {"sample_size": 2, "findings": []}
    client = _fake_client(json.dumps(incomplete), json.dumps(incomplete))
    reviewer = DeepSeekReviewer(client=client)

    with pytest.raises(ReflectionError):
        reviewer.reflect(_ENTRIES)

    assert client.chat.completions.create.call_count == 2


def test_missing_api_key_raises_at_construction_not_at_reflect_time(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    with pytest.raises((ValueError, RuntimeError)):
        DeepSeekReviewer()


@pytest.mark.skipif(
    not os.environ.get("DEEPSEEK_API_KEY"), reason="requires a real DEEPSEEK_API_KEY"
)
def test_live_reflection_against_real_api():
    reviewer = DeepSeekReviewer()

    report = reviewer.reflect(_ENTRIES)

    assert report.sample_size >= 0
    assert isinstance(report.findings, list)
    assert isinstance(report.proposed_changes, list)
    assert isinstance(report.flags_for_human_review, list)
