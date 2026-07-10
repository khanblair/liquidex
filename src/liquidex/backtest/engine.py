"""Phase 1 interface (not implemented) — see docs/liquidex_project_document.md, Section 4.4."""

from __future__ import annotations

from typing import Protocol

from liquidex.models import CandidateSetup, Candle


class BacktestEngine(Protocol):
    """Replays historical HTF/LTF candles through ``CRTEngine`` to produce a distribution
    of candidate setups for offline analysis (walk-forward, per-session/instrument
    breakdowns, slippage modeling at the sweep-wick extreme)."""

    def run(self, htf_candles: list[Candle], ltf_candles: list[Candle]) -> list[CandidateSetup]: ...
