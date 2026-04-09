"""Portfolio-level risk guard — prevents correlated and overexposed positions.

Checks run AFTER signals are generated but BEFORE they're shown to the user.
Inspired by TradingAgents' Risk Management Agent.
"""

from __future__ import annotations

from trex.data.signal_store import SignalStore
from trex.engine.signal import Signal


# EUR/USD and GBP/USD are highly correlated — same-direction signals
# on both pairs doubles the USD exposure risk.
CORRELATED_GROUPS = [
    {"EUR/USD", "GBP/USD"},
]


def check_correlation(signals: list[Signal]) -> list[dict]:
    """Check if multiple signals in the same scan are correlated.

    Returns list of warnings (empty = all clear).
    """
    warnings = []

    for group in CORRELATED_GROUPS:
        group_signals = [s for s in signals if s.pair in group]
        if len(group_signals) < 2:
            continue

        # Same direction on correlated pairs = doubled exposure
        directions = {s.direction_str for s in group_signals}
        pairs = [s.pair for s in group_signals]

        if len(directions) == 1:
            warnings.append({
                "type": "correlated_same_direction",
                "pairs": pairs,
                "direction": group_signals[0].direction_str,
                "message": f"Correlated pairs {', '.join(pairs)} both {group_signals[0].direction_str} — doubles USD exposure risk",
            })
        else:
            # Opposite directions on correlated pairs = they cancel out
            warnings.append({
                "type": "correlated_opposite",
                "pairs": pairs,
                "message": f"Correlated pairs {', '.join(pairs)} have opposite signals — they may cancel each other out",
            })

    return warnings


def check_overexposure(signals: list[Signal], max_pending: int = 3) -> list[dict]:
    """Check if too many signals are pending (not yet resolved).

    Prevents stacking too many open positions.
    """
    warnings = []

    store = SignalStore()
    entries = store.get_recent(limit=20)
    pending = [e for e in entries if e.get("outcome") is None]

    if len(pending) >= max_pending:
        warnings.append({
            "type": "overexposure",
            "pending_count": len(pending),
            "max": max_pending,
            "message": f"{len(pending)} signals already pending — consider resolving existing trades before adding more",
        })

    # Check per-pair stacking
    for sig in signals:
        pair_pending = [e for e in pending if e["pair"] == sig.pair]
        if pair_pending:
            warnings.append({
                "type": "pair_stacking",
                "pair": sig.pair,
                "pending_count": len(pair_pending),
                "message": f"{sig.pair} already has {len(pair_pending)} pending signal(s) — avoid stacking",
            })

    return warnings


def run_risk_checks(signals: list[Signal], max_pending: int = 3) -> list[dict]:
    """Run all risk checks on a batch of signals.

    Returns combined list of all warnings.
    """
    warnings = []
    warnings.extend(check_correlation(signals))
    warnings.extend(check_overexposure(signals, max_pending))
    return warnings
