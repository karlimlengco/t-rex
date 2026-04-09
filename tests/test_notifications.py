"""Tests for the notification module."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from unittest.mock import patch
from datetime import datetime, timezone

from trex.engine.signal import Signal, Direction
from trex.notifications import notify_signal


def _make_signal(pair="EUR/USD", direction=Direction.BUY, confidence=72.0):
    return Signal(
        pair=pair,
        direction=direction,
        entry_price=1.08550,
        stop_loss=1.08200,
        take_profit_2r=1.09250,
        take_profit_3r=1.09600,
        confidence=confidence,
        timeframe="1h",
        timestamp=datetime.now(timezone.utc),
    )


class TestNotifications(unittest.TestCase):

    @patch("trex.notifications.subprocess.Popen")
    def test_notify_signal_calls_osascript(self, mock_popen):
        sig = _make_signal()
        notify_signal(sig)
        mock_popen.assert_called_once()
        args = mock_popen.call_args[0][0]
        self.assertEqual(args[0], "osascript")
        self.assertIn("BUY EUR/USD", args[2])
        self.assertIn("72%", args[2])

    @patch("trex.notifications.subprocess.Popen")
    @patch("trex.notifications.NOTIFICATIONS_ENABLED", False)
    def test_notify_disabled_does_not_call(self, mock_popen):
        sig = _make_signal()
        notify_signal(sig)
        mock_popen.assert_not_called()

    @patch("trex.notifications.subprocess.Popen", side_effect=Exception("fail"))
    def test_notify_exception_swallowed(self, mock_popen):
        sig = _make_signal()
        # Should not raise
        notify_signal(sig)

    @patch("trex.notifications.subprocess.Popen")
    def test_notify_btc_formatting(self, mock_popen):
        sig = _make_signal(pair="BTC/USD")
        sig.entry_price = 65432.50
        notify_signal(sig)
        args = mock_popen.call_args[0][0]
        self.assertIn("65432.50", args[2])

    @patch("trex.notifications.subprocess.Popen")
    def test_notify_sell_direction(self, mock_popen):
        sig = _make_signal(direction=Direction.SELL)
        notify_signal(sig)
        args = mock_popen.call_args[0][0]
        self.assertIn("SELL EUR/USD", args[2])


if __name__ == "__main__":
    unittest.main()
