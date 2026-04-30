"""Bollinger Bands indicator."""

import pandas as pd

from config.settings import BB_PERIOD, BB_STD_DEV
from trex.engine.signal import Direction, IndicatorResult


def calculate(
    df: pd.DataFrame, period: int = BB_PERIOD, std_dev: float = BB_STD_DEV
) -> IndicatorResult:
    close = df["Close"]

    sma = close.rolling(window=period).mean()
    std = close.rolling(window=period).std()

    upper = sma + (std * std_dev)
    lower = sma - (std * std_dev)
    bandwidth = ((upper - lower) / sma) * 100

    curr_close = close.iloc[-1]
    prev_close = close.iloc[-2] if len(close) >= 2 else curr_close
    curr_upper = upper.iloc[-1]
    curr_lower = lower.iloc[-1]
    curr_sma = sma.iloc[-1]
    curr_bw = bandwidth.iloc[-1]

    # %B indicator: position within bands (0 = lower, 1 = upper)
    band_range = curr_upper - curr_lower
    if band_range > 0:
        pct_b = (curr_close - curr_lower) / band_range
    else:
        pct_b = 0.5

    signal = Direction.NEUTRAL
    strength = 0.0

    # BUY: price at or below lower band, especially with reversal
    if curr_close <= curr_lower:
        signal = Direction.BUY
        strength = min(1.0, 0.7 + (curr_lower - curr_close) / (band_range * 0.1) if band_range > 0 else 0.7)
    elif prev_close <= lower.iloc[-2] and curr_close > curr_lower:
        # Bounced off lower band
        signal = Direction.BUY
        strength = 0.8

    # SELL: price at or above upper band, especially with reversal
    elif curr_close >= curr_upper:
        signal = Direction.SELL
        strength = min(1.0, 0.7 + (curr_close - curr_upper) / (band_range * 0.1) if band_range > 0 else 0.7)
    elif prev_close >= upper.iloc[-2] and curr_close < curr_upper:
        # Rejected from upper band
        signal = Direction.SELL
        strength = 0.8

    # Mild signals based on position within bands
    elif pct_b < 0.3:
        signal = Direction.BUY
        strength = 0.3
    elif pct_b > 0.7:
        signal = Direction.SELL
        strength = 0.3

    # Squeeze detection (low bandwidth = potential breakout)
    avg_bw = bandwidth.tail(50).mean()
    is_squeeze = curr_bw < avg_bw * 0.6

    # Squeeze boosts mean-reversion confidence — bands are tight, price likely to revert
    if is_squeeze and strength > 0:
        strength = min(1.0, strength * 1.2)

    return IndicatorResult(
        name="bollinger",
        signal=signal,
        strength=strength,
        value={
            "upper": round(curr_upper, 5),
            "middle": round(curr_sma, 5),
            "lower": round(curr_lower, 5),
            "pct_b": round(pct_b, 3),
            "bandwidth": round(curr_bw, 4),
            "squeeze": is_squeeze,
        },
    )
