"""Rate limiter for outbound market-data API calls.

Adapted from the standalone Distributed Rate Limiter project — same core
token-bucket algorithm, trimmed down to what this server needs. Two modes:

  - in_memory: single-process token bucket (default, zero extra infra)
  - redis:     shared bucket across multiple server instances, using a Lua
               script for atomic check-and-decrement (same pattern as the
               original project's Redis-backed mode)

Keyed per provider (e.g. "yfinance", "alpha_vantage") since each has its own
soft/hard rate limits.
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass


@dataclass
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: float = 0.0


class InMemoryTokenBucket:
    """Thread-safe token bucket. One instance per provider key."""

    def __init__(self, capacity: int, refill_rate_per_sec: float):
        self.capacity = capacity
        self.refill_rate_per_sec = refill_rate_per_sec
        self.tokens = float(capacity)
        self.last_refill = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate_per_sec)
        self.last_refill = now

    def try_consume(self, cost: float = 1.0) -> RateLimitDecision:
        with self._lock:
            self._refill()
            if self.tokens >= cost:
                self.tokens -= cost
                return RateLimitDecision(allowed=True)
            deficit = cost - self.tokens
            retry_after = deficit / self.refill_rate_per_sec
            return RateLimitDecision(allowed=False, retry_after_seconds=round(retry_after, 2))


class RedisTokenBucket:
    """Shared token bucket via Redis, atomic via a Lua script.

    Only imported/instantiated when RATE_LIMIT_MODE=redis, so `redis` isn't
    a hard dependency for anyone running the server in in_memory mode.
    """

    LUA_SCRIPT = """
    local key = KEYS[1]
    local capacity = tonumber(ARGV[1])
    local refill_rate = tonumber(ARGV[2])
    local cost = tonumber(ARGV[3])
    local now = tonumber(ARGV[4])

    local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
    local tokens = tonumber(bucket[1])
    local last_refill = tonumber(bucket[2])

    if tokens == nil then
        tokens = capacity
        last_refill = now
    end

    local elapsed = math.max(0, now - last_refill)
    tokens = math.min(capacity, tokens + elapsed * refill_rate)

    local allowed = 0
    local retry_after = 0
    if tokens >= cost then
        tokens = tokens - cost
        allowed = 1
    else
        retry_after = (cost - tokens) / refill_rate
    end

    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    redis.call('EXPIRE', key, 3600)
    return {allowed, tostring(retry_after)}
    """

    def __init__(self, redis_url: str, capacity: int, refill_rate_per_sec: float):
        import redis  # local import: only required in redis mode

        self.client = redis.from_url(redis_url)
        self.capacity = capacity
        self.refill_rate_per_sec = refill_rate_per_sec
        self._script = self.client.register_script(self.LUA_SCRIPT)

    def try_consume(self, key: str, cost: float = 1.0) -> RateLimitDecision:
        allowed, retry_after = self._script(
            keys=[key],
            args=[self.capacity, self.refill_rate_per_sec, cost, time.time()],
        )
        return RateLimitDecision(allowed=bool(int(allowed)), retry_after_seconds=round(float(retry_after), 2))


class MarketDataRateLimiter:
    """Facade the market client calls, hiding in_memory vs redis mode."""

    def __init__(
        self,
        capacity: int = 5,
        refill_rate_per_sec: float = 5 / 60,  # 5 calls/min default (Alpha Vantage free tier)
        mode: str | None = None,
        redis_url: str | None = None,
    ):
        self.mode = mode or os.getenv("RATE_LIMIT_MODE", "in_memory")
        self.capacity = capacity
        self.refill_rate_per_sec = refill_rate_per_sec

        if self.mode == "redis":
            redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379/0")
            self._backend = RedisTokenBucket(redis_url, capacity, refill_rate_per_sec)
        else:
            self._buckets: dict[str, InMemoryTokenBucket] = {}
            self._buckets_lock = threading.Lock()

    def _get_bucket(self, provider: str) -> InMemoryTokenBucket:
        with self._buckets_lock:
            if provider not in self._buckets:
                self._buckets[provider] = InMemoryTokenBucket(self.capacity, self.refill_rate_per_sec)
            return self._buckets[provider]

    def check(self, provider: str, cost: float = 1.0) -> RateLimitDecision:
        if self.mode == "redis":
            return self._backend.try_consume(key=f"ratelimit:{provider}", cost=cost)
        return self._get_bucket(provider).try_consume(cost)
