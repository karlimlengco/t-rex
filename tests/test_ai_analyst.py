"""Tests for AI analyst module."""

import sys
import os
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trex.ai.analyst import _format_indicator_breakdown, analyze_signal
from trex.engine.signal import Direction, IndicatorResult, Signal


class TestFormatIndicatorBreakdown:
    def test_formats_buy_indicator(self):
        indicators = [
            IndicatorResult(name="rsi", signal=Direction.BUY, strength=0.8, value={"rsi": 28.5}),
        ]
        result = _format_indicator_breakdown(indicators)
        assert "rsi" in result
        assert "BUY" in result
        assert "0.80" in result

    def test_formats_unavailable_volume(self):
        indicators = [
            IndicatorResult(name="volume", signal=Direction.NEUTRAL, strength=0.0, value={"available": False}),
        ]
        result = _format_indicator_breakdown(indicators)
        assert "unavailable" in result

    def test_formats_multiple_indicators(self):
        indicators = [
            IndicatorResult(name="rsi", signal=Direction.BUY, strength=0.8, value={"rsi": 28.5}),
            IndicatorResult(name="macd", signal=Direction.SELL, strength=0.6, value={"histogram": -0.001}),
        ]
        result = _format_indicator_breakdown(indicators)
        assert "rsi" in result
        assert "macd" in result
        assert "BUY" in result
        assert "SELL" in result


class TestAnalyzeSignal:
    def test_raises_when_ollama_not_running(self):
        signal = Signal(
            pair="EUR/USD",
            direction=Direction.BUY,
            entry_price=1.0850,
            stop_loss=1.0820,
            take_profit_2r=1.0910,
            take_profit_3r=1.0940,
            confidence=72.0,
            timeframe="1h",
            timestamp=datetime.now(timezone.utc),
            indicator_details=[],
        )

        with patch("trex.ai.analyst.ollama.Client") as mock_cls:
            mock_client = MagicMock()
            mock_client.list.side_effect = Exception("Connection refused")
            mock_cls.return_value = mock_client
            try:
                analyze_signal(signal)
                assert False, "Should have raised ConnectionError"
            except ConnectionError as e:
                assert "Ollama is not running" in str(e)

    @patch("trex.ai.analyst._get_client")
    def test_calls_ollama_with_signal_data(self, mock_get_client):
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        # Mock model list to include our model
        mock_model = MagicMock()
        mock_model.model = "qwen2.5:3b"
        mock_models = MagicMock()
        mock_models.models = [mock_model]
        mock_client.list.return_value = mock_models

        mock_response = MagicMock()
        mock_response.message.content = "Test analysis from Ollama"
        mock_client.chat.return_value = mock_response

        signal = Signal(
            pair="EUR/USD",
            direction=Direction.BUY,
            entry_price=1.0850,
            stop_loss=1.0820,
            take_profit_2r=1.0910,
            take_profit_3r=1.0940,
            confidence=72.0,
            timeframe="1h",
            timestamp=datetime.now(timezone.utc),
            indicator_details=[
                IndicatorResult(name="rsi", signal=Direction.BUY, strength=0.8, value={"rsi": 28.5}),
            ],
        )

        result = analyze_signal(signal)

        assert result == "Test analysis from Ollama"
        mock_client.chat.assert_called_once()
        call_kwargs = mock_client.chat.call_args[1]
        assert call_kwargs["model"] == "qwen2.5:3b"
        # Check the user message contains signal data
        user_msg = call_kwargs["messages"][1]["content"]
        assert "EUR/USD" in user_msg
        assert "BUY" in user_msg

    @patch("trex.ai.analyst._get_client")
    def test_jpy_pair_formatting(self, mock_get_client):
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        mock_model = MagicMock()
        mock_model.model = "qwen2.5:3b"
        mock_models = MagicMock()
        mock_models.models = [mock_model]
        mock_client.list.return_value = mock_models

        mock_response = MagicMock()
        mock_response.message.content = "JPY analysis"
        mock_client.chat.return_value = mock_response

        signal = Signal(
            pair="USD/JPY",
            direction=Direction.SELL,
            entry_price=150.500,
            stop_loss=151.000,
            take_profit_2r=149.500,
            take_profit_3r=149.000,
            confidence=65.0,
            timeframe="4h",
            timestamp=datetime.now(timezone.utc),
            indicator_details=[],
        )

        result = analyze_signal(signal)
        assert result == "JPY analysis"

        call_kwargs = mock_client.chat.call_args[1]
        user_msg = call_kwargs["messages"][1]["content"]
        assert "150.500" in user_msg
