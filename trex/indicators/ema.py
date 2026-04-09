"""EMA Crossover indicators (short-term 9/21 and long-term 50/200)."""

import pandas as pd

from config.settings import EMA_FAST_LONG, EMA_FAST_SHORT, EMA_SLOW_LONG, EMA_SLOW_SHORT
from trex.engine.signal import Direction, IndicatorResult


def _crossover_signal(
    fast_ema: pd.Series, slow_ema: pd.Series, name: str
) -> IndicatorResult:
    curr_fast = fast_ema.iloc[-1]
    curr_slow = slow_ema.iloc[-1]
    prev_fast = fast_ema.iloc[-2] if len(fast_ema) >= 2 else curr_fast
    prev_slow = slow_ema.iloc[-2] if len(slow_ema) >= 2 else curr_slow

    # Distance between EMAs as % of price (for strength)
    distance_pct = abs(curr_fast - curr_slow) / curr_slow * 100

    signal = Direction.NEUTRAL
    strength = 0.0

    # Bullish crossover
    if prev_fast <= prev_slow and curr_fast > curr_slow:
        signal = Direction.BUY
        strength = min(1.0, 0.7 + distance_pct * 2)
    # Bearish crossover
    elif prev_fast >= prev_slow and curr_fast < curr_slow:
        signal = Direction.SELL
        strength = min(1.0, 0.7 + distance_pct * 2)
    # Already above: bullish trend
    elif curr_fast > curr_slow:
        signal = Direction.BUY
        strength = min(0.6, 0.2 + distance_pct)
    # Already below: bearish trend
    elif curr_fast < curr_slow:
        signal = Direction.SELL
        strength = min(0.6, 0.2 + distance_pct)

    return IndicatorResult(
        name=name,
        signal=signal,
        strength=strength,
        value={
            "fast_ema": round(curr_fast, 5),
            "slow_ema": round(curr_slow, 5),
            "crossover": prev_fast <= prev_slow and curr_fast > curr_slow
            or prev_fast >= prev_slow and curr_fast < curr_slow,
        },
    )


def calculate_short(df: pd.DataFrame) -> IndicatorResult:
    close = df["Close"]
    fast = close.ewm(span=EMA_FAST_SHORT, adjust=False).mean()
    slow = close.ewm(span=EMA_SLOW_SHORT, adjust=False).mean()
    return _crossover_signal(fast, slow, "ema_short")


def calculate_long(df: pd.DataFrame) -> IndicatorResult:
    close = df["Close"]
    fast = close.ewm(span=EMA_FAST_LONG, adjust=False).mean()
    slow = close.ewm(span=EMA_SLOW_LONG, adjust=False).mean()
    return _crossover_signal(fast, slow, "ema_long")
