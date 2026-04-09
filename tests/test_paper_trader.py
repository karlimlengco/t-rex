"""Tests for the paper trading engine."""

import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from config.settings import SIGNAL_HISTORY_PATH
from trex.engine.paper_trader import PaperTrade, PaperTrader, PAPER_TRADES_PATH
from trex.engine.signal import Direction, Signal
from trex.data.pairs import PairInfo
from datetime import datetime, timezone


@pytest.fixture
def tmp_paths(tmp_path):
    """Provide temp paths for signal history and paper trades."""
    signal_path = str(tmp_path / "signal_history.json")
    paper_path = str(tmp_path / "paper_trades.json")
    return signal_path, paper_path


@pytest.fixture
def mock_signal():
    return Signal(
        pair="EUR/USD",
        direction=Direction.BUY,
        entry_price=1.08500,
        stop_loss=1.08200,
        take_profit_2r=1.09100,
        take_profit_3r=1.09400,
        confidence=72.5,
        timeframe="1h",
        timestamp=datetime.now(timezone.utc),
        indicator_details=[],
    )


class TestPaperTrade:
    def test_dataclass_fields(self):
        trade = PaperTrade(
            id="abc123",
            signal_id="abc123",
            pair="EUR/USD",
            direction="BUY",
            entry_price=1.08500,
            stop_loss=1.08200,
            take_profit_2r=1.09100,
            take_profit_3r=1.09400,
            confidence=72.5,
            timeframe="1h",
            strategy="swing",
            opened_at="2025-01-01T00:00:00+00:00",
        )
        assert trade.pair == "EUR/USD"
        assert trade.outcome is None
        assert trade.pnl_pips == 0.0

    def test_closed_trade(self):
        trade = PaperTrade(
            id="abc123",
            signal_id="abc123",
            pair="EUR/USD",
            direction="BUY",
            entry_price=1.08500,
            stop_loss=1.08200,
            take_profit_2r=1.09100,
            take_profit_3r=1.09400,
            confidence=72.5,
            timeframe="1h",
            strategy="swing",
            opened_at="2025-01-01T00:00:00+00:00",
            closed_at="2025-01-01T01:00:00+00:00",
            exit_price=1.09100,
            outcome="WIN_2R",
            pnl_pips=60.0,
        )
        assert trade.outcome == "WIN_2R"
        assert trade.pnl_pips == 60.0


class TestPaperTraderState:
    def test_save_and_load_state(self, tmp_path):
        paper_path = str(tmp_path / "paper_trades.json")

        with patch("trex.engine.paper_trader.PAPER_TRADES_PATH", paper_path):
            trader = PaperTrader.__new__(PaperTrader)
            trader.open_trades = {}
            trader.closed_trades = []

            trade = PaperTrade(
                id="test1",
                signal_id="test1",
                pair="EUR/USD",
                direction="BUY",
                entry_price=1.08500,
                stop_loss=1.08200,
                take_profit_2r=1.09100,
                take_profit_3r=1.09400,
                confidence=72.5,
                timeframe="1h",
                strategy="swing",
                opened_at="2025-01-01T00:00:00+00:00",
                pip_size=0.0001,
            )
            trader.open_trades["EUR/USD"] = trade
            trader._save_state()

            # Verify file exists
            assert os.path.exists(paper_path)

            # Load into new instance
            trader2 = PaperTrader.__new__(PaperTrader)
            trader2.open_trades = {}
            trader2.closed_trades = []
            with patch("trex.engine.paper_trader.PAPER_TRADES_PATH", paper_path):
                trader2._load_state()

            assert "EUR/USD" in trader2.open_trades
            assert trader2.open_trades["EUR/USD"].entry_price == 1.08500

    def test_load_empty_state(self, tmp_path):
        paper_path = str(tmp_path / "nonexistent.json")
        with patch("trex.engine.paper_trader.PAPER_TRADES_PATH", paper_path):
            trader = PaperTrader.__new__(PaperTrader)
            trader.open_trades = {}
            trader.closed_trades = []
            trader._load_state()
            assert len(trader.open_trades) == 0


class TestPaperTraderStats:
    def test_empty_stats(self):
        trader = PaperTrader.__new__(PaperTrader)
        trader.closed_trades = []
        stats = trader._compute_stats()
        assert stats["total"] == 0
        assert stats["win_rate"] == 0.0

    def test_stats_with_trades(self):
        trader = PaperTrader.__new__(PaperTrader)
        trader.closed_trades = [
            PaperTrade(
                id="1", signal_id="1", pair="EUR/USD", direction="BUY",
                entry_price=1.08500, stop_loss=1.08200, take_profit_2r=1.09100,
                take_profit_3r=1.09400, confidence=72.5, timeframe="1h",
                strategy="swing", opened_at="2025-01-01T00:00:00+00:00",
                outcome="WIN_2R", pnl_pips=60.0,
            ),
            PaperTrade(
                id="2", signal_id="2", pair="GBP/USD", direction="SELL",
                entry_price=1.27000, stop_loss=1.27300, take_profit_2r=1.26400,
                take_profit_3r=1.26100, confidence=65.0, timeframe="1h",
                strategy="swing", opened_at="2025-01-01T01:00:00+00:00",
                outcome="STOPPED_OUT", pnl_pips=-30.0,
            ),
            PaperTrade(
                id="3", signal_id="3", pair="EUR/USD", direction="BUY",
                entry_price=1.08600, stop_loss=1.08300, take_profit_2r=1.09200,
                take_profit_3r=1.09500, confidence=68.0, timeframe="1h",
                strategy="swing", opened_at="2025-01-01T02:00:00+00:00",
                outcome="WIN_2R", pnl_pips=60.0,
            ),
        ]
        stats = trader._compute_stats()
        assert stats["total"] == 3
        assert stats["wins"] == 2
        assert stats["losses"] == 1
        assert stats["win_rate"] == 66.7
        assert stats["total_pips"] == 90.0

    def test_get_closed_trades(self):
        trader = PaperTrader.__new__(PaperTrader)
        trader.closed_trades = [
            PaperTrade(
                id=str(i), signal_id=str(i), pair="EUR/USD", direction="BUY",
                entry_price=1.08500, stop_loss=1.08200, take_profit_2r=1.09100,
                take_profit_3r=1.09400, confidence=72.5, timeframe="1h",
                strategy="swing", opened_at=f"2025-01-0{i+1}T00:00:00+00:00",
                outcome="WIN_2R", pnl_pips=60.0,
            )
            for i in range(5)
        ]
        result = trader.get_closed_trades(limit=3)
        assert len(result) == 3
        # Should be reversed (newest first)
        assert result[0]["id"] == "4"


class TestPaperTraderGetStatus:
    def test_status_structure(self):
        trader = PaperTrader.__new__(PaperTrader)
        trader.open_trades = {}
        trader.closed_trades = []
        trader.running = False
        trader.profile = MagicMock()
        trader.profile.name = "swing"
        trader.timeframe = "1h"
        trader.pairs = [PairInfo(key="EURUSD", td_symbol="EUR/USD", yf_symbol="EURUSD=X", display="EUR/USD", pip_size=0.0001)]

        status = trader.get_status()
        assert status["running"] is False
        assert status["strategy"] == "swing"
        assert status["timeframe"] == "1h"
        assert len(status["pairs"]) == 1
        assert status["open_trades"] == []
        assert "stats" in status
