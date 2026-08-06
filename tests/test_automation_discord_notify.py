from __future__ import annotations

import dataclasses
import json
import urllib.request
from datetime import datetime

import pytest

import liquidex.automation.discord_notify as discord_notify
from liquidex.automation.discord_notify import (
    DiscordNotifyError,
    InstrumentScanResult,
    format_error_message,
    format_scan_summary_message,
    format_setup_message,
    notify_discord,
)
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

_SETUP = CandidateSetup(
    direction=Direction.LONG,
    reference=ReferenceRange(high=110, low=100, equilibrium=105, formed_at=datetime(2026, 1, 1)),
    sweep=Sweep(direction=Direction.LONG, extreme=97, swept_at=datetime(2026, 1, 1, 0, 4)),
    structure_shift=StructureShift(
        direction=Direction.LONG,
        displacement_candle=Candle(
            open_time=datetime(2026, 1, 1, 0, 7), open=100.2, high=103.2, low=100.0, close=103.0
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


def test_notify_discord_posts_json_content_via_injected_poster():
    calls = []

    def fake_post(url: str, payload: bytes) -> None:
        calls.append((url, json.loads(payload)))

    notify_discord("https://discord.example/webhook", "hello world", post=fake_post)

    assert len(calls) == 1
    url, body = calls[0]
    assert url == "https://discord.example/webhook"
    assert body == {"content": "hello world"}


def test_default_post_sets_a_non_default_user_agent(monkeypatch):
    """Discord's webhook endpoint 403s requests carrying Python's default urllib
    User-Agent (confirmed against the live API) -- this must never regress silently."""
    captured_requests = []

    class _FakeResponse:
        def __enter__(self) -> _FakeResponse:
            return self

        def __exit__(self, *exc_info: object) -> None:
            return None

    def fake_urlopen(request: urllib.request.Request, timeout: int = 10) -> _FakeResponse:
        captured_requests.append(request)
        return _FakeResponse()

    monkeypatch.setattr(discord_notify.urllib.request, "urlopen", fake_urlopen)

    discord_notify._default_post("https://discord.example/webhook", b'{"content": "hi"}')

    assert len(captured_requests) == 1
    user_agent = captured_requests[0].get_header("User-agent")
    assert user_agent is not None
    assert "python-urllib" not in user_agent.lower()


def test_notify_discord_propagates_poster_errors():
    def failing_post(url: str, payload: bytes) -> None:
        raise DiscordNotifyError("Discord webhook returned HTTP 404: Not Found")

    with pytest.raises(DiscordNotifyError):
        notify_discord("https://discord.example/webhook", "hello", post=failing_post)


def test_format_setup_message_includes_grade_and_rationale_when_graded():
    message = format_setup_message(_SETUP, _GRADING)

    assert "LONG" in message
    assert "101.0" in message
    assert "96.5" in message
    assert "Grade: **A**" in message
    assert _GRADING.rationale in message


def test_format_setup_message_notes_no_grade_when_ungraded():
    message = format_setup_message(_SETUP, None)

    assert "Grade: none" in message
    assert "P&L" not in message


def test_format_setup_message_includes_pnl_projection_for_graded_setup():
    # _SETUP: entry=101, stop=96.5 (1R=4.5), tp1=105 (+0.888..R), tp2=110 (+2R).
    # Grade A -> Tier A risk range 1-2% of the $100 account_size = $1..$2.
    message = format_setup_message(_SETUP, _GRADING, account_size=100.0)

    assert "Tier A" in message
    assert "1-2% risk" in message
    assert "SL -$2.00 to -$1.00" in message
    assert "TP1 +$0.89 to +$1.78" in message
    assert "TP2 +$2.00 to +$4.00" in message
    assert "not a prediction" in message


def test_format_setup_message_shows_flat_amount_when_tier_risk_has_no_range():
    grading_b = dataclasses.replace(_GRADING, grade="B")

    message = format_setup_message(_SETUP, grading_b, account_size=100.0)

    assert "Tier B" in message
    assert "0.5% risk" in message
    assert "SL -$0.50" in message
    assert "-$0.50 to" not in message  # collapsed to a single value, not a degenerate range


def test_format_setup_message_skips_pnl_projection_for_void_grade():
    grading_void = dataclasses.replace(_GRADING, grade="VOID")

    message = format_setup_message(_SETUP, grading_void, account_size=100.0)

    assert "Grade: **VOID**" in message
    assert "No P&L projection" in message
    assert "should not be traded" in message
    assert "SL " not in message


def test_format_scan_summary_message_reports_no_setups_per_instrument():
    results = [
        InstrumentScanResult(symbol="EUR/USD", graded_setups=[]),
        InstrumentScanResult(symbol="XAU/USD", graded_setups=[]),
    ]

    message = format_scan_summary_message(results)

    assert "EUR/USD — no setups" in message
    assert "XAU/USD — no setups" in message


def test_format_scan_summary_message_compares_instruments_with_setups():
    results = [
        InstrumentScanResult(symbol="EUR/USD", graded_setups=[]),
        InstrumentScanResult(symbol="XAU/USD", graded_setups=[(_SETUP, _GRADING)]),
    ]

    message = format_scan_summary_message(results)

    assert "EUR/USD — no setups" in message
    assert "XAU/USD — 1 setup" in message
    assert "LONG" in message
    assert "Grade A" in message


def test_format_scan_summary_message_notes_ungraded_setups():
    results = [InstrumentScanResult(symbol="XAU/USD", graded_setups=[(_SETUP, None)])]

    message = format_scan_summary_message(results)

    assert "Grade ungraded" in message


def test_format_scan_summary_message_pluralizes_multiple_setups():
    results = [
        InstrumentScanResult(
            symbol="XAU/USD", graded_setups=[(_SETUP, _GRADING), (_SETUP, _GRADING)]
        )
    ]

    message = format_scan_summary_message(results)

    assert "2 setups" in message


def test_format_error_message_includes_context_and_exception_type():
    message = format_error_message("live_scan", ValueError("boom"))

    assert "live_scan" in message
    assert "ValueError" in message
    assert "boom" in message
