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
    """Serves fixed HTF/LTF candles per symbol, keyed by ``live_scan.INSTRUMENTS`` order."""

    def __init__(self, per_symbol: dict[str, tuple[list[object], list[object]]]) -> None:
        self._per_symbol = per_symbol

    def fetch_series(
        self,
        symbol: str,
        interval: str,
        outputsize: int = 30,
        timezone: str | None = None,
    ) -> list[object]:
        assert timezone == "UTC"
        htf_candles, ltf_candles = self._per_symbol[symbol]
        return htf_candles if interval == live_scan.HTF_INTERVAL else ltf_candles


def _empty_client() -> _FakeClient:
    return _FakeClient({instrument.symbol: ([], []) for instrument in live_scan.INSTRUMENTS})


def test_run_live_scan_notifies_summary_with_no_setups_for_every_instrument(monkeypatch):
    monkeypatch.setattr(live_scan, "TwelveDataClient", _empty_client)
    monkeypatch.setattr(live_scan, "run_backtest", lambda *a, **k: SimpleNamespace(setups=[]))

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
    for instrument in live_scan.INSTRUMENTS:
        assert f"{instrument.symbol} — no setups" in msg


def test_run_live_scan_grades_and_notifies_for_each_setup(monkeypatch):
    monkeypatch.setattr(live_scan, "TwelveDataClient", _empty_client)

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

    # 2 setups returned for each of the 2 configured instruments, plus one summary message.
    setup_messages = [msg for msg in notified if "Grade: **A**" in msg]
    assert len(setup_messages) == 4
    assert any("LONG" in msg for msg in setup_messages)
    assert any("SHORT" in msg for msg in setup_messages)

    summary_messages = [msg for msg in notified if msg.startswith("**Liquidex live scan summary**")]
    assert len(summary_messages) == 1
    for instrument in live_scan.INSTRUMENTS:
        assert f"{instrument.symbol} — 2 setups" in summary_messages[0]

    # _make_setup's swept_at (2026-01-01 00:00 UTC) is 2025-12-31 19:00 EST -- inside the
    # Asian Range killzone (18:00-21:00) -- so every call should carry that real context, not
    # None, proving the killzone/symbol grounding actually reaches the Analyst per instrument.
    assert len(grade_calls) == 4
    called_symbols = {symbol for _direction, symbol, _session in grade_calls}
    assert called_symbols == {instrument.symbol for instrument in live_scan.INSTRUMENTS}
    for _direction, _symbol, killzone_session in grade_calls:
        assert killzone_session == "ASIAN_RANGE"


def test_run_live_scan_reports_one_setup_failure_without_dropping_the_rest(monkeypatch):
    """One setup's grading failure must not silently drop every subsequent setup found
    in the same run -- each is graded/notified independently."""
    monkeypatch.setattr(live_scan, "TwelveDataClient", _empty_client)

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

    calls = {"count": 0}

    class FlakyAnalyst:
        # Call count is shared across instrument scans (module-level dict, not per-instance)
        # so exactly one grade() call fails across the whole run, isolating the assertion to
        # "does one setup's failure drop the rest" rather than per-instrument analyst reuse.
        def grade(self, setup, *, symbol=None, killzone_session=None):
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("DeepSeek unavailable")
            return fixed_grading

    monkeypatch.setattr(live_scan, "DeepSeekAnalyst", FlakyAnalyst)

    notified = []
    monkeypatch.setattr(live_scan, "notify_discord", lambda url, msg: notified.append(msg))

    live_scan.run_live_scan("https://discord.example/webhook")

    error_messages = [msg for msg in notified if "DeepSeek unavailable" in msg]
    assert len(error_messages) == 1
    assert "live_scan EUR/USD" in error_messages[0]

    setup_messages = [msg for msg in notified if "Grade: **A**" in msg]
    assert len(setup_messages) == 3

    summary_messages = [msg for msg in notified if msg.startswith("**Liquidex live scan summary**")]
    assert len(summary_messages) == 1


def test_run_live_scan_reports_one_instrument_failure_without_dropping_the_rest(monkeypatch):
    """One instrument's fetch/backtest failure must not prevent the other instrument(s)
    from being scanned and reported in the same run."""

    class _FailingClient:
        def fetch_series(self, symbol, interval, outputsize=30, timezone=None):
            if symbol == "EUR/USD":
                raise RuntimeError("Twelve Data unavailable")
            return []

    monkeypatch.setattr(live_scan, "TwelveDataClient", _FailingClient)
    monkeypatch.setattr(live_scan, "run_backtest", lambda *a, **k: SimpleNamespace(setups=[]))

    notified = []
    monkeypatch.setattr(live_scan, "notify_discord", lambda url, msg: notified.append(msg))

    live_scan.run_live_scan("https://discord.example/webhook")

    error_messages = [msg for msg in notified if "Twelve Data unavailable" in msg]
    assert len(error_messages) == 1
    assert "live_scan EUR/USD" in error_messages[0]

    summary_messages = [msg for msg in notified if msg.startswith("**Liquidex live scan summary**")]
    assert len(summary_messages) == 1
    assert "EUR/USD" not in summary_messages[0]
    assert "XAU/USD — no setups" in summary_messages[0]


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
