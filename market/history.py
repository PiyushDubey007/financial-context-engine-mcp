"""Historical price fetching for the quant analytics layer. Separate from
client.py (which handles live quotes) since history calls are less
frequent and cached longer.
"""

from __future__ import annotations

import pandas as pd


def get_price_history(symbol: str, period: str = "6mo") -> pd.Series:
    """Fetch daily close prices for a symbol. Returns an empty Series on
    failure rather than raising, so callers can degrade gracefully.
    """
    try:
        import yfinance as yf

        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=period)
        if hist.empty:
            return pd.Series(dtype=float)
        return hist["Close"]
    except Exception:
        return pd.Series(dtype=float)


def get_price_histories(symbols: list[str], period: str = "6mo") -> dict[str, pd.Series]:
    result = {}
    for sym in symbols:
        series = get_price_history(sym, period)
        if not series.empty:
            result[sym] = series
    return result
