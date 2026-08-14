"""MCP Resources: read-only URI-addressable context feeds the host can
attach to its window without an explicit tool call. Kept side-effect-free.
"""

from __future__ import annotations

import json

from mcpapp.context import get_context


def register_resources(mcp) -> None:

    @mcp.resource("finance://summary")
    def net_worth_summary() -> str:
        """Current net worth breakdown: total cash, total invested, and
        per-account balances."""
        ctx = get_context()
        summary = ctx.store.net_worth_summary()
        return summary.model_dump_json(indent=2)

    @mcp.resource("finance://transactions/recent")
    def recent_transactions() -> str:
        """The last 30 days of categorized transactions across all accounts."""
        ctx = get_context()
        txns = ctx.store.get_recent_transactions(days=30)
        return json.dumps([t.model_dump(mode="json") for t in txns], indent=2)

    @mcp.resource("finance://portfolio/holdings")
    def holdings() -> str:
        """Current stock, ETF, bond, and crypto holdings with cost basis."""
        ctx = get_context()
        h = ctx.store.get_holdings()
        return json.dumps([x.model_dump(mode="json") for x in h], indent=2)

    @mcp.resource("finance://portfolio/live")
    def live_portfolio() -> str:
        """Latest background-polled prices for current holdings, refreshed
        roughly every 30 seconds (see get_live_prices tool for details on
        why this is polling-based rather than push-based)."""
        ctx = get_context()
        return json.dumps(ctx.live_prices().snapshot(), indent=2)

    @mcp.resource("finance://api-usage")
    def api_usage_log() -> str:
        """Recent market-data API call log: which symbols were fetched,
        whether the call was served from cache, and whether the rate
        limiter allowed or blocked it. Useful for explaining throttling
        behavior transparently rather than silently failing.
        """
        ctx = get_context()
        rows = ctx.store.con.execute(
            "SELECT timestamp, symbol, provider, allowed, cached "
            "FROM api_call_log ORDER BY id DESC LIMIT 50"
        ).fetchall()
        entries = [
            {
                "timestamp": str(r[0]),
                "symbol": r[1],
                "provider": r[2],
                "allowed": r[3],
                "cached": r[4],
            }
            for r in rows
        ]
        return json.dumps(entries, indent=2)
