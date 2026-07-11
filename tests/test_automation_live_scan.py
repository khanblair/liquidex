from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import liquidex.automation.live_scan as live_scan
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


def _make_setup(direction: Direction) -> CandidateSetup:
    return CandidateSetup(
        direction=direction,
        reference=ReferenceRange(
            high=110, low=100, equilibrium=105, formed_at=datetime(2026, 1, 1)
        ),
        sweep=Sweep(
            direction=direction,
            extreme=97 if direction is Direction.LONG else 111,
            swept_at=datetime(2026, 1, 1),
        ),
        structure_shift=StructureShift(
            direction=direction,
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


class _FakeClient:
    def __init__(self, htf_candles: list[object], ltf_candles: list[object]) -> None:
        self._htf_candles = htf_candles
        self._ltf_candles = ltf_candles

    def fetch_series(
        self,
        symbol: str,
        interval: str,
        outputsize: int = 30,
        timezone: str | None = None,
    ) -> list[object]:
        assert symbol == live_scan.SYMBOL
        assert timezone == "UTC"
        return self._htf_candles if interval == live_scan.HTF_INTERVAL else self._ltf_candles


def test_run_live_scan_notifies_no_setups_message_when_none_found(monkeypatch):
    htf_candles = ["htf-1"]
    ltf_candles = ["ltf-1"]
    monkeypatch.setattr(
        live_scan, "TwelveDataClient", lambda: _FakeClient(htf_candles, ltf_candles)
    )

    def fake_run_backtest(htf, ltf, **kwargs):
        assert htf == htf_candles
        assert ltf == ltf_candles
        assert kwargs["stop_buffer"] == live_scan.STOP_BUFFER
        return SimpleNamespace(setups=[])

    monkeypatch.setattr(live_scan, "run_backtest", fake_run_backtest)

    def analyst_should_not_be_constructed():
        raise AssertionError("DeepSeekAnalyst must not be constructed when there are no setups")

    monkeypatch.setattr(live_scan, "DeepSeekAnalyst", analyst_should_not_be_constructed)

    notified = []
    monkeypatch.setattr(
        live_scan, "notify_discord", lambda url, msg: notified.append((url, msg))
    )

    live_scan.run_live_scan("https://discord.example/webhook")

    assert len(notified) == 1
    url, msg = notified[0]
    assert url == "https://discord.example/webhook"
    assert "EUR/USD" in msg


def test_run_live_scan_grades_and_notifies_for_each_setup(monkeypatch):
    monkeypatch.setattr(live_scan, "TwelveDataClient", lambda: _FakeClient([], []))

    setups = [_make_setup(Direction.LONG), _make_setup(Direction.SHORT)]
    monkeypatch.setattr(live_scan, "run_backtest", lambda *a, **k: SimpleNamespace(setups=setups))

    fixed_grading = SetupGrading(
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
        rationale="test rationale",
    )

    grade_calls = []

    class FakeAnalyst:
        def grade(
            self,
            setup: CandidateSetup,
            *,
            symbol: str | None = None,
            killzone_session: str | None = None,
        ) -> SetupGrading:
            grade_calls.append((setup.direction, symbol, killzone_session))
            return fixed_grading

    monkeypatch.setattr(live_scan, "DeepSeekAnalyst", FakeAnalyst)

    notified = []
    monkeypatch.setattr(live_scan, "notify_discord", lambda url, msg: notified.append(msg))

    live_scan.run_live_scan("https://discord.example/webhook")

    assert len(notified) == 2
    assert all("Grade: **A**" in msg for msg in notified)
    assert any("LONG" in msg for msg in notified)
    assert any("SHORT" in msg for msg in notified)

    # _make_setup's swept_at (2026-01-01 00:00 UTC) is 2025-12-31 19:00 EST -- inside the
    # Asian Range killzone (18:00-21:00) -- so both calls should carry that real context,
    # not None, proving the killzone/symbol grounding actually reaches the Analyst.
    assert len(grade_calls) == 2
    for _direction, symbol, killzone_session in grade_calls:
        assert symbol == "EUR/USD"
        assert killzone_session == "ASIAN_RANGE"


def test_run_live_scan_reports_one_setup_failure_without_dropping_the_rest(monkeypatch):
    """One setup's grading failure must not silently drop every subsequent setup found
    in the same run -- each is graded/notified independently."""
    monkeypatch.setattr(live_scan, "TwelveDataClient", lambda: _FakeClient([], []))

    setups = [_make_setup(Direction.LONG), _make_setup(Direction.SHORT)]
    monkeypatch.setattr(live_scan, "run_backtest", lambda *a, **k: SimpleNamespace(setups=setups))

    fixed_grading = SetupGrading(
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
        rationale="test rationale",
    )

    class FlakyAnalyst:
        def __init__(self) -> None:
            self._calls = 0

        def grade(self, setup, *, symbol=None, killzone_session=None):
            self._calls += 1
            if self._calls == 1:
                raise RuntimeError("DeepSeek unavailable")
            return fixed_grading

    monkeypatch.setattr(live_scan, "DeepSeekAnalyst", FlakyAnalyst)

    notified = []
    monkeypatch.setattr(live_scan, "notify_discord", lambda url, msg: notified.append(msg))

    live_scan.run_live_scan("https://discord.example/webhook")

    assert len(notified) == 2
    assert "live_scan setup" in notified[0]
    assert "DeepSeek unavailable" in notified[0]
    assert "Grade: **A**" in notified[1]


def test_main_returns_1_when_webhook_url_missing(monkeypatch):
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)

    assert live_scan.main() == 1


def test_main_returns_0_on_success(monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.example/webhook")
    monkeypatch.setattr(live_scan, "run_live_scan", lambda webhook_url: None)

    assert live_scan.main() == 0


def test_main_notifies_error_and_returns_1_on_failure(monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.example/webhook")

    def failing_run_live_scan(webhook_url: str) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(live_scan, "run_live_scan", failing_run_live_scan)

    notified = []
    monkeypatch.setattr(live_scan, "notify_discord", lambda url, msg: notified.append(msg))

    assert live_scan.main() == 1
    assert len(notified) == 1
    assert "live_scan" in notified[0]
    assert "boom" in notified[0]


def test_main_survives_discord_itself_failing_during_error_reporting(monkeypatch, capsys):
    """If the original failure IS Discord-related, the fallback error notification must not
    itself raise uncaught -- there's no other channel left to report through, so this must
    degrade to a clean return code instead of crashing the process."""
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.example/webhook")

    def failing_run_live_scan(webhook_url: str) -> None:
        raise RuntimeError("boom")

    def failing_notify_discord(url: str, msg: str) -> None:
        raise Exception("webhook is down too")

    monkeypatch.setattr(live_scan, "run_live_scan", failing_run_live_scan)
    monkeypatch.setattr(live_scan, "notify_discord", failing_notify_discord)

    assert live_scan.main() == 1
    assert "webhook is down too" in capsys.readouterr().err
