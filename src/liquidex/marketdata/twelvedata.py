"""Twelve Data market data provider -- doc Section 4.1 ("Market Data Feed").

Unlike ``backtest/data.py`` (a CSV loader plus a deterministic synthetic generator for
tests), ``TwelveDataClient`` is Liquidex's first *live* data source: it calls Twelve
Data's REST API (https://twelvedata.com) and returns real ``Candle`` history.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

from liquidex.models import Candle


class TwelveDataError(RuntimeError):
    """Raised when Twelve Data returns an error payload or an unparseable response."""


def _default_fetch(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            body: bytes = response.read()
        return body.decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise TwelveDataError(
            f"Twelve Data request returned HTTP {exc.code}: {exc.reason}"
        ) from exc
    except urllib.error.URLError as exc:
        raise TwelveDataError(f"Twelve Data request failed: {exc.reason}") from exc


def _parse_datetime(raw: str) -> datetime:
    try:
        return datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        pass
    try:
        return datetime.strptime(raw, "%Y-%m-%d")
    except ValueError as exc:
        raise TwelveDataError(f"Twelve Data returned an unparseable timestamp: {raw!r}") from exc


def _parse_value(value: dict[str, Any]) -> Candle:
    volume_raw = value.get("volume")
    return Candle(
        open_time=_parse_datetime(value["datetime"]),
        open=float(value["open"]),
        high=float(value["high"]),
        low=float(value["low"]),
        close=float(value["close"]),
        volume=float(volume_raw) if volume_raw not in (None, "") else 0.0,
    )


class TwelveDataClient:
    """Fetches OHLCV history from Twelve Data's ``/time_series`` endpoint.

    The API key is resolved lazily at construction (never at import time), mirroring
    ``DeepSeekAnalyst``'s pattern. When a ``fetch`` callable is injected (for tests), key
    resolution is skipped entirely -- the fake fetch never makes a real request, so there's
    nothing for a real key to authenticate.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://api.twelvedata.com",
        fetch: Callable[[str], str] | None = None,
    ) -> None:
        self._base_url = base_url

        if fetch is not None:
            self._fetch = fetch
            self._api_key = api_key or ""
            return

        resolved_key = api_key or os.environ.get("TWELVEDATA_API_KEY")
        if not resolved_key:
            raise ValueError(
                "TwelveDataClient requires an api_key argument or a TWELVEDATA_API_KEY "
                "environment variable; neither was set."
            )
        self._api_key = resolved_key
        self._fetch = _default_fetch

    def fetch_series(
        self,
        symbol: str,
        interval: str,
        outputsize: int = 30,
        timezone: str | None = "UTC",
    ) -> list[Candle]:
        """Fetch up to ``outputsize`` candles for ``symbol``/``interval``, ascending by time.

        Twelve Data returns ``values`` most-recent-first; this always re-sorts ascending
        rather than trusting that ordering, matching ``load_candles_csv``'s same caution.

        ``timezone`` defaults to ``"UTC"`` (Twelve Data's own default varies by instrument
        -- e.g. "Exchange" local time -- which is ambiguous for a 24-hour OTC market like
        forex) so that ``Candle.open_time`` always means the same thing regardless of
        symbol. Pass ``None`` to omit the parameter and accept Twelve Data's default.
        """
        params: dict[str, str | int] = {
            "symbol": symbol,
            "interval": interval,
            "outputsize": outputsize,
            "apikey": self._api_key,
        }
        if timezone is not None:
            params["timezone"] = timezone
        url = f"{self._base_url}/time_series?{urlencode(params)}"
        raw = self._fetch(url)

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise TwelveDataError(f"Twelve Data response was not valid JSON: {exc}") from exc

        if not isinstance(data, dict) or data.get("status") == "error" or "values" not in data:
            code = data.get("code") if isinstance(data, dict) else None
            message = data.get("message", "unknown error") if isinstance(data, dict) else str(data)
            raise TwelveDataError(f"Twelve Data API error (code={code!r}): {message}")

        values = data["values"]
        if not isinstance(values, list):
            raise TwelveDataError(f"Twelve Data response 'values' was not a list: {values!r}")

        candles = [_parse_value(v) for v in values]
        candles.sort(key=lambda c: c.open_time)
        return candles
