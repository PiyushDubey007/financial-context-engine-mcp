"""MCP Tools: the callable, side-effecting (or at least active) functions
exposed to the host LLM. Every tool returns a Pydantic model so FastMCP can
generate a proper JSON schema — never a bare dict.
"""

from __future__ import annotations

from datetime import date, datetime

from db.models import Holding, NetWorthSummary, PortfolioHealthReport, Quote, RebalancePlan, Transaction
from analytics.quant import compute_portfolio_health
from market.history import get_price_histories
from mcpapp.context import get_context


def register_tools(mcp) -> None:
    """Registers all tools onto the given FastMCP server instance."""

    @mcp.tool()
    def get_market_quote(symbols: list[str]) -> list[dict]:
        """Fetch current price, P/E ratio, and 52-week range for one or more
        ticker symbols. Requests are rate-limited and cached (60s TTL) to
        protect the underlying market data provider's quota. If a symbol is
        rate-limited, its entry will contain an 'error' field instead of price
        data — check for that before assuming the fetch succeeded.
        """
        ctx = get_context()
        results = ctx.market_client.get_quotes(symbols)
        return [r.model_dump() for r in results]

    @mcp.tool()
    def query_ledger(
        category: str, start_date: str | None = None, min_amount: float | None = None
    ) -> list[dict]:
        """Query transaction history filtered by category, with optional
        start date (YYYY-MM-DD) and minimum absolute amount. Use this to
        answer questions like 'how much did I spend on dining this month'.
        """
        ctx = get_context()
        parsed_date = date.fromisoformat(start_date) if start_date else None
        txns = ctx.store.query_by_category(category, start_date=parsed_date, min_amount=min_amount)
        return [t.model_dump(mode="json") for t in txns]

    @mcp.tool()
    def get_recent_transactions(days: int = 30) -> list[dict]:
        """Fetch all transactions from the last N days across all accounts."""
        ctx = get_context()
        txns = ctx.store.get_recent_transactions(days=days)
        return [t.model_dump(mode="json") for t in txns]

    @mcp.tool()
    def get_net_worth() -> dict:
        """Compute current net worth: total cash, total invested (at cost
        basis), and a breakdown by account.
        """
        ctx = get_context()
        return ctx.store.net_worth_summary().model_dump()

    @mcp.tool()
    def compute_portfolio_health_report() -> dict:
        """Compute real portfolio risk metrics: annualized Sharpe ratio,
        Monte Carlo Value-at-Risk (95%/99% confidence, 1-day and 1-month
        horizons), a correlation matrix across holdings, and a Herfindahl-
        Hirschman concentration index. All numbers are computed
        deterministically in Python from historical price data — this tool
        exists specifically so the model doesn't have to estimate or guess
        risk figures.
        """
        ctx = get_context()
        holdings = ctx.store.get_holdings()
        if not holdings:
            return PortfolioHealthReport(
                sharpe_ratio=0.0, var_95_1day=0.0, var_99_1day=0.0, var_95_1month=0.0,
                concentration_hhi=0.0, correlation_matrix={}, notes=["No holdings on record."],
            ).model_dump()

        symbols = [h.symbol for h in holdings]
        price_history = get_price_histories(symbols)

        # value each holding using the latest price available in history,
        # falling back to cost basis if a symbol's history fetch failed
        weights: dict[str, float] = {}
        portfolio_value = 0.0
        for h in holdings:
            if h.symbol in price_history and not price_history[h.symbol].empty:
                latest_price = float(price_history[h.symbol].iloc[-1])
            else:
                latest_price = h.cost_basis
            value = latest_price * h.quantity
            weights[h.symbol] = value
            portfolio_value += value

        report = compute_portfolio_health(
            price_history=price_history,
            weights=weights,
            portfolio_value=portfolio_value,
            risk_free_rate_annual=ctx.risk_free_rate,
        )
        return PortfolioHealthReport(
            sharpe_ratio=report.sharpe_ratio,
            var_95_1day=report.var_95_1day,
            var_99_1day=report.var_99_1day,
            var_95_1month=report.var_95_1month,
            concentration_hhi=report.concentration_hhi,
            correlation_matrix=report.correlation_matrix,
            notes=report.notes,
        ).model_dump()

    @mcp.tool()
    def get_live_prices() -> dict:
        """Get the latest polled prices for your current holdings (refreshed
        roughly every 30s in the background, not on every call). Faster than
        get_market_quote for repeated checks since it reads an in-memory
        snapshot instead of touching the rate limiter each time.
        """
        ctx = get_context()
        return ctx.live_prices().snapshot()

    @mcp.tool()
    def get_rebalance_suggestions(target_allocation: dict[str, float]) -> dict:
        """Given a target allocation (e.g. {'equity': 0.6, 'bond': 0.3,
        'crypto': 0.1}), compare it against current holdings by asset class
        and suggest dollar-value trades to move toward the target. Positive
        values mean buy, negative values mean sell.
        """
        ctx = get_context()
        holdings = ctx.store.get_holdings()

        current_value_by_class: dict[str, float] = {}
        total_value = 0.0
        for h in holdings:
            value = h.cost_basis * h.quantity  # cost-basis valuation; live pricing optional upgrade
            current_value_by_class[h.asset_class] = current_value_by_class.get(h.asset_class, 0.0) + value
            total_value += value

        current_allocation = {
            k: round(v / total_value, 4) if total_value > 0 else 0.0
            for k, v in current_value_by_class.items()
        }

        suggested_trades: dict[str, float] = {}
        all_classes = set(target_allocation) | set(current_allocation)
        for asset_class in all_classes:
            target_value = target_allocation.get(asset_class, 0.0) * total_value
            current_value = current_value_by_class.get(asset_class, 0.0)
            suggested_trades[asset_class] = round(target_value - current_value, 2)

        return RebalancePlan(
            target_allocation=target_allocation,
            current_allocation=current_allocation,
            suggested_trades=suggested_trades,
        ).model_dump()
