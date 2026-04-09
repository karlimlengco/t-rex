"""Candlestick (bar chart) pattern recognition indicator."""

import pandas as pd

from trex.engine.signal import Direction, IndicatorResult


def calculate(df: pd.DataFrame) -> IndicatorResult:
    """Detect common candlestick patterns from OHLC data."""
    if len(df) < 3:
        return IndicatorResult(
            name="candlestick",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"available": False},
        )

    o = df["Open"].values
    h = df["High"].values
    l = df["Low"].values
    c = df["Close"].values

    # Current and previous bars
    o1, h1, l1, c1 = o[-1], h[-1], l[-1], c[-1]
    o2, h2, l2, c2 = o[-2], h[-2], l[-2], c[-2]
    o3, h3, l3, c3 = o[-3], h[-3], l[-3], c[-3]

    body1 = abs(c1 - o1)
    body2 = abs(c2 - o2)
    range1 = h1 - l1
    range2 = h2 - l2

    # Avoid division by zero
    if range1 == 0:
        range1 = 1e-10
    if range2 == 0:
        range2 = 1e-10

    upper_wick1 = h1 - max(o1, c1)
    lower_wick1 = min(o1, c1) - l1

    bullish1 = c1 > o1
    bearish1 = c1 < o1
    bullish2 = c2 > o2
    bearish2 = c2 < o2

    patterns = []

    # ── Hammer (bullish reversal) ──
    # Small body at top, long lower wick (>= 2x body)
    if lower_wick1 >= body1 * 2 and upper_wick1 < body1 * 0.5 and body1 > 0:
        # Stronger if preceded by downtrend (last 5 bars declining)
        if c[-6] > c[-2]:
            patterns.append(("hammer", Direction.BUY, 0.7))

    # ── Shooting Star (bearish reversal) ──
    # Small body at bottom, long upper wick (>= 2x body)
    if upper_wick1 >= body1 * 2 and lower_wick1 < body1 * 0.5 and body1 > 0:
        if c[-6] < c[-2]:
            patterns.append(("shooting_star", Direction.SELL, 0.7))

    # ── Bullish Engulfing ──
    # Previous bearish, current bullish body fully engulfs previous body
    if bearish2 and bullish1 and o1 <= c2 and c1 >= o2 and body1 > body2:
        patterns.append(("bullish_engulfing", Direction.BUY, 0.8))

    # ── Bearish Engulfing ──
    if bullish2 and bearish1 and o1 >= c2 and c1 <= o2 and body1 > body2:
        patterns.append(("bearish_engulfing", Direction.SELL, 0.8))

    # ── Doji (indecision) ──
    # Body is very small relative to range
    if body1 < range1 * 0.1:
        patterns.append(("doji", Direction.NEUTRAL, 0.3))

    # ── Morning Star (bullish reversal — 3-bar pattern) ──
    # Bar 3: bearish, Bar 2: small body (star), Bar 1: bullish closing above midpoint of bar 3
    body3 = abs(c3 - o3)
    if (bearish2 is False and body2 < body3 * 0.3
            and bearish1 is False and bullish1 and c1 > (o3 + c3) / 2
            and c3 < o3 and body3 > range1 * 0.3):
        # Recheck: bar3 bearish, bar2 small, bar1 bullish
        if c3 < o3 and body2 < body3 * 0.3 and bullish1 and c1 > (o3 + c3) / 2:
            patterns.append(("morning_star", Direction.BUY, 0.85))

    # ── Evening Star (bearish reversal — 3-bar pattern) ──
    if (c3 > o3 and body2 < body3 * 0.3
            and bearish1 and c1 < (o3 + c3) / 2):
        patterns.append(("evening_star", Direction.SELL, 0.85))

    # ── Three White Soldiers (bullish continuation) ──
    if (c3 > o3 and c2 > o2 and c1 > o1
            and c1 > c2 > c3 and o2 > o3 and o1 > o2):
        patterns.append(("three_white_soldiers", Direction.BUY, 0.75))

    # ── Three Black Crows (bearish continuation) ──
    if (c3 < o3 and c2 < o2 and c1 < o1
            and c1 < c2 < c3 and o2 < o3 and o1 < o2):
        patterns.append(("three_black_crows", Direction.SELL, 0.75))

    # Pick the strongest pattern
    if not patterns:
        return IndicatorResult(
            name="candlestick",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"pattern": "none"},
        )

    # Sort by strength descending
    patterns.sort(key=lambda x: x[2], reverse=True)
    best_name, best_dir, best_strength = patterns[0]

    # Aggregate: if multiple patterns agree, boost strength slightly
    agreeing = [p for p in patterns if p[1] == best_dir and p[0] != best_name]
    if agreeing:
        best_strength = min(1.0, best_strength + 0.1)

    all_names = [p[0] for p in patterns]

    return IndicatorResult(
        name="candlestick",
        signal=best_dir,
        strength=round(best_strength, 2),
        value={
            "pattern": best_name,
            "all_patterns": all_names,
        },
    )
