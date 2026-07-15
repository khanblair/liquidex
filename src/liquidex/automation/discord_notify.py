"""Discord webhook notifications for the unattended live-scan pipeline.

The pipeline runs with no human watching it in real time, so every setup found -- and
every failure -- is posted to Discord rather than left silent, per the "always get
notified" requirement for a scanner that must run without human intervention.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from liquidex.grading.analyst import SetupGrading
from liquidex.models import CandidateSetup

Poster = Callable[[str, bytes], None]


@dataclass(frozen=True)
class InstrumentScanResult:
    """One instrument's outcome for a single live-scan run -- symbol plus every setup found,
    paired with its grade (``None`` if grading failed or was never attempted). Lives here
    rather than in ``live_scan.py`` so ``format_scan_summary_message`` doesn't need a
    circular import back into the module that already imports this one.
    """

    symbol: str
    graded_setups: Sequence[tuple[CandidateSetup, SetupGrading | None]]


class DiscordNotifyError(RuntimeError):
    """Raised when posting a Discord webhook message fails."""


def _default_post(url: str, payload: bytes) -> None:
    # Discord's webhook endpoint 403s requests with no (or Python's default) User-Agent --
    # confirmed against the real API: a bare `Python-urllib/3.x` UA is rejected outright.
    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Liquidex-LiveScan/1.0 (+https://github.com/khanblair/liquidex)",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            return
    except urllib.error.HTTPError as exc:
        raise DiscordNotifyError(f"Discord webhook returned HTTP {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise DiscordNotifyError(f"Discord webhook request failed: {exc.reason}") from exc


def notify_discord(webhook_url: str, content: str, *, post: Poster | None = None) -> None:
    poster = post if post is not None else _default_post
    payload = json.dumps({"content": content}).encode("utf-8")
    poster(webhook_url, payload)


def format_setup_message(setup: CandidateSetup, grading: SetupGrading | None) -> str:
    lines = [
        f"**New CRT setup detected — {setup.direction.value.upper()}**",
        f"Entry ({setup.entry.method}): `{setup.entry.price}`",
        f"Stop: `{setup.levels.stop_loss}`  |  TP1: `{setup.levels.take_profit_1}`  |  "
        f"TP2: `{setup.levels.take_profit_2}`",
    ]
    if grading is not None:
        lines.append(f"Grade: **{grading.grade}** (confluence {grading.confluence_score}/100)")
        lines.append(f"Rationale: {grading.rationale}")
    else:
        lines.append("Grade: none (no Analyst configured for this run)")
    return "\n".join(lines)


def format_scan_summary_message(results: Sequence[InstrumentScanResult]) -> str:
    """One comparison line per instrument, always sent at the end of a run -- so a fully
    quiet run still confirms every configured instrument was actually checked, and a run
    with setups shows at a glance which instrument(s) produced them.
    """
    lines = ["**Liquidex live scan summary**"]
    for result in results:
        if not result.graded_setups:
            lines.append(f"• {result.symbol} — no setups")
            continue

        count = len(result.graded_setups)
        noun = "setup" if count == 1 else "setups"
        details = ", ".join(
            f"{setup.direction.value.upper()} (Grade {grading.grade if grading else 'ungraded'})"
            for setup, grading in result.graded_setups
        )
        lines.append(f"• {result.symbol} — {count} {noun} ({details})")
    return "\n".join(lines)


def format_error_message(context: str, error: BaseException) -> str:
    return f"**Liquidex live scan failed** ({context}): `{type(error).__name__}: {error}`"
