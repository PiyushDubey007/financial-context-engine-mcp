"""Tests the tool functions' underlying logic directly against a real
LedgerStore (mocking only the network-touching yfinance calls), rather than
going through the MCP transport layer -- that layer is FastMCP's own
responsibility and is exercised interactively via `fastmcp dev server.py`.
"""

import os
import tempfile
from datetime import date
from unittest.mock import patch

import pytest

from db.store import LedgerStore
from market.client import MarketDataClient
from market.rate_limiter import MarketDataRateLimiter
from db.models import Quote


@pytest.fixture
def ctx():
    """A minimal stand-in for AppContext, built directly against a temp DB
    so tests don't touch the real ./data/finance.duckdb."""
    with tempfile.TemporaryDirectory() as tmp:
        store = LedgerStore(db_path=os.path.join(tmp, "t.duckdb"))
        limiter = MarketDataRateLimiter(capacity=10, refill_rate_per_sec=1.0)
        market_client = MarketDataClient(store=store, rate_limiter=limiter)

        class FakeCtx:
            pass

        c = FakeCtx()
        c.store = store
        c.market_client = market_client
        c.risk_free_rate = 0.045
        yield c
        store.close()


def test_get_rebalance_suggestions_logic(ctx):
    ctx.store.add_holding("VTI", "equity", 10.0, 200.0, date.today())   # $2000
    ctx.store.add_holding("BND", "bond", 20.0, 75.0, date.today())      # $1500

    from mcpapp.tools import register_tools

    class FakeMCP:
        def __init__(self):
            self.tools = {}
        def tool(self):
            def decorator(fn):
                self.tools[fn.__name__] = fn
                return fn
            return decorator
        def resource(self, uri):
            def decorator(fn):
                return fn
            return decorator
        def prompt(self):
            def decorator(fn):
                return fn
            return decorator

    fake_mcp = FakeMCP()

    with patch("mcpapp.tools.get_context", return_value=ctx):
        register_tools(fake_mcp)
        result = fake_mcp.tools["get_rebalance_suggestions"](
            target_allocation={"equity": 0.5, "bond": 0.5}
        )

    assert result["current_allocation"]["equity"] == pytest.approx(2000 / 3500, abs=0.01)
    assert result["current_allocation"]["bond"] == pytest.approx(1500 / 3500, abs=0.01)
    # target is 50/50 on $3500 = $1750 each; equity currently $2000 -> sell $250
    assert result["suggested_trades"]["equity"] == pytest.approx(-250.0, abs=1.0)
    assert result["suggested_trades"]["bond"] == pytest.approx(250.0, abs=1.0)


def test_get_net_worth_tool_logic(ctx):
    account = ctx.store.add_account("Checking", "checking", "Bank")
    ctx.store.add_transaction(account.id, date.today(), "salary", 5000.0)
    ctx.store.add_transaction(account.id, date.today(), "rent", -1500.0)

    from mcpapp.tools import register_tools

    class FakeMCP:
        def __init__(self):
            self.tools = {}
        def tool(self):
            def decorator(fn):
                self.tools[fn.__name__] = fn
                return fn
            return decorator
        def resource(self, uri):
            def decorator(fn):
                return fn
            return decorator
        def prompt(self):
            def decorator(fn):
                return fn
            return decorator

    fake_mcp = FakeMCP()
    with patch("mcpapp.tools.get_context", return_value=ctx):
        register_tools(fake_mcp)
        result = fake_mcp.tools["get_net_worth"]()

    assert result["net_worth"] == 3500.0


def test_get_market_quote_tool_logic(ctx):
    def fake_fetch(symbol):
        return Quote(symbol=symbol, price=42.0, fetched_at="t", from_cache=False)

    from mcpapp.tools import register_tools

    class FakeMCP:
        def __init__(self):
            self.tools = {}
        def tool(self):
            def decorator(fn):
                self.tools[fn.__name__] = fn
                return fn
            return decorator
        def resource(self, uri):
            def decorator(fn):
                return fn
            return decorator
        def prompt(self):
            def decorator(fn):
                return fn
            return decorator

    fake_mcp = FakeMCP()
    with patch("mcpapp.tools.get_context", return_value=ctx), \
         patch.object(ctx.market_client, "_fetch_from_yfinance", side_effect=fake_fetch):
        register_tools(fake_mcp)
        result = fake_mcp.tools["get_market_quote"](symbols=["AAPL"])

    assert result[0]["symbol"] == "AAPL"
    assert result[0]["price"] == 42.0
