import numpy as np
import pandas as pd
import pytest

from analytics.quant import (
    compute_portfolio_health,
    compute_returns,
    correlation_matrix,
    herfindahl_hirschman_index,
    monte_carlo_var,
    sharpe_ratio,
)


def make_price_series(prices: list[float], start="2026-01-01") -> pd.Series:
    dates = pd.date_range(start=start, periods=len(prices), freq="D")
    return pd.Series(prices, index=dates)


def test_compute_returns_basic():
    history = {"A": make_price_series([100, 110, 121])}  # +10% each day
    returns = compute_returns(history)
    assert pytest.approx(returns["A"].iloc[0], rel=1e-6) == 0.10
    assert pytest.approx(returns["A"].iloc[1], rel=1e-6) == 0.10


def test_sharpe_ratio_zero_std_returns_zero():
    flat_returns = pd.Series([0.0, 0.0, 0.0, 0.0])
    assert sharpe_ratio(flat_returns) == 0.0


def test_sharpe_ratio_positive_for_upward_trend():
    # positive daily returns with small noise (zero-variance series correctly
    # hits the zero-std guard and returns 0.0, so we add a touch of noise)
    rng = np.random.default_rng(0)
    returns = pd.Series(0.002 + rng.normal(0, 0.0005, 60))
    result = sharpe_ratio(returns, risk_free_rate_annual=0.045)
    assert result > 0


def test_herfindahl_hirschman_index_single_position_is_one():
    hhi = herfindahl_hirschman_index({"AAPL": 100.0})
    assert hhi == pytest.approx(1.0)


def test_herfindahl_hirschman_index_equal_weights():
    # 4 equal positions -> HHI = 4 * (0.25^2) = 0.25
    hhi = herfindahl_hirschman_index({"A": 25, "B": 25, "C": 25, "D": 25})
    assert hhi == pytest.approx(0.25)


def test_correlation_matrix_perfectly_correlated_assets():
    # B always moves identically to A -> correlation should be ~1.0
    prices_a = [100, 105, 110, 108, 115, 120]
    history = {
        "A": make_price_series(prices_a),
        "B": make_price_series(prices_a),  # identical series
    }
    returns = compute_returns(history)
    corr = correlation_matrix(returns)
    assert corr["A"]["B"] == pytest.approx(1.0, abs=1e-4)
    assert corr["A"]["A"] == pytest.approx(1.0, abs=1e-4)


def test_monte_carlo_var_scales_with_portfolio_value():
    rng = np.random.default_rng(1)
    returns = pd.Series(rng.normal(0.0005, 0.01, 252))
    var_small = monte_carlo_var(returns, portfolio_value=10_000, confidence=0.95)
    var_large = monte_carlo_var(returns, portfolio_value=100_000, confidence=0.95)
    # 10x portfolio value should give ~10x VaR
    assert var_large == pytest.approx(var_small * 10, rel=0.05)


def test_monte_carlo_var_higher_confidence_means_higher_var():
    rng = np.random.default_rng(1)
    returns = pd.Series(rng.normal(0.0, 0.02, 252))
    var_95 = monte_carlo_var(returns, portfolio_value=10_000, confidence=0.95)
    var_99 = monte_carlo_var(returns, portfolio_value=10_000, confidence=0.99)
    assert var_99 >= var_95


def test_compute_portfolio_health_end_to_end():
    rng = np.random.default_rng(7)
    history = {
        "VTI": make_price_series((100 * (1 + rng.normal(0.0004, 0.01, 100)).cumprod()).tolist()),
        "BTC-USD": make_price_series((30000 * (1 + rng.normal(0.001, 0.04, 100)).cumprod()).tolist()),
    }
    weights = {"VTI": 0.7, "BTC-USD": 0.3}
    report = compute_portfolio_health(history, weights, portfolio_value=50_000)

    assert isinstance(report.sharpe_ratio, float)
    assert report.var_95_1day >= 0
    assert report.var_99_1day >= report.var_95_1day
    assert 0 <= report.concentration_hhi <= 1
    assert "VTI" in report.correlation_matrix
    assert "BTC-USD" in report.correlation_matrix["VTI"]


def test_compute_portfolio_health_handles_empty_history():
    report = compute_portfolio_health({}, {}, portfolio_value=1000)
    assert report.sharpe_ratio == 0.0
    assert "No return history available." in report.notes
