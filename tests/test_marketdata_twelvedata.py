from __future__ import annotations

import json
import os
from datetime import datetime

import pytest

from liquidex.marketdata.twelvedata import TwelveDataClient, TwelveDataError

_VALID_RESPONSE = json.dumps(
    {
        "meta": {"symbol": "EUR/USD", "interval": "1h"},
        "values": [
            {
                "datetime": "2026-01-01 02:00:00",
                "open": "1.0810",
                "high": "1.0820",
                "low": "1.0805",
                "close": "1.0815",
                "volume": "0",
            },
            {
                "datetime": "2026-01-01 01:00:00",
                "open": "1.0800",
                "high": "1.0812",
                "low": "1.0795",
                "close": "1.0810",
            },
        ],
        "status": "ok",
    }
)

_ERROR_RESPONSE = json.dumps(
    {"code": 429, "message": "You have run out of API credits for the day.", "status": "error"}
)


def _fake_fetch(response: str):
    def _fetch(url: str) -> str:
        return response

    return _fetch


def test_fetch_series_parses_and_sorts_ascending():
    client = TwelveDataClient(fetch=_fake_fetch(_VALID_RESPONSE))

    candles = client.fetch_series("EUR/USD", "1h")

    assert [c.open_time for c in candles] == [
        datetime(2026, 1, 1, 1, 0, 0),
        datetime(2026, 1, 1, 2, 0, 0),
    ]
    assert candles[0].close == 1.0810
    assert candles[1].high == 1.0820


def test_fetch_series_defaults_missing_volume_to_zero():
    client = TwelveDataClient(fetch=_fake_fetch(_VALID_RESPONSE))

    candles = client.fetch_series("EUR/USD", "1h")

    assert candles[0].volume == 0.0  # second value in the fixture has no "volume" key


def test_fetch_series_raises_on_error_response():
    client = TwelveDataClient(fetch=_fake_fetch(_ERROR_RESPONSE))

    with pytest.raises(TwelveDataError, match="429"):
        client.fetch_series("EUR/USD", "1h")


def test_fetch_series_raises_on_invalid_json():
    client = TwelveDataClient(fetch=_fake_fetch("not json"))

    with pytest.raises(TwelveDataError):
        client.fetch_series("EUR/USD", "1h")


def test_fetch_series_raises_when_values_is_not_a_list():
    malformed = json.dumps({"status": "ok", "values": "oops"})
    client = TwelveDataClient(fetch=_fake_fetch(malformed))

    with pytest.raises(TwelveDataError):
        client.fetch_series("EUR/USD", "1h")


def test_missing_api_key_raises_at_construction_not_at_fetch_time(monkeypatch):
    monkeypatch.delenv("TWELVEDATA_API_KEY", raising=False)

    with pytest.raises(ValueError):
        TwelveDataClient()


def test_injected_fetch_skips_api_key_requirement(monkeypatch):
    monkeypatch.delenv("TWELVEDATA_API_KEY", raising=False)

    client = TwelveDataClient(fetch=_fake_fetch(_VALID_RESPONSE))
    candles = client.fetch_series("EUR/USD", "1h")

    assert len(candles) == 2


@pytest.mark.skipif(
    not os.environ.get("TWELVEDATA_API_KEY"), reason="requires a real TWELVEDATA_API_KEY"
)
def test_live_fetch_against_real_api():
    client = TwelveDataClient()

    candles = client.fetch_series("EUR/USD", "1h", outputsize=5)

    assert len(candles) > 0
    assert candles == sorted(candles, key=lambda c: c.open_time)
    for candle in candles:
        assert candle.low <= candle.open <= candle.high
        assert candle.low <= candle.close <= candle.high
