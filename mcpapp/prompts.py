"""MCP Prompts: pre-configured workflow templates that show up in the host
client's prompt menu. Each one pre-loads the relevant resources into the
returned message so a single click gives the model real context, not just
a text template with no data behind it.
"""

from __future__ import annotations

from mcpapp.context import get_context


def register_prompts(mcp) -> None:

    @mcp.prompt()
    def monthly_budget_audit() -> str:
        """Review the last 30 days of spending and identify non-essential
        spending trends and savings opportunities."""
        ctx = get_context()
        txns = ctx.store.get_recent_transactions(days=30)
        summary = ctx.store.net_worth_summary()

        lines = [
            "You are auditing my last 30 days of spending. Here is my current net worth summary:",
            summary.model_dump_json(indent=2),
            "",
            f"And here are my {len(txns)} transactions from the last 30 days:",
        ]
        for t in txns[:50]:  # cap to keep the prompt reasonably sized
            lines.append(f"- {t.date} | {t.category} | {t.amount:+.2f} | {t.description or ''}")

        lines.append("")
        lines.append(
            "Identify non-essential spending categories, flag any unusual spikes, "
            "and suggest 2-3 concrete, realistic ways I could reduce spending next month. "
            "Be specific and reference actual categories/amounts from the data above."
        )
        return "\n".join(lines)

    @mcp.prompt()
    def rebalance_analysis() -> str:
        """Compare current portfolio holdings against a target allocation
        and recommend rebalancing steps."""
        ctx = get_context()
        holdings = ctx.store.get_holdings()

        lines = [
            "You are analyzing my investment portfolio for rebalancing. Here are my current holdings:",
        ]
        for h in holdings:
            lines.append(
                f"- {h.symbol} ({h.asset_class}): {h.quantity} units, "
                f"cost basis ${h.cost_basis:.2f}/unit, purchased {h.purchase_date}"
            )
        lines.append("")
        lines.append(
            "Ask me what my target asset allocation is (e.g. 60% equity / 30% bonds / 10% crypto) "
            "if I haven't stated it, then use the get_rebalance_suggestions tool to compute concrete "
            "dollar-value trades. Also call compute_portfolio_health_report to check whether my current "
            "risk profile (Sharpe ratio, concentration) supports the rebalance I'm asking about."
        )
        return "\n".join(lines)
