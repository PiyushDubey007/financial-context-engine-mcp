"""Market data client. Every quote request goes: cache -> rate limiter ->
yfinance, in that order, with every decision logged to LedgerStore so the
finance://api-usage resource (Phase 5) has real data to show.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from db.models import Quote, RateLimitedError
from db.store import LedgerStore
from market.rate_limiter import MarketDataRateLimiter

CACHE_TTL_SECONDS = 60


class _TTLCache:
    def __init__(self, ttl_seconds: int = CACHE_TTL_SECONDS):
        self.ttl_seconds = ttl_seconds
        self._store: dict[str, tuple[float, Quote]] = {}

    def get(self, key: str) -> Quote | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        ts, quote = entry
        if time.time() - ts > self.ttl_seconds:
            del self._store[key]
            return None
        return quote

    def set(self, key: str, quote: Quote) -> None:
        self._store[key] = (time.time(), quote)


class MarketDataClient:
    def __init__(
        self,
        store: LedgerStore | None = None,
        rate_limiter: MarketDataRateLimiter | None = None,
        provider: str = "yfinance",
    ):
        self.store = store or LedgerStore()
        self.rate_limiter = rate_limiter or MarketDataRateLimiter()
        self.provider = provider
        self.cache = _TTLCache()

    def _fetch_from_yfinance(self, symbol: str) -> Quote:
        import yfinance as yf  # local import: keeps this optional at test time

        ticker = yf.Ticker(symbol)
        info = ticker.info
        return Quote(
            symbol=symbol,
            price=info.get("currentPrice") or info.get("regularMarketPrice") or 0.0,
            pe_ratio=info.get("trailingPE"),
            week_52_low=info.get("fiftyTwoWeekLow"),
            week_52_high=info.get("fiftyTwoWeekHigh"),
            fetched_at=datetime.now(timezone.utc).isoformat(),
            from_cache=False,
        )

    def get_quote(self, symbol: str) -> Quote | RateLimitedError:
        cached = self.cache.get(symbol)
        if cached is not None:
            self.store.log_api_call(symbol, self.provider, allowed=True, cached=True)
            cached_copy = cached.model_copy(update={"from_cache": True})
            return cached_copy

        decision = self.rate_limiter.check(self.provider)
        if not decision.allowed:
            self.store.log_api_call(symbol, self.provider, allowed=False, cached=False)
            return RateLimitedError(symbol=symbol, retry_after_seconds=decision.retry_after_seconds)

        quote = self._fetch_from_yfinance(symbol)
        self.cache.set(symbol, quote)
        self.store.log_api_call(symbol, self.provider, allowed=True, cached=False)
        return quote

    def get_quotes(self, symbols: list[str]) -> list[Quote | RateLimitedError]:
        return [self.get_quote(s) for s in symbols]
