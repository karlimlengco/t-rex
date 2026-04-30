"""Stochastic Oscillator (14,3,3) — momentum/mean-reversion for scalping."""

import pandas as pd

from trex.engine.signal import Direction, IndicatorResult


def calculate(
    df: pd.DataFrame, k_period: int = 14, d_period: int = 3, smooth: int = 3
) -> IndicatorResult:
    high = df["High"]
    low = df["Low"]
    close = df["Close"]

    # %K = (Close - Lowest Low) / (Highest High - Lowest Low) * 100
    lowest_low = low.rolling(window=k_period).min()
    highest_high = high.rolling(window=k_period).max()
    denom = highest_high - lowest_low
    denom = denom.replace(0, float("inf"))

    fast_k = ((close - lowest_low) / denom) * 100

    # Smooth %K
    k_line = fast_k.rolling(window=smooth).mean()

    # %D = SMA of %K
    d_line = k_line.rolling(window=d_period).mean()

    curr_k = k_line.iloc[-1]
    curr_d = d_line.iloc[-1]
    prev_k = k_line.iloc[-2] if len(k_line) >= 2 else curr_k
    prev_d = d_line.iloc[-2] if len(d_line) >= 2 else curr_d

    if pd.isna(curr_k) or pd.isna(curr_d):
        return IndicatorResult(
            name="stochastic",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"available": False},
        )

    signal = Direction.NEUTRAL
    strength = 0.0

    # BUY: %K crosses above %D from oversold zone (< 20)
    if prev_k <= prev_d and curr_k > curr_d and curr_k < 30:
        signal = Direction.BUY
        strength = min(1.0, 0.7 + (20 - min(curr_k, 20)) * 0.03)
    # BUY: deeply oversold
    elif curr_k < 15:
        signal = Direction.BUY
        strength = min(1.0, (20 - curr_k) / 15)
    # BUY: recovering from oversold, %K rising
    elif curr_k < 25 and curr_k > prev_k:
        signal = Direction.BUY
        strength = 0.5

    # SELL: %K crosses below %D from overbought zone (> 80)
    elif prev_k >= prev_d and curr_k < curr_d and curr_k > 70:
        signal = Direction.SELL
        strength = min(1.0, 0.7 + (min(curr_k, 100) - 80) * 0.03)
    # SELL: deeply overbought
    elif curr_k > 85:
        signal = Direction.SELL
        strength = min(1.0, (curr_k - 80) / 15)
    # SELL: falling from overbought, %K declining
    elif curr_k > 75 and curr_k < prev_k:
        signal = Direction.SELL
        strength = 0.5

    return IndicatorResult(
        name="stochastic",
        signal=signal,
        strength=strength,
        value={
            "k": round(curr_k, 2),
            "d": round(curr_d, 2),
            "prev_k": round(prev_k, 2),
            "crossover": (prev_k <= prev_d and curr_k > curr_d)
            or (prev_k >= prev_d and curr_k < curr_d),
        },
    )
