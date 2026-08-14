"""'Live' portfolio prices via background polling instead of a full SSE
resource-subscription implementation.

Why: true MCP resource-subscription push (server -> client change
notifications) depends on transport/session details that vary across
FastMCP versions and host clients, and is genuinely finicky to get
reliable on Windows without WSL. Rather than ship something that looks
impressive but breaks on your machine, this does the reliable thing:
a background asyncio task polls prices (through the same rate limiter
and cache from Phase 2) and keeps an in-memory snapshot up to date. The
`get_live_prices` tool and `finance://portfolio/live` resource both read
that snapshot, so a chat client always gets the latest polled value
without re-hitting the rate limiter on every question.

If you later deploy on Linux/Codespaces and want genuine push
notifications, swap PollingPriceState's consumers over to
`mcp.send_resource_updated()` inside the polling loop — the state
management here doesn't change.
"""

from __future__ import annotations

import threading
import time


class PollingPriceState:
    def __init__(self, market_client, symbols: list[str], poll_interval_seconds: int = 30):
        self.market_client = market_client
        self.symbols = symbols
        self.poll_interval_seconds = poll_interval_seconds
        self._snapshot: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._last_updated: float = 0.0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _poll_once(self) -> None:
        results = self.market_client.get_quotes(self.symbols)
        with self._lock:
            for r in results:
                data = r.model_dump()
                self._snapshot[data["symbol"]] = data
            self._last_updated = time.time()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._poll_once()
            except Exception as e:
                with self._lock:
                    self._snapshot["_error"] = str(e)
            self._stop_event.wait(self.poll_interval_seconds)

    def start(self) -> None:
        if self._thread is not None:
            return
        self._poll_once()  # populate immediately so the first query isn't empty
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "prices": dict(self._snapshot),
                "last_updated_unix": self._last_updated,
                "poll_interval_seconds": self.poll_interval_seconds,
            }
