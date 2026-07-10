from datetime import datetime, timedelta

import pytest

from liquidex.models import Candle

_BASE = datetime(2026, 1, 1, 0, 0)


@pytest.fixture
def make_candle():
    def _make(open_: float, high: float, low: float, close: float, minutes: int = 0) -> Candle:
        return Candle(
            open_time=_BASE + timedelta(minutes=minutes),
            open=open_,
            high=high,
            low=low,
            close=close,
        )

    return _make
