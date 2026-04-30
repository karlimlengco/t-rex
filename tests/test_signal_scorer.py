"""Tests for the signal scoring engine."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dataclasses import replace

from config.profiles import DEFAULT_PROFILE
from trex.engine.signal import Direction, IndicatorResult
from trex.engine.signal_scorer import SignalScorer


def _make_indicator(name: str, direction: Direction, strength: float, **kwargs) -> IndicatorResult:
    return IndicatorResult(name=name, signal=direction, strength=strength, value=kwargs)


class TestSignalScorer:
    def setup_method(self):
        # Disable session/news filters so scoring tests are deterministic regardless of clock.
        profile = replace(DEFAULT_PROFILE, market_filters_enabled=False)
        self.scorer = SignalScorer(profile=profile)

    def test_strong_buy_confluence(self):
        """All indicators agree on BUY with high strength = signal emitted."""
        indicators = [
            _make_indicator("rsi", Direction.BUY, 0.8),
            _make_indicator("macd", Direction.BUY, 0.9),
            _make_indicator("bollinger", Direction.BUY, 0.7),
            _make_indicator("ema_short", Direction.BUY, 0.8),
            _make_indicator("ema_long", Direction.BUY, 0.6),
            _make_indicator("support_resistance", Direction.BUY, 0.7),
            _make_indicator("volume", Direction.BUY, 0.5),
        ]

        signal = self.scorer.score(
            pair_display="EUR/USD",
            timeframe="1h",
            indicators=indicators,
            current_price=1.0850,
            atr=0.0030,
            support=1.0820,
            pip_size=0.0001,
        )

        assert signal is not None
        assert signal.direction == Direction.BUY
        assert signal.confidence >= 60

    def test_weak_signals_no_emission(self):
        """Weak, mixed signals should not produce a signal."""
        indicators = [
            _make_indicator("rsi", Direction.BUY, 0.2),
            _make_indicator("macd", Direction.SELL, 0.3),
            _make_indicator("bollinger", Direction.NEUTRAL, 0.0),
            _make_indicator("ema_short", Direction.BUY, 0.1),
            _make_indicator("ema_long", Direction.SELL, 0.1),
            _make_indicator("support_resistance", Direction.NEUTRAL, 0.0),
            _make_indicator("volume", Direction.NEUTRAL, 0.0, available=False),
        ]

        signal = self.scorer.score(
            pair_display="EUR/USD",
            timeframe="1h",
            indicators=indicators,
            current_price=1.0850,
            atr=0.0030,
            pip_size=0.0001,
        )

        assert signal is None

    def test_sell_signal(self):
        """Strong sell confluence should produce SELL signal."""
        indicators = [
            _make_indicator("rsi", Direction.SELL, 0.8),
            _make_indicator("macd", Direction.SELL, 0.9),
            _make_indicator("bollinger", Direction.SELL, 0.7),
            _make_indicator("ema_short", Direction.SELL, 0.8),
            _make_indicator("ema_long", Direction.SELL, 0.6),
            _make_indicator("support_resistance", Direction.SELL, 0.7),
            _make_indicator("volume", Direction.SELL, 0.5),
        ]

        signal = self.scorer.score(
            pair_display="GBP/USD",
            timeframe="4h",
            indicators=indicators,
            current_price=1.2630,
            atr=0.0045,
            resistance=1.2670,
            pip_size=0.0001,
        )

        assert signal is not None
        assert signal.direction == Direction.SELL
        assert signal.stop_loss > signal.entry_price
        assert signal.take_profit_2r < signal.entry_price

    def test_volume_unavailable_redistribution(self):
        """When volume is unavailable, weight redistributes to other indicators."""
        indicators = [
            _make_indicator("rsi", Direction.BUY, 0.8),
            _make_indicator("macd", Direction.BUY, 0.9),
            _make_indicator("bollinger", Direction.BUY, 0.7),
            _make_indicator("ema_short", Direction.BUY, 0.8),
            _make_indicator("ema_long", Direction.BUY, 0.6),
            _make_indicator("support_resistance", Direction.BUY, 0.7),
            _make_indicator("volume", Direction.NEUTRAL, 0.0, available=False),
        ]

        signal = self.scorer.score(
            pair_display="EUR/USD",
            timeframe="1h",
            indicators=indicators,
            current_price=1.0850,
            atr=0.0030,
            pip_size=0.0001,
        )

        assert signal is not None
        assert signal.confidence >= 60

    def test_risk_levels_buy(self):
        """BUY signal should have SL below entry and TP above."""
        indicators = [
            _make_indicator("rsi", Direction.BUY, 0.9),
            _make_indicator("macd", Direction.BUY, 0.9),
            _make_indicator("bollinger", Direction.BUY, 0.8),
            _make_indicator("ema_short", Direction.BUY, 0.9),
            _make_indicator("ema_long", Direction.BUY, 0.7),
            _make_indicator("support_resistance", Direction.BUY, 0.8),
            _make_indicator("volume", Direction.BUY, 0.6),
        ]

        signal = self.scorer.score(
            pair_display="EUR/USD",
            timeframe="1h",
            indicators=indicators,
            current_price=1.0850,
            atr=0.0030,
            support=1.0820,
            pip_size=0.0001,
        )

        assert signal is not None
        assert signal.stop_loss < signal.entry_price
        assert signal.take_profit_2r > signal.entry_price
        assert signal.take_profit_3r > signal.take_profit_2r
