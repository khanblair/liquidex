"""Unattended entrypoint: real market candles -> CRT detection -> DeepSeek grade -> Discord.

Invoked by ``.github/workflows/live_scan.yml`` on a schedule with no human present. Scans
every instrument in ``INSTRUMENTS`` sequentially in the same run (a handful of Twelve Data
calls per instrument, well inside free-tier limits) and posts one comparison summary at the
end alongside each individual setup's detail message. Per the "detect + grade + notify only"
scope chosen for this first pass, this pipeline holds no state between runs: it re-scans the
same rolling candle window every time and does not track which setups were already reported.
A setup that's still inside the fetch window across two consecutive runs will be notified
again -- deduplication would need a persisted store (the "also simulate paper trading" scope
that was explicitly deferred), so it's a known and accepted limitation of this simpler
design, not an oversight.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from datetime import timedelta

from liquidex.automation.discord_notify import (
    InstrumentScanResult,
    format_error_message,
    format_scan_summary_message,
    format_setup_message,
    notify_discord,
)
from liquidex.backtest.engine import run_backtest
from liquidex.grading.analyst import DeepSeekAnalyst, SetupGrading
from liquidex.killzones import determine_session, is_in_any_killzone, to_new_york_time
from liquidex.marketdata.twelvedata import TwelveDataClient
from liquidex.models import CandidateSetup, Candle

HTF_INTERVAL = "1h"
LTF_INTERVAL = "15min"
HTF_OUTPUTSIZE = 60
LTF_OUTPUTSIZE = 200
LTF_HORIZON = timedelta(hours=4)
ACCOUNT_SIZE_USD = 100.0
"""Purely a display assumption for the P&L figures in each Discord setup message -- this
project places no real orders, so there is no actual connected account to read a balance
from. Change this constant to match your real account size."""


@dataclass(frozen=True)
class InstrumentConfig:
    symbol: str
    stop_buffer: float
    """Sweep-wick stop buffer in the instrument's own price units (guide Section 7.1). FX's
    3-pip buffer is far too tight for Gold's much larger price scale and the "deep, violent
    sweep wicks" Section 9.5 calls out -- hence a per-instrument value rather than one shared
    constant."""


INSTRUMENTS = [
    InstrumentConfig(symbol="EUR/USD", stop_buffer=0.0003),
    InstrumentConfig(symbol="XAU/USD", stop_buffer=2.0),
]


def _real_killzone_oracle(candle: Candle) -> bool:
    """I-4 enforcement for the live scanner: real DST-aware UTC -> America/New_York
    conversion via ``killzones.to_new_york_time``, not a guess or fixed offset."""
    return is_in_any_killzone(to_new_york_time(candle.open_time))


def _safe_notify(webhook_url: str, content: str) -> None:
    """Best-effort Discord notification for error-reporting paths -- swallows its own
    failure so a broken webhook (the very thing being reported) can't crash the process
    while trying to report it."""
    try:
        notify_discord(webhook_url, content)
    except Exception as exc:
        print(f"Failed to post Discord notification: {exc}", file=sys.stderr)


def _scan_instrument(
    client: TwelveDataClient, instrument: InstrumentConfig, webhook_url: str
) -> InstrumentScanResult:
    htf_candles = client.fetch_series(
        instrument.symbol, HTF_INTERVAL, outputsize=HTF_OUTPUTSIZE, timezone="UTC"
    )
    ltf_candles = client.fetch_series(
        instrument.symbol, LTF_INTERVAL, outputsize=LTF_OUTPUTSIZE, timezone="UTC"
    )

    result = run_backtest(
        htf_candles,
        ltf_candles,
        stop_buffer=instrument.stop_buffer,
        ltf_horizon=LTF_HORIZON,
        killzone_oracle=_real_killzone_oracle,
    )

    if not result.setups:
        return InstrumentScanResult(symbol=instrument.symbol, graded_setups=[])

    analyst = DeepSeekAnalyst()
    graded_setups: list[tuple[CandidateSetup, SetupGrading | None]] = []
    for setup in result.setups:
        grading: SetupGrading | None = None
        try:
            ny_time = to_new_york_time(setup.sweep.swept_at)
            session = determine_session(ny_time)
            grading = analyst.grade(
                setup,
                symbol=instrument.symbol,
                killzone_session=session.name if session is not None else None,
            )
            notify_discord(
                webhook_url,
                format_setup_message(setup, grading, account_size=ACCOUNT_SIZE_USD),
            )
        except Exception as exc:
            # One setup's grading/notification failure must not silently drop every
            # subsequent setup found in this same run -- each is reported independently.
            _safe_notify(webhook_url, format_error_message(f"live_scan {instrument.symbol}", exc))
        graded_setups.append((setup, grading))

    return InstrumentScanResult(symbol=instrument.symbol, graded_setups=graded_setups)


def run_live_scan(webhook_url: str) -> None:
    client = TwelveDataClient()
    results: list[InstrumentScanResult] = []
    for instrument in INSTRUMENTS:
        try:
            results.append(_scan_instrument(client, instrument, webhook_url))
        except Exception as exc:
            # One instrument's fetch/backtest failure must not prevent the other
            # instrument(s) from being scanned and reported in the same run.
            _safe_notify(webhook_url, format_error_message(f"live_scan {instrument.symbol}", exc))

    if results:
        notify_discord(webhook_url, format_scan_summary_message(results))


def main() -> int:
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL")
    if not webhook_url:
        print("DISCORD_WEBHOOK_URL not set; cannot run live scan.", file=sys.stderr)
        return 1

    try:
        run_live_scan(webhook_url)
    except Exception as exc:
        _safe_notify(webhook_url, format_error_message("live_scan", exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
