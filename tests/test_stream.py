import os
import tempfile
import time
from unittest.mock import patch

import pytest

from db.models import Quote
from db.store import LedgerStore
from market.client import MarketDataClient
from market.rate_limiter import MarketDataRateLimiter
from mcpapp.stream import PollingPriceState


def fake_quote(symbol: str) -> Quote:
    return Quote(symbol=symbol, price=99.5, fetched_at="test", from_cache=False)


@pytest.fixture
def client():
    with tempfile.TemporaryDirectory() as tmp:
        store = LedgerStore(db_path=os.path.join(tmp, "t.duckdb"))
        limiter = MarketDataRateLimiter(capacity=10, refill_rate_per_sec=1.0)
        c = MarketDataClient(store=store, rate_limiter=limiter)
        yield c
        store.close()


def test_start_populates_snapshot_immediately(client):
    with patch.object(client, "_fetch_from_yfinance", side_effect=lambda s: fake_quote(s)):
        state = PollingPriceState(client, symbols=["AAPL", "MSFT"], poll_interval_seconds=60)
        state.start()
        snap = state.snapshot()
        state.stop()

    assert "AAPL" in snap["prices"]
    assert "MSFT" in snap["prices"]
    assert snap["last_updated_unix"] > 0


def test_polling_updates_snapshot_over_time(client):
    with patch.object(client, "_fetch_from_yfinance", side_effect=lambda s: fake_quote(s)):
        state = PollingPriceState(client, symbols=["AAPL"], poll_interval_seconds=1)
        state.start()
        first_ts = state.snapshot()["last_updated_unix"]
        time.sleep(1.3)
        second_ts = state.snapshot()["last_updated_unix"]
        state.stop()

    assert second_ts > first_ts


def test_stop_actually_stops_the_thread(client):
    with patch.object(client, "_fetch_from_yfinance", side_effect=lambda s: fake_quote(s)):
        state = PollingPriceState(client, symbols=["AAPL"], poll_interval_seconds=1)
        state.start()
        state.stop()
        assert state._thread is None
