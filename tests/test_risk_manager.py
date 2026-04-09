"""Tests for risk management calculations."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trex.engine.risk_manager import RiskManager
from trex.engine.signal import Direction


class TestRiskManager:
    def setup_method(self):
        self.rm = RiskManager()

    def test_buy_levels(self):
        levels = self.rm.calculate_levels(
            direction=Direction.BUY,
            entry=1.0850,
            atr=0.0030,
            pip_size=0.0001,
        )

        assert levels["stop_loss"] < 1.0850
        assert levels["take_profit_2r"] > 1.0850
        assert levels["take_profit_3r"] > levels["take_profit_2r"]
        assert levels["risk_distance"] > 0

    def test_sell_levels(self):
        levels = self.rm.calculate_levels(
            direction=Direction.SELL,
            entry=1.2630,
            atr=0.0045,
            pip_size=0.0001,
        )

        assert levels["stop_loss"] > 1.2630
        assert levels["take_profit_2r"] < 1.2630
        assert levels["take_profit_3r"] < levels["take_profit_2r"]

    def test_support_used_for_buy_sl(self):
        """When support is close and logical, use it for SL."""
        levels_with_sr = self.rm.calculate_levels(
            direction=Direction.BUY,
            entry=1.0850,
            atr=0.0030,
            support=1.0830,
            pip_size=0.0001,
        )

        levels_without_sr = self.rm.calculate_levels(
            direction=Direction.BUY,
            entry=1.0850,
            atr=0.0030,
            pip_size=0.0001,
        )

        # With support, SL should be placed below it
        assert levels_with_sr["stop_loss"] < 1.0830

    def test_resistance_used_for_sell_sl(self):
        """When resistance is close and logical, use it for SL."""
        levels = self.rm.calculate_levels(
            direction=Direction.SELL,
            entry=1.2630,
            atr=0.0045,
            resistance=1.2660,
            pip_size=0.0001,
        )

        # SL should be above resistance
        assert levels["stop_loss"] > 1.2660

    def test_rr_ratio_2(self):
        """Take profit at 1:2 should be exactly 2x the risk."""
        levels = self.rm.calculate_levels(
            direction=Direction.BUY,
            entry=1.0000,
            atr=0.0020,
            pip_size=0.0001,
        )

        risk = levels["risk_distance"]
        expected_tp2 = 1.0000 + (risk * 2)
        assert abs(levels["take_profit_2r"] - expected_tp2) < 0.00001

    def test_jpy_pair_pip_size(self):
        """JPY pairs use 0.01 pip size."""
        levels = self.rm.calculate_levels(
            direction=Direction.BUY,
            entry=150.500,
            atr=0.500,
            pip_size=0.01,
        )

        assert levels["stop_loss"] < 150.500
        assert levels["take_profit_2r"] > 150.500

    def test_btcusd_pip_size(self):
        """BTC/USD uses 1.0 pip size."""
        levels = self.rm.calculate_levels(
            direction=Direction.BUY,
            entry=87000.00,
            atr=1500.0,
            pip_size=1.0,
        )

        assert levels["stop_loss"] < 87000.00
        assert levels["take_profit_2r"] > 87000.00
