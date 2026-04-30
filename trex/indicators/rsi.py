"""RSI (Relative Strength Index) indicator."""

import pandas as pd

from config.settings import RSI_OVERBOUGHT, RSI_OVERSOLD, RSI_PERIOD
from trex.engine.signal import Direction, IndicatorResult


def calculate(
    df: pd.DataFrame,
    period: int = RSI_PERIOD,
    overbought: int = RSI_OVERBOUGHT,
    oversold: int = RSI_OVERSOLD,
) -> IndicatorResult:
    close = df["Close"]
    delta = close.diff()

    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(alpha=1 / period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period).mean()

    rs = avg_gain / avg_loss.replace(0, float("inf"))
    rsi = 100 - (100 / (1 + rs))

    current_rsi = rsi.iloc[-1]
    prev_rsi = rsi.iloc[-2] if len(rsi) >= 2 else current_rsi

    signal = Direction.NEUTRAL
    strength = 0.0

    # BUY: RSI crossing above oversold or recovering from oversold zone
    if current_rsi < oversold:
        signal = Direction.BUY
        strength = min(1.0, (oversold - current_rsi) / 20)
    elif prev_rsi < oversold <= current_rsi:
        signal = Direction.BUY
        strength = 0.7

    # SELL: RSI crossing below overbought or in overbought zone
    elif current_rsi > overbought:
        signal = Direction.SELL
        strength = min(1.0, (current_rsi - overbought) / 20)
    elif prev_rsi > overbought >= current_rsi:
        signal = Direction.SELL
        strength = 0.7

    # Mild directional bias in middle zone
    elif current_rsi < 45:
        signal = Direction.BUY
        strength = 0.3 + (45 - current_rsi) * 0.02
    elif current_rsi > 55:
        signal = Direction.SELL
        strength = 0.3 + (current_rsi - 55) * 0.02

    return IndicatorResult(
        name="rsi",
        signal=signal,
        strength=strength,
        value={"rsi": round(current_rsi, 2), "prev_rsi": round(prev_rsi, 2)},
    )
