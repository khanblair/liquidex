"""State 4 — Entry Optimization & Mitigation.

CRT guide, State 4: the entry is one of the FVG 0.5 (Consequent Encroachment), the OTE zone
(62%-79% retracement of the displacement leg), or the open of the LTF Order Block / Breaker
Block that initiated the shift. The OTE zone is reported here as its midpoint (70.5%
retracement) rather than a range, since ``EntryZone`` models a single limit price.
"""

from __future__ import annotations

from typing import Literal

from liquidex.models import EntryZone, StructureShift

EntryMethod = Literal["fvg_0_5", "ote", "ob_open"]

_OTE_MIDPOINT = 0.705


def calculate_entry_zone(
    shift: StructureShift,
    method: EntryMethod,
    *,
    leg_start: float | None = None,
    leg_end: float | None = None,
    ob_open: float | None = None,
) -> EntryZone:
    if method == "fvg_0_5":
        return EntryZone(method=method, price=(shift.fvg_high + shift.fvg_low) / 2.0)

    if method == "ote":
        if leg_start is None or leg_end is None:
            raise ValueError("ote entry requires leg_start and leg_end")
        price = leg_start + (1 - _OTE_MIDPOINT) * (leg_end - leg_start)
        return EntryZone(method=method, price=price)

    if method == "ob_open":
        if ob_open is None:
            raise ValueError("ob_open entry requires ob_open")
        return EntryZone(method=method, price=ob_open)

    raise ValueError(f"unknown entry method: {method}")
