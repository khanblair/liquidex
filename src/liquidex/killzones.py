"""Section 6 — Session Timing & Killzones, plus Hard Invalidation Rule I-4.

All windows are defined in EST (as in the guide's table). Callers are responsible for
normalizing candle timestamps to EST before calling these functions; timezone conversion
is out of scope for Phase 0.
"""

from __future__ import annotations

import enum
from datetime import datetime, time


class Session(enum.Enum):
    ASIAN_RANGE = "asian_range"
    LONDON_OPEN = "london_open"
    NY_AM = "ny_am"
    NY_PM = "ny_pm"


SESSION_WINDOWS_EST: dict[Session, tuple[time, time]] = {
    Session.ASIAN_RANGE: (time(18, 0), time(21, 0)),
    Session.LONDON_OPEN: (time(2, 0), time(5, 0)),
    Session.NY_AM: (time(8, 0), time(11, 0)),
    Session.NY_PM: (time(13, 0), time(15, 0)),
}


def is_in_killzone(est_time: datetime, session: Session) -> bool:
    start, end = SESSION_WINDOWS_EST[session]
    return start <= est_time.time() < end


def is_in_any_killzone(est_time: datetime) -> bool:
    """I-4: the setup forms outside authorized session windows -> invalid if False."""
    return any(is_in_killzone(est_time, session) for session in Session)


def determine_session(est_time: datetime) -> Session | None:
    """Which killzone (if any) ``est_time`` falls in -- ``None`` outside every window."""
    for session in Session:
        if is_in_killzone(est_time, session):
            return session
    return None
