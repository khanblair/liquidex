from datetime import datetime

import pytest

from liquidex.models import Direction, ReferenceRange, Sweep, Tier, TradeLevels
from liquidex.risk import (
    compute_stop_and_targets,
    determine_tier,
    position_size_pct,
    project_pnl_range,
)

REFERENCE = ReferenceRange(high=110, low=100, equilibrium=105, formed_at=datetime(2026, 1, 1))


def test_position_size_pct_matches_guide_table():
    assert position_size_pct(Tier.A) == (1.0, 2.0)
    assert position_size_pct(Tier.B) == (0.5, 0.5)
    assert position_size_pct(Tier.C) == (0.0, 0.25)


def test_counter_trend_setup_is_always_tier_c():
    tier = determine_tier(
        htf_trend_aligned=False, has_poi_tap=True, in_killzone=True, clean_sweep=True
    )
    assert tier is Tier.C


def test_all_confluence_present_is_tier_a():
    tier = determine_tier(
        htf_trend_aligned=True, has_poi_tap=True, in_killzone=True, clean_sweep=True
    )
    assert tier is Tier.A


def test_missing_one_confluence_factor_is_tier_b():
    tier = determine_tier(
        htf_trend_aligned=True, has_poi_tap=False, in_killzone=True, clean_sweep=True
    )
    assert tier is Tier.B


def test_stop_and_targets_for_long():
    sweep = Sweep(direction=Direction.LONG, extreme=99, swept_at=datetime(2026, 1, 1))
    levels = compute_stop_and_targets(Direction.LONG, sweep, REFERENCE, buffer=0.5)
    assert levels.stop_loss == 98.5
    assert levels.take_profit_1 == 105
    assert levels.take_profit_2 == 110


def test_stop_and_targets_for_short():
    sweep = Sweep(direction=Direction.SHORT, extreme=111, swept_at=datetime(2026, 1, 1))
    levels = compute_stop_and_targets(Direction.SHORT, sweep, REFERENCE, buffer=0.5)
    assert levels.stop_loss == 111.5
    assert levels.take_profit_1 == 105
    assert levels.take_profit_2 == 100


def test_project_pnl_range_for_long_at_tier_a():
    # entry=101, stop=100 -> 1R = 1.0. TP1=103 (+2R), TP2=105.5 (+4.5R).
    levels = TradeLevels(stop_loss=100, take_profit_1=103, take_profit_2=105.5)
    pnl = project_pnl_range(Direction.LONG, 101, levels, Tier.A, account_size=100)

    # Tier A risks 1-2% -> $1 to $2 at stake.
    assert pnl["stop_loss"] == (-2.0, -1.0)
    assert pnl["take_profit_1"] == (2.0, 4.0)  # 2R * $1..$2
    assert pnl["take_profit_2"] == (4.5, 9.0)  # 4.5R * $1..$2


def test_project_pnl_range_for_short():
    # entry=100, stop=101 -> 1R = 1.0. TP1=98 (+2R).
    levels = TradeLevels(stop_loss=101, take_profit_1=98, take_profit_2=95)
    pnl = project_pnl_range(Direction.SHORT, 100, levels, Tier.A, account_size=100)

    assert pnl["stop_loss"] == (-2.0, -1.0)
    assert pnl["take_profit_1"] == (2.0, 4.0)
    assert pnl["take_profit_2"] == (5.0, 10.0)


def test_project_pnl_range_at_tier_b_collapses_to_a_single_value():
    # Tier B has no min-max spread (0.5% flat), so every range collapses to (x, x).
    levels = TradeLevels(stop_loss=100, take_profit_1=103, take_profit_2=105.5)
    pnl = project_pnl_range(Direction.LONG, 101, levels, Tier.B, account_size=100)

    assert pnl["stop_loss"] == (-0.5, -0.5)
    assert pnl["take_profit_1"] == (1.0, 1.0)


def test_project_pnl_range_rejects_zero_risk_distance():
    levels = TradeLevels(stop_loss=101, take_profit_1=103, take_profit_2=105.5)
    with pytest.raises(ValueError, match="zero risk distance"):
        project_pnl_range(Direction.LONG, 101, levels, Tier.A, account_size=100)
