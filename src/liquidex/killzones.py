"""Section 6 — Session Timing & Killzones, plus Hard Invalidation Rule I-4.

All windows are defined in New York local wall-clock time (as in the guide's "EST" table --
the guide's table doesn't distinguish EST from EDT, and neither does the wall-clock time
itself: 8am NY is 8am NY whether the offset from UTC is -5 or -4). ``is_in_killzone``/
``is_in_any_killzone``/``determine_session`` take that local time directly; use
``to_new_york_time`` to correctly derive it from a UTC timestamp, including across the
EST/EDT DST transition, rather than assuming a fixed offset.
"""

from __future__ import annotations

import enum
from datetime import datetime, time
from zoneinfo import ZoneInfo

_NEW_YORK = ZoneInfo("America/New_York")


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


def to_new_york_time(utc_time: datetime) -> datetime:
    """Convert a UTC timestamp to America/New_York local time via IANA tzdata.

    Correctly handles the EST/EDT transition (unlike a fixed UTC offset). ``utc_time`` may
    be naive (assumed to already represent UTC, as ``TwelveDataClient``'s parsed candle
    timestamps are) or timezone-aware.
    """
    if utc_time.tzinfo is None:
        utc_time = utc_time.replace(tzinfo=ZoneInfo("UTC"))
    return utc_time.astimezone(_NEW_YORK)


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
