"""Phase 2 checkpoint demo: fire rapid quote requests and show the rate
limiter + cache actually working. Uses a mocked yfinance call (no network
needed) so this runs anywhere, but the limiter/cache logic is 100% real.

Run with: python -m market.demo
"""

from __future__ import annotations

from unittest.mock import patch

from db.models import Quote
from db.store import LedgerStore
from market.client import MarketDataClient
from market.rate_limiter import MarketDataRateLimiter


def fake_quote(symbol: str) -> Quote:
    return Quote(
        symbol=symbol, price=100.0, fetched_at="demo", from_cache=False,
    )


def main():
    store = LedgerStore(db_path="./data/demo.duckdb")
    # capacity=5, slow refill -> easy to exhaust and observe throttling
    limiter = MarketDataRateLimiter(capacity=5, refill_rate_per_sec=5 / 60, mode="in_memory")
    client = MarketDataClient(store=store, rate_limiter=limiter)

    symbols = ["AAPL"] * 3 + ["MSFT", "VTI", "VOO", "BTC-USD", "ETH-USD", "BND"] * 8

    with patch.object(client, "_fetch_from_yfinance", side_effect=lambda s: fake_quote(s)):
        allowed, blocked, cached = 0, 0, 0
        for i, sym in enumerate(symbols[:50]):
            result = client.get_quote(sym)
            if hasattr(result, "error"):
                blocked += 1
                tag = f"BLOCKED (retry in {result.retry_after_seconds}s)"
            elif result.from_cache:
                cached += 1
                tag = "CACHE HIT"
            else:
                allowed += 1
                tag = "FETCHED"
            print(f"[{i:02d}] {sym:10s} -> {tag}")

    print()
    print(f"Summary: {allowed} fetched, {cached} cache hits, {blocked} rate-limited "
          f"(out of {len(symbols[:50])} requests)")
    store.close()


if __name__ == "__main__":
    main()
