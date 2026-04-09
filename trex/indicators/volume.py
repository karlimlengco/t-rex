"""Volume analysis indicator."""

import pandas as pd

from config.settings import VOLUME_MA_PERIOD
from trex.engine.signal import Direction, IndicatorResult


def calculate(df: pd.DataFrame, period: int = VOLUME_MA_PERIOD) -> IndicatorResult:
    volume = df["Volume"]

    # If volume data is missing or all zeros, return neutral
    if volume.sum() == 0 or volume.isna().all():
        return IndicatorResult(
            name="volume",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"available": False, "reason": "no volume data"},
        )

    vol_ma = volume.rolling(window=period).mean()
    curr_vol = volume.iloc[-1]
    curr_vol_ma = vol_ma.iloc[-1]

    if curr_vol_ma == 0 or pd.isna(curr_vol_ma):
        return IndicatorResult(
            name="volume",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"available": False, "reason": "insufficient volume history"},
        )

    vol_ratio = curr_vol / curr_vol_ma

    # Determine candle direction
    curr_close = df["Close"].iloc[-1]
    curr_open = df["Open"].iloc[-1]
    is_bullish = curr_close > curr_open
    is_bearish = curr_close < curr_open

    signal = Direction.NEUTRAL
    strength = 0.0

    # Volume spike confirms the candle direction
    if vol_ratio > 1.5:
        if is_bullish:
            signal = Direction.BUY
            strength = min(1.0, (vol_ratio - 1.0) * 0.5)
        elif is_bearish:
            signal = Direction.SELL
            strength = min(1.0, (vol_ratio - 1.0) * 0.5)
    elif vol_ratio > 1.0:
        if is_bullish:
            signal = Direction.BUY
            strength = (vol_ratio - 1.0) * 0.5
        elif is_bearish:
            signal = Direction.SELL
            strength = (vol_ratio - 1.0) * 0.5

    return IndicatorResult(
        name="volume",
        signal=signal,
        strength=strength,
        value={
            "available": True,
            "current_volume": int(curr_vol),
            "volume_ma": int(curr_vol_ma),
            "ratio": round(vol_ratio, 2),
        },
    )
