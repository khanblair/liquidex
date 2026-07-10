import pytest

from liquidex.entry import calculate_entry_zone
from liquidex.models import Direction, StructureShift

SHIFT = StructureShift(
    direction=Direction.LONG,
    displacement_candle=None,  # type: ignore[arg-type]
    fvg_high=106,
    fvg_low=104,
)


def test_fvg_0_5_entry_is_midpoint_of_gap():
    entry = calculate_entry_zone(SHIFT, "fvg_0_5")
    assert entry.method == "fvg_0_5"
    assert entry.price == 105


def test_ote_entry_uses_70_5_percent_retracement():
    entry = calculate_entry_zone(SHIFT, "ote", leg_start=100, leg_end=110)
    assert entry.method == "ote"
    assert entry.price == pytest.approx(102.95)


def test_ote_entry_requires_leg_bounds():
    with pytest.raises(ValueError):
        calculate_entry_zone(SHIFT, "ote")


def test_ob_open_entry_uses_supplied_open():
    entry = calculate_entry_zone(SHIFT, "ob_open", ob_open=103.5)
    assert entry.price == 103.5


def test_ob_open_entry_requires_ob_open():
    with pytest.raises(ValueError):
        calculate_entry_zone(SHIFT, "ob_open")


def test_unknown_method_raises():
    with pytest.raises(ValueError):
        calculate_entry_zone(SHIFT, "bogus")  # type: ignore[arg-type]
