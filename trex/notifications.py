"""macOS native notifications for active signals."""

import subprocess

from config.settings import NOTIFICATIONS_ENABLED
from trex.engine.signal import Signal


def notify_signal(signal: Signal):
    """Send a macOS notification for a new signal."""
    if not NOTIFICATIONS_ENABLED:
        return

    direction = signal.direction.value
    pair = signal.pair
    confidence = signal.confidence
    entry = signal.entry_price

    decimals = 3 if "JPY" in pair else 2 if "BTC" in pair else 5
    title = f"T-REX: {direction} {pair}"
    body = f"Confidence: {confidence:.0f}% | Entry: {entry:.{decimals}f} | TF: {signal.timeframe}"

    try:
        subprocess.Popen(
            [
                "osascript",
                "-e",
                f'display notification "{body}" with title "{title}" sound name "Glass"',
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass
