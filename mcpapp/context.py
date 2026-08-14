"""Single place where the store, rate limiter, and market client are
constructed and wired together. Both server.py and the test suite import
from here so there's exactly one way the app is assembled.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

from db.store import LedgerStore
from market.client import MarketDataClient
from market.rate_limiter import MarketDataRateLimiter
from mcpapp.stream import PollingPriceState

load_dotenv()


class AppContext:
    def __init__(self, db_path: str | None = None):
        self.store = LedgerStore(db_path=db_path)
        self.rate_limiter = MarketDataRateLimiter(
            capacity=int(os.getenv("RATE_LIMIT_CAPACITY", "5")),
            refill_rate_per_sec=float(os.getenv("RATE_LIMIT_REFILL_PER_SEC", str(5 / 60))),
            mode=os.getenv("RATE_LIMIT_MODE", "in_memory"),
        )
        self.market_client = MarketDataClient(store=self.store, rate_limiter=self.rate_limiter)
        self.risk_free_rate = float(os.getenv("RISK_FREE_RATE", "0.045"))
        self._live_price_state: PollingPriceState | None = None

    def live_prices(self) -> PollingPriceState:
        """Lazily starts the background poller on first use, scoped to the
        symbols currently in your holdings."""
        if self._live_price_state is None:
            symbols = [h.symbol for h in self.store.get_holdings()]
            self._live_price_state = PollingPriceState(
                self.market_client, symbols=symbols,
                poll_interval_seconds=int(os.getenv("LIVE_POLL_INTERVAL_SECONDS", "30")),
            )
            self._live_price_state.start()
        return self._live_price_state

    def close(self) -> None:
        if self._live_price_state is not None:
            self._live_price_state.stop()
        self.store.close()


_context: AppContext | None = None


def get_context() -> AppContext:
    global _context
    if _context is None:
        _context = AppContext()
    return _context
