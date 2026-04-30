"""Build indicator list based on strategy profile."""

import pandas as pd

from config.profiles import DEFAULT_PROFILE, StrategyProfile
from trex.indicators import bollinger, candlestick, ema, macd, news, rsi, support_resistance, volume


def calculate_all(df: pd.DataFrame, profile: StrategyProfile | None = None) -> list:
    """Calculate all relevant indicators for the given profile."""
    p = profile or DEFAULT_PROFILE
    weights = p.indicator_weights

    indicators = [
        rsi.calculate(df, period=p.rsi_period, overbought=p.rsi_overbought, oversold=p.rsi_oversold),
        macd.calculate(df),
        bollinger.calculate(df),
    ]

    # Add stochastic if weighted
    if weights.get("stochastic", 0) > 0:
        from trex.indicators import stochastic
        indicators.append(stochastic.calculate(df))

    indicators.extend([
        ema.calculate_short(df),
        ema.calculate_long(df),
        support_resistance.calculate(df),
        volume.calculate(df),
    ])

    # Add news if weighted
    if weights.get("news", 0) > 0:
        indicators.append(news.calculate())

    indicators.append(candlestick.calculate(df))

    # Momentum shift detector — catches V-reversals lagging indicators miss
    if weights.get("momentum_shift", 0) > 0:
        from trex.indicators import momentum_shift
        indicators.append(momentum_shift.calculate(df))

    return indicators
