"""Pure quant math. No MCP/Pydantic imports here on purpose — this module
takes numpy arrays in and returns plain dataclasses/dicts out, so it's
independently testable and reusable outside the MCP server entirely.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class QuantReport:
    sharpe_ratio: float
    var_95_1day: float
    var_99_1day: float
    var_95_1month: float
    concentration_hhi: float
    correlation_matrix: dict[str, dict[str, float]]
    notes: list[str] = field(default_factory=list)


def compute_returns(price_history: dict[str, pd.Series]) -> pd.DataFrame:
    """price_history: {symbol: pd.Series of daily close prices, indexed by date}.
    Returns a DataFrame of daily percentage returns, columns = symbols.
    """
    df = pd.DataFrame(price_history).sort_index()
    returns = df.pct_change().dropna(how="all")
    return returns


def sharpe_ratio(portfolio_returns: pd.Series, risk_free_rate_annual: float = 0.045) -> float:
    """Annualized Sharpe ratio from a daily returns series."""
    if portfolio_returns.std() == 0 or len(portfolio_returns) < 2:
        return 0.0
    daily_rf = risk_free_rate_annual / 252
    excess = portfolio_returns - daily_rf
    return float((excess.mean() / portfolio_returns.std()) * np.sqrt(252))


def correlation_matrix(returns: pd.DataFrame) -> dict[str, dict[str, float]]:
    corr = returns.corr().fillna(0.0)
    return {col: {row: round(float(corr.loc[row, col]), 4) for row in corr.index} for col in corr.columns}


def herfindahl_hirschman_index(weights: dict[str, float]) -> float:
    """HHI over portfolio weights (0-1 fractions). Ranges 0 (perfectly
    diversified) to 1 (single position). >0.25 is generally "concentrated."
    """
    total = sum(weights.values())
    if total == 0:
        return 0.0
    shares = [w / total for w in weights.values()]
    return float(sum(s ** 2 for s in shares))


def monte_carlo_var(
    portfolio_returns: pd.Series,
    portfolio_value: float,
    n_simulations: int = 10_000,
    confidence: float = 0.95,
    horizon_days: int = 1,
    seed: int = 42,
) -> float:
    """Monte Carlo VaR using historical mean/std of daily returns, simulating
    `horizon_days`-ahead portfolio value paths. Returns the dollar loss at
    the given confidence level (positive number = potential loss).
    """
    if len(portfolio_returns) < 2:
        return 0.0
    rng = np.random.default_rng(seed)
    mu = portfolio_returns.mean()
    sigma = portfolio_returns.std()

    simulated_daily = rng.normal(mu, sigma, size=(n_simulations, horizon_days))
    cumulative_returns = (1 + simulated_daily).prod(axis=1) - 1
    simulated_values = portfolio_value * (1 + cumulative_returns)
    losses = portfolio_value - simulated_values

    var = np.percentile(losses, confidence * 100)
    return float(max(0.0, var))


def compute_portfolio_health(
    price_history: dict[str, pd.Series],
    weights: dict[str, float],
    portfolio_value: float,
    risk_free_rate_annual: float = 0.045,
) -> QuantReport:
    """Top-level entry point used by the MCP tool layer."""
    notes: list[str] = []

    if len(price_history) < 2:
        notes.append("Fewer than 2 priced holdings — correlation matrix and Sharpe ratio are not meaningful.")

    returns = compute_returns(price_history)

    if returns.empty:
        return QuantReport(
            sharpe_ratio=0.0, var_95_1day=0.0, var_99_1day=0.0, var_95_1month=0.0,
            concentration_hhi=herfindahl_hirschman_index(weights),
            correlation_matrix={}, notes=notes + ["No return history available."],
        )

    aligned_weights = np.array([weights.get(sym, 0.0) for sym in returns.columns])
    if aligned_weights.sum() > 0:
        aligned_weights = aligned_weights / aligned_weights.sum()
    portfolio_returns = (returns.fillna(0.0) * aligned_weights).sum(axis=1)

    sharpe = sharpe_ratio(portfolio_returns, risk_free_rate_annual)
    corr = correlation_matrix(returns)
    hhi = herfindahl_hirschman_index(weights)

    var95_1d = monte_carlo_var(portfolio_returns, portfolio_value, confidence=0.95, horizon_days=1)
    var99_1d = monte_carlo_var(portfolio_returns, portfolio_value, confidence=0.99, horizon_days=1)
    var95_1m = monte_carlo_var(portfolio_returns, portfolio_value, confidence=0.95, horizon_days=21)

    if hhi > 0.25:
        notes.append(f"Portfolio concentration is high (HHI={hhi:.2f}); consider diversifying.")

    return QuantReport(
        sharpe_ratio=round(sharpe, 4),
        var_95_1day=round(var95_1d, 2),
        var_99_1day=round(var99_1d, 2),
        var_95_1month=round(var95_1m, 2),
        concentration_hhi=round(hhi, 4),
        correlation_matrix=corr,
        notes=notes,
    )
