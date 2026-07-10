from datetime import datetime

from liquidex.backtest.data import generate_synthetic_series, load_candles_csv


def test_load_candles_csv_parses_and_sorts_by_open_time(tmp_path):
    csv_path = tmp_path / "candles.csv"
    csv_path.write_text(
        "open_time,open,high,low,close,volume\n"
        "2026-01-01T01:00:00,101,102,100,101.5,10\n"
        "2026-01-01T00:00:00,100,101,99,100.5,5\n"
    )

    candles = load_candles_csv(csv_path)

    assert [c.open_time for c in candles] == [
        datetime(2026, 1, 1, 0, 0),
        datetime(2026, 1, 1, 1, 0),
    ]
    assert candles[0].open == 100
    assert candles[0].volume == 5
    assert candles[1].close == 101.5


def test_load_candles_csv_defaults_missing_volume_to_zero(tmp_path):
    csv_path = tmp_path / "candles.csv"
    csv_path.write_text("open_time,open,high,low,close\n2026-01-01T00:00:00,100,101,99,100.5\n")

    candles = load_candles_csv(csv_path)

    assert candles[0].volume == 0.0


def test_generate_synthetic_series_produces_ohlc_shape():
    htf_candles, ltf_candles = generate_synthetic_series()

    assert len(htf_candles) == 9
    assert len(ltf_candles) == 14
    for candle in htf_candles + ltf_candles:
        assert candle.low <= candle.open <= candle.high
        assert candle.low <= candle.close <= candle.high

    assert htf_candles == sorted(htf_candles, key=lambda c: c.open_time)
    assert ltf_candles == sorted(ltf_candles, key=lambda c: c.open_time)

    # The bullish reference candle (index 3) and the bearish one (index 6) are the two
    # widest-range HTF candles -- the whole point of this series.
    assert htf_candles[3].high == 110.0
    assert htf_candles[3].low == 100.0
    assert htf_candles[6].high == 104
    assert htf_candles[6].low == 95
