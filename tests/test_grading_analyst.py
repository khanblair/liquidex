from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from liquidex.grading.analyst import DeepSeekAnalyst, GradingError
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

_VALID_PAYLOAD = {
    "grade": "A",
    "confluence_score": 82,
    "factors": {
        "poi_quality": 8,
        "htf_trend_alignment": 7,
        "named_liquidity_pool": True,
        "killzone_timing": 6,
        "ltf_displacement_quality": 9,
        "smt_divergence": None,
    },
    "rationale": "Strong HTF alignment with a clean displacement leg through a named pool.",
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


def test_grade_raises_grading_error_when_choices_is_empty():
    """An empty ``choices`` list (seen from real providers on certain failure modes) must be
    treated as a retryable malformed response, not crash with an unhandled IndexError."""
    client = MagicMock()
    client.chat.completions.create.side_effect = [
        _fake_response_with_empty_choices(),
        _fake_response_with_empty_choices(),
    ]
    analyst = DeepSeekAnalyst(client=client)

    with pytest.raises(GradingError):
        analyst.grade(_SETUP)

    assert client.chat.completions.create.call_count == 2


def test_grade_returns_populated_setup_grading_on_valid_response():
    client = _fake_client(json.dumps(_VALID_PAYLOAD))
    analyst = DeepSeekAnalyst(client=client)

    grading = analyst.grade(_SETUP)

    assert grading.grade == "A"
    assert grading.confluence_score == 82
    assert grading.factors.poi_quality == 8
    assert grading.factors.named_liquidity_pool is True
    assert grading.factors.smt_divergence is None
    assert grading.rationale == _VALID_PAYLOAD["rationale"]
    assert client.chat.completions.create.call_count == 1


def test_grade_retries_once_on_malformed_first_response():
    client = _fake_client("not json", json.dumps(_VALID_PAYLOAD))
    analyst = DeepSeekAnalyst(client=client)

    grading = analyst.grade(_SETUP)

    assert grading.grade == "A"
    assert client.chat.completions.create.call_count == 2


def test_grade_raises_grading_error_after_two_malformed_responses():
    client = _fake_client("not json", "still not json")
    analyst = DeepSeekAnalyst(client=client)

    with pytest.raises(GradingError):
        analyst.grade(_SETUP)

    assert client.chat.completions.create.call_count == 2


def test_grade_raises_on_response_missing_required_fields():
    incomplete = {"grade": "A", "confluence_score": 82}
    client = _fake_client(json.dumps(incomplete), json.dumps(incomplete))
    analyst = DeepSeekAnalyst(client=client)

    with pytest.raises(GradingError):
        analyst.grade(_SETUP)

    assert client.chat.completions.create.call_count == 2


def test_missing_api_key_raises_at_construction_not_at_grade_time(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    with pytest.raises((ValueError, RuntimeError)):
        DeepSeekAnalyst()


@pytest.mark.skipif(
    not os.environ.get("DEEPSEEK_API_KEY"), reason="requires a real DEEPSEEK_API_KEY"
)
def test_live_grading_against_real_api():
    analyst = DeepSeekAnalyst()

    grading = analyst.grade(_SETUP)

    assert grading.grade in ("A", "B", "C", "VOID")
    assert isinstance(grading.confluence_score, int)
    assert 0 <= grading.confluence_score <= 100
