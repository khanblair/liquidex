"""Unattended entrypoint: real EUR/USD candles -> CRT detection -> DeepSeek grade -> Discord.

Invoked by ``.github/workflows/live_scan.yml`` on a schedule with no human present. Per the
"detect + grade + notify only" scope chosen for this first pass, this pipeline holds no
state between runs: it re-scans the same rolling candle window every time and does not track
which setups were already reported. A setup that's still inside the fetch window across two
consecutive runs will be notified again -- deduplication would need a persisted store (the
"also simulate paper trading" scope that was explicitly deferred), so it's a known and
accepted limitation of this simpler design, not an oversight.
"""

from __future__ import annotations

import os
import sys
from datetime import timedelta

from liquidex.automation.discord_notify import (
    format_error_message,
    format_no_setups_message,
    format_setup_message,
    notify_discord,
)
from liquidex.backtest.engine import run_backtest
from liquidex.grading.analyst import DeepSeekAnalyst
from liquidex.killzones import determine_session, is_in_any_killzone, to_new_york_time
from liquidex.marketdata.twelvedata import TwelveDataClient
from liquidex.models import Candle

SYMBOL = "EUR/USD"
HTF_INTERVAL = "1h"
LTF_INTERVAL = "15min"
HTF_OUTPUTSIZE = 60
LTF_OUTPUTSIZE = 200
LTF_HORIZON = timedelta(hours=4)
STOP_BUFFER = 0.0003
"""3 pips on a 4/5-decimal FX pair -- the guide's Section 7.1 upper bound for the sweep-wick
stop buffer. A parameter, not a claim; tune per instrument if this scanner is ever pointed at
something other than EUR/USD."""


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


def run_live_scan(webhook_url: str) -> None:
    client = TwelveDataClient()
    htf_candles = client.fetch_series(
        SYMBOL, HTF_INTERVAL, outputsize=HTF_OUTPUTSIZE, timezone="UTC"
    )
    ltf_candles = client.fetch_series(
        SYMBOL, LTF_INTERVAL, outputsize=LTF_OUTPUTSIZE, timezone="UTC"
    )

    result = run_backtest(
        htf_candles,
        ltf_candles,
        stop_buffer=STOP_BUFFER,
        ltf_horizon=LTF_HORIZON,
        killzone_oracle=_real_killzone_oracle,
    )

    if not result.setups:
        notify_discord(webhook_url, format_no_setups_message(SYMBOL))
        return

    analyst = DeepSeekAnalyst()
    for setup in result.setups:
        try:
            ny_time = to_new_york_time(setup.sweep.swept_at)
            session = determine_session(ny_time)
            grading = analyst.grade(
                setup,
                symbol=SYMBOL,
                killzone_session=session.name if session is not None else None,
            )
            notify_discord(webhook_url, format_setup_message(setup, grading))
        except Exception as exc:
            # One setup's grading/notification failure must not silently drop every
            # subsequent setup found in this same run -- each is reported independently.
            _safe_notify(webhook_url, format_error_message("live_scan setup", exc))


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
