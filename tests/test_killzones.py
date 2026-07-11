from datetime import datetime

from liquidex.killzones import (
    Session,
    determine_session,
    is_in_any_killzone,
    is_in_killzone,
    to_new_york_time,
)


def test_is_in_killzone_true_inside_window():
    assert is_in_killzone(datetime(2026, 1, 1, 3, 0), Session.LONDON_OPEN) is True


def test_is_in_killzone_false_outside_window():
    assert is_in_killzone(datetime(2026, 1, 1, 6, 0), Session.LONDON_OPEN) is False


def test_is_in_killzone_end_boundary_is_exclusive():
    assert is_in_killzone(datetime(2026, 1, 1, 5, 0), Session.LONDON_OPEN) is False


def test_is_in_any_killzone_true_during_ny_am():
    assert is_in_any_killzone(datetime(2026, 1, 1, 9, 0)) is True


def test_is_in_any_killzone_false_in_dead_window():
    assert is_in_any_killzone(datetime(2026, 1, 1, 6, 30)) is False


def test_determine_session_returns_matching_session():
    assert determine_session(datetime(2026, 1, 1, 9, 0)) is Session.NY_AM


def test_determine_session_returns_none_in_dead_window():
    assert determine_session(datetime(2026, 1, 1, 6, 30)) is None


def test_to_new_york_time_applies_est_offset_in_january():
    # 2026-01-01 is EST (UTC-5): 13:00 UTC -> 08:00 NY local, the start of NY_AM.
    ny_time = to_new_york_time(datetime(2026, 1, 1, 13, 0))
    assert ny_time.time().hour == 8
    assert determine_session(ny_time) is Session.NY_AM


def test_to_new_york_time_applies_edt_offset_in_july():
    # 2026-07-01 is EDT (UTC-4): 12:00 UTC -> 08:00 NY local, the start of NY_AM. A fixed
    # EST (UTC-5) offset would wrongly compute 07:00 -- outside every killzone -- so this
    # proves the conversion is DST-aware, not a hardcoded offset.
    ny_time = to_new_york_time(datetime(2026, 7, 1, 12, 0))
    assert ny_time.time().hour == 8
    assert determine_session(ny_time) is Session.NY_AM


def test_to_new_york_time_treats_naive_input_as_utc():
    from zoneinfo import ZoneInfo

    naive = datetime(2026, 1, 1, 13, 0)
    aware = naive.replace(tzinfo=ZoneInfo("UTC"))

    assert to_new_york_time(naive).time() == to_new_york_time(aware).time()
