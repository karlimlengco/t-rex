"""Support and Resistance level detection."""

import numpy as np
import pandas as pd

from config.settings import ATR_PERIOD, SR_LOOKBACK, SR_MIN_TOUCHES, SR_TOLERANCE_ATR_MULT
from trex.engine.signal import Direction, IndicatorResult


def _find_pivot_points(df: pd.DataFrame, lookback: int = SR_LOOKBACK) -> list[float]:
    """Find local highs and lows as potential S/R levels."""
    data = df.tail(lookback)
    highs = data["High"].values
    lows = data["Low"].values
    pivots = []

    for i in range(2, len(data) - 2):
        # Local high
        if highs[i] > highs[i - 1] and highs[i] > highs[i - 2] and \
           highs[i] > highs[i + 1] and highs[i] > highs[i + 2]:
            pivots.append(highs[i])
        # Local low
        if lows[i] < lows[i - 1] and lows[i] < lows[i - 2] and \
           lows[i] < lows[i + 1] and lows[i] < lows[i + 2]:
            pivots.append(lows[i])

    return pivots


def _cluster_levels(pivots: list[float], tolerance: float) -> list[tuple[float, int]]:
    """Cluster nearby pivot points into S/R zones. Returns (level, touch_count)."""
    if not pivots:
        return []

    pivots_sorted = sorted(pivots)
    clusters: list[tuple[float, int]] = []

    current_cluster = [pivots_sorted[0]]
    for p in pivots_sorted[1:]:
        if abs(p - current_cluster[0]) <= tolerance:
            current_cluster.append(p)
        else:
            clusters.append((np.mean(current_cluster), len(current_cluster)))
            current_cluster = [p]

    clusters.append((np.mean(current_cluster), len(current_cluster)))

    # Filter by minimum touches
    return [(level, count) for level, count in clusters if count >= SR_MIN_TOUCHES]


def _calculate_atr(df: pd.DataFrame, period: int = ATR_PERIOD) -> float:
    high = df["High"]
    low = df["Low"]
    close = df["Close"]

    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    return tr.rolling(window=period).mean().iloc[-1]


def calculate(df: pd.DataFrame) -> IndicatorResult:
    atr = _calculate_atr(df)
    tolerance = atr * SR_TOLERANCE_ATR_MULT

    pivots = _find_pivot_points(df)
    levels = _cluster_levels(pivots, tolerance)

    if not levels:
        return IndicatorResult(
            name="support_resistance",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"support": None, "resistance": None, "atr": round(atr, 6), "levels": []},
        )

    curr_price = df["Close"].iloc[-1]

    # Find nearest support (below price) and resistance (above price)
    support_levels = [(l, c) for l, c in levels if l < curr_price]
    resistance_levels = [(l, c) for l, c in levels if l > curr_price]

    nearest_support = max(support_levels, key=lambda x: x[0])[0] if support_levels else None
    nearest_resistance = min(resistance_levels, key=lambda x: x[0])[0] if resistance_levels else None

    signal = Direction.NEUTRAL
    strength = 0.0

    # Price near support - BUY signal
    if nearest_support and abs(curr_price - nearest_support) <= atr:
        signal = Direction.BUY
        proximity = 1.0 - (abs(curr_price - nearest_support) / atr)
        touch_count = max(c for l, c in support_levels if abs(l - nearest_support) < tolerance)
        strength = min(1.0, proximity * 0.6 + min(touch_count / 5, 0.4))

    # Price near resistance - SELL signal
    elif nearest_resistance and abs(curr_price - nearest_resistance) <= atr:
        signal = Direction.SELL
        proximity = 1.0 - (abs(curr_price - nearest_resistance) / atr)
        touch_count = max(c for l, c in resistance_levels if abs(l - nearest_resistance) < tolerance)
        strength = min(1.0, proximity * 0.6 + min(touch_count / 5, 0.4))

    return IndicatorResult(
        name="support_resistance",
        signal=signal,
        strength=strength,
        value={
            "support": round(nearest_support, 5) if nearest_support else None,
            "resistance": round(nearest_resistance, 5) if nearest_resistance else None,
            "atr": round(atr, 6),
            "levels": [(round(l, 5), c) for l, c in levels],
        },
    )
