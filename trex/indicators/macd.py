"""MACD (Moving Average Convergence Divergence) indicator."""

import pandas as pd

from config.settings import MACD_FAST, MACD_SIGNAL, MACD_SLOW
from trex.engine.signal import Direction, IndicatorResult


def calculate(
    df: pd.DataFrame,
    fast: int = MACD_FAST,
    slow: int = MACD_SLOW,
    signal_period: int = MACD_SIGNAL,
) -> IndicatorResult:
    close = df["Close"]

    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal_period, adjust=False).mean()
    histogram = macd_line - signal_line

    curr_macd = macd_line.iloc[-1]
    curr_signal = signal_line.iloc[-1]
    curr_hist = histogram.iloc[-1]
    prev_hist = histogram.iloc[-2] if len(histogram) >= 2 else 0

    # Normalize histogram strength relative to recent range
    hist_range = histogram.tail(50).abs().max()
    if hist_range > 0:
        norm_strength = min(1.0, abs(curr_hist) / hist_range)
    else:
        norm_strength = 0.0

    signal = Direction.NEUTRAL
    strength = 0.0

    # Bullish crossover: histogram turns positive
    if prev_hist <= 0 < curr_hist:
        signal = Direction.BUY
        strength = max(0.6, norm_strength)
    # Bearish crossover: histogram turns negative
    elif prev_hist >= 0 > curr_hist:
        signal = Direction.SELL
        strength = max(0.6, norm_strength)
    # Continuing bullish momentum
    elif curr_hist > 0 and curr_hist > prev_hist:
        signal = Direction.BUY
        strength = max(0.5, norm_strength * 0.9)
    # Continuing bearish momentum
    elif curr_hist < 0 and curr_hist < prev_hist:
        signal = Direction.SELL
        strength = max(0.5, norm_strength * 0.9)
    # Weakening momentum
    elif curr_hist > 0:
        signal = Direction.BUY
        strength = max(0.3, norm_strength * 0.5)
    elif curr_hist < 0:
        signal = Direction.SELL
        strength = max(0.3, norm_strength * 0.5)

    return IndicatorResult(
        name="macd",
        signal=signal,
        strength=strength,
        value={
            "macd": round(curr_macd, 6),
            "signal": round(curr_signal, 6),
            "histogram": round(curr_hist, 6),
        },
    )
