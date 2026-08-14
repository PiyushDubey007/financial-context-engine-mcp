import os
import tempfile
from unittest.mock import patch

import pytest

from db.models import Quote, RateLimitedError
from db.store import LedgerStore
from market.client import MarketDataClient
from market.rate_limiter import MarketDataRateLimiter


@pytest.fixture
def store():
    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "test.duckdb")
        s = LedgerStore(db_path=db_path)
        yield s
        s.close()


def make_fake_quote(symbol: str) -> Quote:
    return Quote(
        symbol=symbol, price=123.45, pe_ratio=20.1,
        week_52_low=100.0, week_52_high=150.0,
        fetched_at="2026-08-14T00:00:00+00:00", from_cache=False,
    )


def test_get_quote_success(store):
    limiter = MarketDataRateLimiter(capacity=5, refill_rate_per_sec=0.001)
    client = MarketDataClient(store=store, rate_limiter=limiter)

    with patch.object(client, "_fetch_from_yfinance", return_value=make_fake_quote("AAPL")):
        quote = client.get_quote("AAPL")

    assert isinstance(quote, Quote)
    assert quote.symbol == "AAPL"
    assert quote.from_cache is False


def test_get_quote_uses_cache_on_second_call(store):
    limiter = MarketDataRateLimiter(capacity=5, refill_rate_per_sec=0.001)
    client = MarketDataClient(store=store, rate_limiter=limiter)

    with patch.object(client, "_fetch_from_yfinance", return_value=make_fake_quote("AAPL")) as mock_fetch:
        first = client.get_quote("AAPL")
        second = client.get_quote("AAPL")

    assert mock_fetch.call_count == 1  # only hit "yfinance" once, cache absorbed the second call
    assert first.from_cache is False
    assert second.from_cache is True


def test_get_quote_returns_rate_limited_error_when_exhausted(store):
    limiter = MarketDataRateLimiter(capacity=1, refill_rate_per_sec=0.001)
    client = MarketDataClient(store=store, rate_limiter=limiter)

    with patch.object(client, "_fetch_from_yfinance", side_effect=lambda s: make_fake_quote(s)):
        client.get_quote("AAPL")   # consumes the only token
        result = client.get_quote("MSFT")  # different symbol, same provider bucket -> blocked

    assert isinstance(result, RateLimitedError)
    assert result.retry_after_seconds > 0


def test_api_calls_are_logged(store):
    limiter = MarketDataRateLimiter(capacity=1, refill_rate_per_sec=0.001)
    client = MarketDataClient(store=store, rate_limiter=limiter)

    with patch.object(client, "_fetch_from_yfinance", return_value=make_fake_quote("AAPL")):
        client.get_quote("AAPL")   # real call, logged allowed=True cached=False
        client.get_quote("AAPL")   # cache hit, logged allowed=True cached=True
        client.get_quote("MSFT")   # rate limited, logged allowed=False

    rows = store.con.execute("SELECT symbol, allowed, cached FROM api_call_log ORDER BY id").fetchall()
    assert rows == [
        ("AAPL", True, False),
        ("AAPL", True, True),
        ("MSFT", False, False),
    ]


def test_get_quotes_batch(store):
    limiter = MarketDataRateLimiter(capacity=5, refill_rate_per_sec=0.001)
    client = MarketDataClient(store=store, rate_limiter=limiter)

    with patch.object(client, "_fetch_from_yfinance", side_effect=lambda s: make_fake_quote(s)):
        results = client.get_quotes(["AAPL", "MSFT", "VTI"])

    assert len(results) == 3
    assert all(isinstance(r, Quote) for r in results)
