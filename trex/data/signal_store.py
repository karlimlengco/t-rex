"""Persistent signal history store — saves emitted signals to JSON for AI learning."""

import json
import os
import uuid
from datetime import datetime, timezone

from config.settings import SIGNAL_HISTORY_AI_LIMIT, SIGNAL_HISTORY_MAX, SIGNAL_HISTORY_PATH
from trex.engine.signal import Signal
from trex.notifications import notify_signal


class SignalStore:
    def __init__(self, path: str = SIGNAL_HISTORY_PATH):
        self.path = path

    def _load(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path) as f:
            return json.load(f)

    def _save(self, entries: list[dict]):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(entries, f, indent=2)

    def _is_duplicate(self, entries: list[dict], signal: Signal) -> bool:
        """Check if this signal is essentially the same as a recent one (same pair, direction, price)."""
        for entry in entries[:5]:  # only check last 5
            if (
                entry["pair"] == signal.pair
                and entry["direction"] == signal.direction.value
                and entry["timeframe"] == signal.timeframe
                and abs(entry["entry_price"] - signal.entry_price) < signal.entry_price * 0.001
            ):
                return True
        return False

    def has_recent_signal(self, pair: str, cooldown_minutes: int = 30) -> dict | None:
        """Check if there's a recent signal (any direction) for this pair within the cooldown window.

        Returns the conflicting entry dict if found, or None if clear.
        This prevents rapid BUY→SELL or SELL→BUY flips on the same pair.
        """
        from datetime import datetime, timezone, timedelta

        entries = self._load()
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=cooldown_minutes)

        for entry in entries[:10]:
            if entry["pair"] != pair:
                continue
            try:
                ts = datetime.fromisoformat(entry["timestamp"])
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts > cutoff:
                    return entry
            except (KeyError, ValueError):
                continue
        return None

    def save_signal(self, signal: Signal) -> str | None:
        """Save a new signal to history. Returns the generated ID, or None if duplicate."""
        entries = self._load()

        if self._is_duplicate(entries, signal):
            return None

        signal_id = str(uuid.uuid4())[:8]
        entry = {
            "id": signal_id,
            "pair": signal.pair,
            "direction": signal.direction.value,
            "timeframe": signal.timeframe,
            "confidence": signal.confidence,
            "entry_price": signal.entry_price,
            "stop_loss": signal.stop_loss,
            "take_profit_2r": signal.take_profit_2r,
            "take_profit_3r": signal.take_profit_3r,
            "timestamp": signal.timestamp.isoformat(),
            "indicators": [
                {
                    "name": ind.name,
                    "signal": ind.signal.value,
                    "strength": round(ind.strength, 2),
                }
                for ind in signal.indicator_details
                if ind.value.get("available") is not False
            ],
            "outcome": None,
            "outcome_notes": None,
            "outcome_timestamp": None,
        }

        entries.insert(0, entry)

        # Trim to max
        if len(entries) > SIGNAL_HISTORY_MAX:
            entries = entries[:SIGNAL_HISTORY_MAX]

        self._save(entries)
        notify_signal(signal)
        return signal_id

    def update_outcome(self, signal_id: str, outcome: str, notes: str | None = None) -> bool:
        """Update outcome for a signal. outcome: WIN_2R, WIN_3R, STOPPED_OUT, EXPIRED, BREAKEVEN."""
        valid_outcomes = {"WIN_2R", "WIN_3R", "STOPPED_OUT", "EXPIRED", "BREAKEVEN"}
        if outcome not in valid_outcomes:
            return False

        entries = self._load()
        for entry in entries:
            if entry["id"] == signal_id:
                entry["outcome"] = outcome
                entry["outcome_notes"] = notes
                entry["outcome_timestamp"] = datetime.now(timezone.utc).isoformat()
                self._save(entries)
                return True
        return False

    def get_recent(self, limit: int | None = None, pair: str | None = None) -> list[dict]:
        """Get recent signals, optionally filtered by pair."""
        entries = self._load()
        if pair:
            entries = [e for e in entries if e["pair"] == pair]
        limit = limit or SIGNAL_HISTORY_AI_LIMIT
        return entries[:limit]

    def get_all(self) -> list[dict]:
        return self._load()

    def get_stats(self) -> dict:
        """Compute win/loss stats from completed signals."""
        entries = self._load()
        completed = [e for e in entries if e["outcome"] is not None]
        if not completed:
            return {"total": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "pending": len(entries)}

        wins = sum(1 for e in completed if e["outcome"] in ("WIN_2R", "WIN_3R", "BREAKEVEN"))
        losses = sum(1 for e in completed if e["outcome"] in ("STOPPED_OUT", "EXPIRED"))
        pending = sum(1 for e in entries if e["outcome"] is None)

        return {
            "total": len(completed),
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / len(completed) * 100, 1) if completed else 0.0,
            "pending": pending,
        }

    def get_recent_loss_rate(self, pair: str, direction: str, limit: int = 5) -> float:
        """Get loss rate for recent signals matching this pair+direction. Returns 0.0-1.0."""
        entries = self._load()
        matching = [
            e for e in entries
            if e["pair"] == pair
            and e["direction"] == direction
            and e["outcome"] is not None
        ][:limit]

        if not matching:
            return 0.0

        losses = sum(1 for e in matching if e["outcome"] in ("STOPPED_OUT", "EXPIRED"))
        return losses / len(matching)

    def format_for_ai(self, pair: str | None = None) -> str:
        """Format recent signal history as context for AI prompts."""
        recent = self.get_recent(limit=SIGNAL_HISTORY_AI_LIMIT, pair=pair)
        if not recent:
            return "No previous signals recorded."

        stats = self.get_stats()
        lines = []

        if stats["total"] > 0:
            lines.append(
                f"Overall record: {stats['wins']}W / {stats['losses']}L "
                f"({stats['win_rate']:.0f}% win rate) from {stats['total']} completed signals"
            )
            lines.append("")

        lines.append("Recent signals (newest first):")
        for entry in recent:
            outcome = entry["outcome"] or "PENDING"
            ind_summary = ", ".join(
                f"{i['name']}={i['signal']}({i['strength']:.1f})"
                for i in entry.get("indicators", [])
            )
            notes = f" — {entry['outcome_notes']}" if entry.get("outcome_notes") else ""
            lines.append(
                f"- {entry['pair']} {entry['direction']} @ {entry['entry_price']} "
                f"(conf: {entry['confidence']:.0f}%, {entry['timeframe']}) "
                f"→ {outcome}{notes}"
            )
            if ind_summary:
                lines.append(f"  Indicators: {ind_summary}")

        return "\n".join(lines)
