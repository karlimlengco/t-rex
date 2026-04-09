"""Tests for the adaptive strategy learner."""

import json
import os
from unittest.mock import patch

import pytest

from trex.engine.strategy_learner import StrategyLearner, MIN_TRADES_TO_LEARN


def _make_entry(direction="BUY", outcome="WIN_2R", confidence=65.0, indicators=None):
    """Helper to create a signal history entry."""
    if indicators is None:
        indicators = [
            {"name": "rsi", "signal": direction, "strength": 0.6},
            {"name": "macd", "signal": direction, "strength": 0.5},
            {"name": "bollinger", "signal": direction, "strength": 0.8},
            {"name": "ema_short", "signal": direction, "strength": 0.4},
            {"name": "news", "signal": "NEUTRAL", "strength": 0.0},
        ]
    return {
        "id": "test",
        "pair": "EUR/USD",
        "direction": direction,
        "timeframe": "1h",
        "confidence": confidence,
        "entry_price": 1.08500,
        "stop_loss": 1.08200,
        "take_profit_2r": 1.09100,
        "take_profit_3r": 1.09400,
        "timestamp": "2025-01-01T00:00:00+00:00",
        "indicators": indicators,
        "outcome": outcome,
        "outcome_notes": None,
        "outcome_timestamp": "2025-01-01T01:00:00+00:00",
    }


class TestAnalyzeSkip:
    def test_skips_with_insufficient_trades(self):
        learner = StrategyLearner()
        entries = [_make_entry() for _ in range(5)]
        result = learner.analyze(entries)
        assert result["skip"] is True

    def test_skips_when_no_outcomes(self):
        learner = StrategyLearner()
        entries = [_make_entry(outcome=None) for _ in range(20)]
        # outcome=None means not completed
        # But our helper sets outcome, so let's fix:
        for e in entries:
            e["outcome"] = None
        result = learner.analyze(entries)
        assert result["skip"] is True


class TestIndicatorAnalysis:
    def test_winning_indicators_get_high_accuracy(self):
        learner = StrategyLearner()
        # All BUY signals, all WIN — indicators that agreed with BUY should have high accuracy
        entries = [_make_entry(direction="BUY", outcome="WIN_2R") for _ in range(15)]
        result = learner.analyze(entries)
        assert result["skip"] is False

        stats = result["indicator_stats"]
        # RSI agreed with BUY and all won
        assert stats["rsi"]["accuracy"] >= 0.9
        assert stats["rsi"]["contribution"] > 0

    def test_losing_indicators_get_low_accuracy(self):
        learner = StrategyLearner()
        # All BUY signals, all STOPPED_OUT — indicators that agreed got it wrong
        entries = [_make_entry(direction="BUY", outcome="STOPPED_OUT") for _ in range(15)]
        result = learner.analyze(entries)

        stats = result["indicator_stats"]
        # RSI agreed with BUY but all lost
        assert stats["rsi"]["accuracy"] < 0.2
        assert stats["rsi"]["contribution"] < 0

    def test_mixed_results(self):
        learner = StrategyLearner()
        entries = []
        for i in range(12):
            outcome = "WIN_2R" if i % 3 != 0 else "STOPPED_OUT"
            entries.append(_make_entry(outcome=outcome))
        result = learner.analyze(entries)
        assert result["skip"] is False
        assert result["sample_size"] == 12
        assert 0 < result["win_rate"] < 100


class TestWeightAdjustments:
    def test_weights_sum_to_one(self):
        learner = StrategyLearner()
        entries = [_make_entry(outcome="WIN_2R") for _ in range(15)]
        result = learner.analyze(entries)
        weights = result["weight_adjustments"]
        assert abs(sum(weights.values()) - 1.0) < 0.01

    def test_weights_have_all_indicators(self):
        learner = StrategyLearner()
        entries = [_make_entry(outcome="WIN_2R") for _ in range(15)]
        result = learner.analyze(entries)
        weights = result["weight_adjustments"]
        assert "rsi" in weights
        assert "macd" in weights
        assert "bollinger" in weights


class TestRiskAnalysis:
    def test_high_stop_rate_widens_stops(self):
        learner = StrategyLearner()
        # 70% stopped out
        entries = [_make_entry(outcome="STOPPED_OUT") for _ in range(14)]
        entries += [_make_entry(outcome="WIN_2R") for _ in range(6)]
        result = learner.analyze(entries)
        assert result["atr_sl_adjustment"] > 1.0

    def test_low_stop_rate_no_change(self):
        learner = StrategyLearner()
        entries = [_make_entry(outcome="WIN_2R") for _ in range(15)]
        entries += [_make_entry(outcome="STOPPED_OUT") for _ in range(5)]
        result = learner.analyze(entries)
        assert result["atr_sl_adjustment"] == 1.0


class TestConfidenceAnalysis:
    def test_low_conf_winning_lowers_threshold(self):
        learner = StrategyLearner()
        # Low confidence signals that win
        entries = [_make_entry(confidence=48, outcome="WIN_2R") for _ in range(5)]
        entries += [_make_entry(confidence=72, outcome="WIN_2R") for _ in range(10)]
        result = learner.analyze(entries)
        assert result["min_confidence_adjustment"] < 0

    def test_high_conf_losing_raises_threshold(self):
        learner = StrategyLearner()
        # High-conf signals lose, mid-conf signals win — no low-conf signals to trigger -5 first
        entries = [_make_entry(confidence=75, outcome="STOPPED_OUT") for _ in range(5)]
        entries += [_make_entry(confidence=60, outcome="WIN_2R") for _ in range(10)]
        result = learner.analyze(entries)
        assert result["min_confidence_adjustment"] > 0


class TestPersistence:
    def test_save_and_load(self, tmp_path):
        learned_path = str(tmp_path / "learned.json")
        with patch("trex.engine.strategy_learner.LEARNED_PATH", learned_path):
            learner = StrategyLearner()
            entries = [_make_entry(outcome="WIN_2R") for _ in range(15)]
            result = learner.learn_and_save(entries)
            assert not result.get("skip")
            assert os.path.exists(learned_path)

            # Load in new instance
            learner2 = StrategyLearner()
            loaded = learner2.load()
            assert loaded is not None
            assert "weight_adjustments" in loaded

    def test_reset(self, tmp_path):
        learned_path = str(tmp_path / "learned.json")
        with patch("trex.engine.strategy_learner.LEARNED_PATH", learned_path):
            learner = StrategyLearner()
            entries = [_make_entry(outcome="WIN_2R") for _ in range(15)]
            learner.learn_and_save(entries)
            assert os.path.exists(learned_path)

            learner.reset()
            assert not os.path.exists(learned_path)
            assert learner.load() is None
