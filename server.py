"""Financial Context Engine — MCP server entrypoint.

Run locally for development (opens MCP Inspector in your browser):
    fastmcp dev server.py

Run for use with Claude Desktop / another MCP host (stdio transport):
    python server.py

No WSL, no Docker required — this is pure Python and runs natively on
Windows, macOS, or Linux. The only external dependency is your Python
environment (see requirements.txt).
"""

from __future__ import annotations

import atexit

from fastmcp import FastMCP

from mcpapp.context import get_context
from mcpapp.prompts import register_prompts
from mcpapp.resources import register_resources
from mcpapp.tools import register_tools

mcp = FastMCP(
    name="Financial Context Engine",
    instructions=(
        "Provides deterministic access to personal financial data: transaction "
        "history, portfolio holdings, live and historical market prices, and "
        "quantitative risk metrics (Sharpe ratio, Value-at-Risk, correlation, "
        "concentration). All numeric calculations are computed in Python, not "
        "estimated by the model — use the tools for any number you report to "
        "the user rather than guessing."
    ),
)

register_tools(mcp)
register_resources(mcp)
register_prompts(mcp)

# Ensure the DB connection and any background polling thread shut down cleanly
atexit.register(lambda: get_context().close())


if __name__ == "__main__":
    mcp.run()
