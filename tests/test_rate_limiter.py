import time

from market.rate_limiter import InMemoryTokenBucket, MarketDataRateLimiter


def test_bucket_allows_up_to_capacity():
    bucket = InMemoryTokenBucket(capacity=3, refill_rate_per_sec=0.001)
    results = [bucket.try_consume() for _ in range(3)]
    assert all(r.allowed for r in results)


def test_bucket_blocks_after_capacity_exhausted():
    bucket = InMemoryTokenBucket(capacity=2, refill_rate_per_sec=0.001)
    bucket.try_consume()
    bucket.try_consume()
    third = bucket.try_consume()
    assert third.allowed is False
    assert third.retry_after_seconds > 0


def test_bucket_refills_over_time():
    bucket = InMemoryTokenBucket(capacity=1, refill_rate_per_sec=10.0)  # fast refill for test speed
    first = bucket.try_consume()
    assert first.allowed is True

    immediately_after = bucket.try_consume()
    assert immediately_after.allowed is False

    time.sleep(0.15)  # should refill ~1.5 tokens at 10/sec
    after_wait = bucket.try_consume()
    assert after_wait.allowed is True


def test_market_data_rate_limiter_facade_in_memory():
    limiter = MarketDataRateLimiter(capacity=2, refill_rate_per_sec=0.001, mode="in_memory")
    d1 = limiter.check("yfinance")
    d2 = limiter.check("yfinance")
    d3 = limiter.check("yfinance")
    assert d1.allowed and d2.allowed
    assert not d3.allowed


def test_market_data_rate_limiter_keys_are_per_provider():
    limiter = MarketDataRateLimiter(capacity=1, refill_rate_per_sec=0.001, mode="in_memory")
    yfinance_decision = limiter.check("yfinance")
    alpha_decision = limiter.check("alpha_vantage")
    assert yfinance_decision.allowed
    assert alpha_decision.allowed  # separate bucket, not exhausted by the other provider


def test_concurrent_requests_respect_capacity():
    """Mirrors the concurrency verification style from the standalone
    Distributed Rate Limiter project, scaled down for a fast unit test."""
    import threading

    limiter = MarketDataRateLimiter(capacity=50, refill_rate_per_sec=0.001, mode="in_memory")
    allowed_count = 0
    lock = threading.Lock()

    def worker():
        nonlocal allowed_count
        decision = limiter.check("yfinance")
        if decision.allowed:
            with lock:
                allowed_count += 1

    threads = [threading.Thread(target=worker) for _ in range(200)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert allowed_count == 50  # exactly capacity, no over-admission under concurrency
