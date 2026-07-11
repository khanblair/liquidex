from datetime import datetime

from liquidex.killzones import Session, determine_session, is_in_any_killzone, is_in_killzone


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
