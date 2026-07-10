from datetime import datetime

from liquidex.models import Direction, ReferenceRange, Sweep, Tier
from liquidex.risk import compute_stop_and_targets, determine_tier, position_size_pct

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
