from liquidex.reference_range import validate_reference_candle


def test_valid_reference_candle_is_accepted(make_candle):
    candle = make_candle(101, 110, 100, 108)  # range=10, body=7, body/range=0.7
    ref = validate_reference_candle(candle, atr=10, has_poi_tap=True)
    assert ref is not None
    assert ref.high == 110
    assert ref.low == 100
    assert ref.equilibrium == 105


def test_missing_poi_tap_rejects_candle(make_candle):
    candle = make_candle(101, 110, 100, 108)
    assert validate_reference_candle(candle, atr=10, has_poi_tap=False) is None


def test_range_below_atr_threshold_rejects_candle(make_candle):
    candle = make_candle(101, 106, 100, 104)  # range=6
    assert validate_reference_candle(candle, atr=20, has_poi_tap=True) is None  # needs >= 16


def test_marubozu_like_candle_rejects_candle(make_candle):
    candle = make_candle(100, 110, 100, 109)  # range=10, body=9, ratio=0.9
    assert validate_reference_candle(candle, atr=10, has_poi_tap=True) is None
