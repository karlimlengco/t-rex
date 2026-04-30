"""Momentum Shift Detector — catches V-reversals that lagging indicators miss.

Compares recent price action (last 5 bars) against the prior trend (bars 6-15)
to detect when price has sharply reversed direction. This overrides stale
indicator signals that haven't caught up yet.

Example: Price drops 100 pips over 10 bars, then bounces 80 pips in 5 bars.
MACD/EMA still say SELL, but this detector says BUY because the recent
momentum has flipped.
"""

import pandas as pd

from trex.engine.signal import Direction, IndicatorResult


def calculate(df: pd.DataFrame, lookback: int = 5, trend_lookback: int = 15) -> IndicatorResult:
    """Detect momentum shifts by comparing recent vs prior price movement."""
    if len(df) < trend_lookback + 1:
        return IndicatorResult(
            name="momentum_shift",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"available": False},
        )

    close = df["Close"].values
    high = df["High"].values
    low = df["Low"].values

    # Recent move: last N bars
    recent_close = close[-1]
    recent_start = close[-lookback - 1]
    recent_move = recent_close - recent_start

    # Prior trend: bars before the recent move
    prior_start = close[-trend_lookback - 1]
    prior_end = close[-lookback - 1]
    prior_move = prior_end - prior_start

    # ATR for normalization
    atr_bars = df.tail(14)
    tr_vals = []
    for i in range(1, len(atr_bars)):
        h = atr_bars["High"].iloc[i]
        l = atr_bars["Low"].iloc[i]
        pc = atr_bars["Close"].iloc[i - 1]
        tr_vals.append(max(h - l, abs(h - pc), abs(l - pc)))
    atr = sum(tr_vals) / len(tr_vals) if tr_vals else 1e-10

    # Normalize moves by ATR
    recent_atr = recent_move / atr
    prior_atr = prior_move / atr

    # Recent bar momentum: are the last 3 bars consistently in one direction?
    last3_moves = [close[-i] - close[-i - 1] for i in range(1, min(4, len(close)))]
    bullish_bars = sum(1 for m in last3_moves if m > 0)
    bearish_bars = sum(1 for m in last3_moves if m < 0)

    # V-recovery detection: prior move was strongly one direction,
    # recent move reversed at least 50% of it in fewer bars
    signal = Direction.NEUTRAL
    strength = 0.0

    if prior_atr < -1.0 and recent_atr > 0.5:
        # Prior was bearish, recent is bullish = V-recovery
        recovery_pct = abs(recent_move / prior_move) if prior_move != 0 else 0
        if recovery_pct > 0.4 and bullish_bars >= 2:
            signal = Direction.BUY
            strength = min(1.0, recovery_pct * 0.8)

    elif prior_atr > 1.0 and recent_atr < -0.5:
        # Prior was bullish, recent is bearish = inverted-V rejection
        recovery_pct = abs(recent_move / prior_move) if prior_move != 0 else 0
        if recovery_pct > 0.4 and bearish_bars >= 2:
            signal = Direction.SELL
            strength = min(1.0, recovery_pct * 0.8)

    # Strong recent momentum even without prior trend reversal
    # (sharp breakout move in last 5 bars > 2x ATR)
    elif abs(recent_atr) > 2.0:
        if recent_atr > 0 and bullish_bars >= 2:
            signal = Direction.BUY
            strength = min(0.7, abs(recent_atr) * 0.2)
        elif recent_atr < 0 and bearish_bars >= 2:
            signal = Direction.SELL
            strength = min(0.7, abs(recent_atr) * 0.2)

    return IndicatorResult(
        name="momentum_shift",
        signal=signal,
        strength=round(strength, 2),
        value={
            "recent_move_atr": round(recent_atr, 2),
            "prior_move_atr": round(prior_atr, 2),
            "bullish_bars": bullish_bars,
            "bearish_bars": bearish_bars,
        },
    )
