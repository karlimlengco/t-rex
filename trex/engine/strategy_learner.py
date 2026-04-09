"""Adaptive strategy learner — analyzes completed trades to tune indicator weights,
risk parameters, and scoring thresholds based on what actually works.

Learns from signal_history.json outcomes. Persists adjustments to learned_adjustments.json.
Applied as overrides on top of base strategy profiles.
"""

import json
import os
from dataclasses import dataclass, field

from config.settings import SIGNAL_HISTORY_PATH

LEARNED_PATH = os.path.join(os.path.dirname(SIGNAL_HISTORY_PATH), "learned_adjustments.json")

# Minimum completed trades needed before learning kicks in
MIN_TRADES_TO_LEARN = 10

# How aggressively to shift weights (0.0 = no change, 1.0 = full replacement)
LEARNING_RATE = 0.3

# Clamp: weights can't go below this or above this (relative to original)
WEIGHT_FLOOR = 0.02
WEIGHT_CEILING = 0.35


@dataclass
class IndicatorStats:
    """Performance stats for a single indicator."""
    name: str
    times_agreed_win: int = 0      # indicator agreed with direction AND trade won
    times_agreed_loss: int = 0     # indicator agreed with direction AND trade lost
    times_opposed_win: int = 0     # indicator opposed direction AND trade won
    times_opposed_loss: int = 0    # indicator opposed direction AND trade lost
    total_signals: int = 0

    @property
    def accuracy(self) -> float:
        """How often this indicator correctly predicted the winning direction."""
        correct = self.times_agreed_win + self.times_opposed_loss
        total = self.times_agreed_win + self.times_agreed_loss + self.times_opposed_win + self.times_opposed_loss
        return correct / total if total > 0 else 0.5

    @property
    def contribution_score(self) -> float:
        """Net value: positive = helps, negative = hurts."""
        helped = self.times_agreed_win + self.times_opposed_loss
        hurt = self.times_agreed_loss + self.times_opposed_win
        total = helped + hurt
        if total == 0:
            return 0.0
        return (helped - hurt) / total


class StrategyLearner:
    """Analyzes completed trades and produces strategy adjustments."""

    def __init__(self):
        self._adjustments: dict | None = None

    def analyze(self, entries: list[dict]) -> dict:
        """Analyze completed signal history entries and produce adjustments.

        Returns dict with:
          - weight_adjustments: {indicator_name: new_weight}
          - atr_sl_adjustment: float multiplier (e.g. 1.1 = widen stops 10%)
          - min_confidence_adjustment: int offset (e.g. -5 = lower threshold by 5)
          - indicator_stats: {name: {accuracy, contribution, agreed_wins, ...}}
          - sample_size: int
        """
        completed = [e for e in entries if e.get("outcome") is not None]
        if len(completed) < MIN_TRADES_TO_LEARN:
            return {"skip": True, "reason": f"Need {MIN_TRADES_TO_LEARN} completed trades, have {len(completed)}"}

        wins = [e for e in completed if e["outcome"] in ("WIN_2R", "WIN_3R", "BREAKEVEN")]
        losses = [e for e in completed if e["outcome"] in ("STOPPED_OUT", "EXPIRED")]

        # 1. Indicator accuracy analysis
        ind_stats = self._analyze_indicators(completed, wins, losses)

        # 2. Compute weight adjustments
        weight_adj = self._compute_weight_adjustments(ind_stats)

        # 3. Risk parameter analysis
        atr_adj = self._analyze_risk_params(completed, wins, losses)

        # 4. Confidence threshold analysis
        conf_adj = self._analyze_confidence_threshold(completed, wins, losses)

        result = {
            "weight_adjustments": weight_adj,
            "atr_sl_adjustment": atr_adj,
            "min_confidence_adjustment": conf_adj,
            "indicator_stats": {
                name: {
                    "accuracy": round(s.accuracy, 3),
                    "contribution": round(s.contribution_score, 3),
                    "agreed_wins": s.times_agreed_win,
                    "agreed_losses": s.times_agreed_loss,
                    "opposed_wins": s.times_opposed_win,
                    "opposed_losses": s.times_opposed_loss,
                }
                for name, s in ind_stats.items()
            },
            "sample_size": len(completed),
            "win_rate": round(len(wins) / len(completed) * 100, 1) if completed else 0.0,
            "skip": False,
        }

        return result

    def _analyze_indicators(
        self, completed: list[dict], wins: list[dict], losses: list[dict]
    ) -> dict[str, IndicatorStats]:
        """Track each indicator's alignment with winning/losing trades."""
        stats: dict[str, IndicatorStats] = {}

        for entry in completed:
            direction = entry["direction"]
            is_win = entry["outcome"] in ("WIN_2R", "WIN_3R", "BREAKEVEN")

            for ind in entry.get("indicators", []):
                name = ind["name"]
                if name not in stats:
                    stats[name] = IndicatorStats(name=name)
                s = stats[name]
                s.total_signals += 1

                ind_signal = ind["signal"]
                if ind_signal == "NEUTRAL":
                    continue

                agreed = ind_signal == direction
                if agreed and is_win:
                    s.times_agreed_win += 1
                elif agreed and not is_win:
                    s.times_agreed_loss += 1
                elif not agreed and is_win:
                    s.times_opposed_win += 1
                elif not agreed and not is_win:
                    s.times_opposed_loss += 1

        return stats

    def _compute_weight_adjustments(self, ind_stats: dict[str, IndicatorStats]) -> dict[str, float]:
        """Compute new indicator weights based on contribution scores.

        Uses contribution_score to shift weights: indicators that helped get boosted,
        indicators that hurt get reduced. Normalized to sum to 1.0.
        """
        if not ind_stats:
            return {}

        # Start from equal base, adjust by contribution
        raw_weights = {}
        for name, s in ind_stats.items():
            # Base weight + adjustment based on contribution
            # contribution_score ranges from -1.0 to 1.0
            # Scale it: 0.5 = neutral base, +contribution shifts up/down
            base = 1.0 / len(ind_stats)
            adjustment = s.contribution_score * LEARNING_RATE * base
            new_weight = max(WEIGHT_FLOOR, min(WEIGHT_CEILING, base + adjustment))
            raw_weights[name] = new_weight

        # Normalize to sum to 1.0
        total = sum(raw_weights.values())
        if total > 0:
            return {name: round(w / total, 4) for name, w in raw_weights.items()}
        return {}

    def _analyze_risk_params(
        self, completed: list[dict], wins: list[dict], losses: list[dict]
    ) -> float:
        """Analyze if stops are too tight or too wide.

        Returns ATR SL multiplier adjustment:
          > 1.0 = widen stops (too many stopped out)
          < 1.0 = tighten stops (stops are unnecessarily wide)
          1.0 = no change
        """
        if not completed:
            return 1.0

        total = len(completed)
        stop_outs = sum(1 for e in completed if e["outcome"] == "STOPPED_OUT")
        stop_rate = stop_outs / total

        # If stopped out > 60% of the time, stops are too tight
        if stop_rate > 0.60:
            return 1.15  # widen by 15%
        elif stop_rate > 0.50:
            return 1.08  # widen by 8%
        # If stopped out < 25% but win rate is low, stops might be too wide
        # (trades expire rather than hit TP)
        elif stop_rate < 0.25:
            expired = sum(1 for e in completed if e["outcome"] == "EXPIRED")
            if expired / total > 0.30:
                return 0.92  # tighten by 8% — too many expiring without reaching TP
        return 1.0

    def _analyze_confidence_threshold(
        self, completed: list[dict], wins: list[dict], losses: list[dict]
    ) -> int:
        """Analyze if confidence threshold should be adjusted.

        Returns offset: negative = lower threshold, positive = raise it.
        """
        if len(completed) < MIN_TRADES_TO_LEARN:
            return 0

        # Group by confidence bands
        low_conf = [e for e in completed if e["confidence"] < 55]
        mid_conf = [e for e in completed if 55 <= e["confidence"] < 70]
        high_conf = [e for e in completed if e["confidence"] >= 70]

        def win_rate(group):
            if not group:
                return 0.0
            w = sum(1 for e in group if e["outcome"] in ("WIN_2R", "WIN_3R", "BREAKEVEN"))
            return w / len(group)

        low_wr = win_rate(low_conf)
        high_wr = win_rate(high_conf)

        # If low-confidence signals win often (>50%), lower threshold
        if low_wr > 0.50 and len(low_conf) >= 3:
            return -5
        # If high-confidence signals lose often, raise threshold
        if high_wr < 0.40 and len(high_conf) >= 3:
            return 5
        return 0

    def learn_and_save(self, entries: list[dict]) -> dict:
        """Run analysis and persist adjustments."""
        result = self.analyze(entries)
        if result.get("skip"):
            return result

        self._save(result)
        self._adjustments = result
        return result

    def _save(self, adjustments: dict):
        os.makedirs(os.path.dirname(LEARNED_PATH), exist_ok=True)
        with open(LEARNED_PATH, "w") as f:
            json.dump(adjustments, f, indent=2)

    def load(self) -> dict | None:
        """Load previously learned adjustments from disk."""
        if self._adjustments:
            return self._adjustments
        if not os.path.exists(LEARNED_PATH):
            return None
        try:
            with open(LEARNED_PATH) as f:
                self._adjustments = json.load(f)
            return self._adjustments
        except (json.JSONDecodeError, IOError):
            return None

    def reset(self):
        """Clear learned adjustments."""
        self._adjustments = None
        if os.path.exists(LEARNED_PATH):
            os.remove(LEARNED_PATH)
