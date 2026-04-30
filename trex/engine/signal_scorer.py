"""Dominance-based signal scoring engine.

Confidence is derived from three components:
  1. Dominance ratio  – how much the dominant direction outweighs the opposing one
  2. Average strength – mean strength of the agreeing indicators
  3. Confluence bonus – extra credit when many indicators agree

Additional filters:
  - Opposing indicator penalty: reduces confidence when multiple indicators disagree
  - Trend alignment: penalises signals that fight the long-term EMA trend

This produces realistic scores even when individual indicator strengths are
moderate (0.3-0.5), which is the norm during trending (non-extreme) markets.
"""

from __future__ import annotations

from datetime import datetime, timezone

from config.profiles import DEFAULT_PROFILE, StrategyProfile
from trex.engine import market_filters
from trex.engine.risk_manager import RiskManager
from trex.engine.signal import Direction, IndicatorResult, Signal


class SignalScorer:
    def __init__(self, profile: StrategyProfile | None = None):
        self.profile = profile or DEFAULT_PROFILE
        self._learned = self._load_learned()
        atr_mult = self.profile.atr_sl_multiplier
        if self._learned:
            atr_mult *= self._learned.get("atr_sl_adjustment", 1.0)
        self.risk_manager = RiskManager(
            atr_sl_multiplier=atr_mult,
            min_sl_atr_fraction=self.profile.min_sl_atr_fraction,
            rr_ratios=self.profile.rr_ratios,
        )
        self._store = None
        self._last_filter_status: market_filters.FilterStatus | None = None

    def check_filters(self, pair_display: str) -> market_filters.FilterStatus:
        """Evaluate market filters for a pair without scoring. Useful for UI banners."""
        return market_filters.evaluate(pair_display)

    def _load_learned(self) -> dict | None:
        from trex.engine.strategy_learner import StrategyLearner
        return StrategyLearner().load()

    @property
    def store(self):
        if self._store is None:
            from trex.data.signal_store import SignalStore
            self._store = SignalStore()
        return self._store

    def score(
        self,
        pair_display: str,
        timeframe: str,
        indicators: list[IndicatorResult],
        current_price: float,
        atr: float,
        support: float | None = None,
        resistance: float | None = None,
        pip_size: float = 0.0001,
    ) -> Signal | None:
        if not indicators:
            return None

        p = self.profile

        buy_weight = 0.0
        sell_weight = 0.0
        buy_indicators = []
        sell_indicators = []
        neutral_count = 0

        # Use learned weights if available, otherwise profile defaults
        learned_weights = self._learned.get("weight_adjustments", {}) if self._learned else {}
        base_weights = learned_weights if learned_weights else p.indicator_weights

        # Track available weights (skip unavailable indicators like volume)
        available_weights = {}
        unavailable_weight = 0.0

        for ind in indicators:
            weight = base_weights.get(ind.name, p.indicator_weights.get(ind.name, 0.0))
            if ind.strength == 0.0 and ind.signal == Direction.NEUTRAL:
                if ind.value.get("available") is False:
                    unavailable_weight += weight
                    continue

            available_weights[ind.name] = weight

        # Redistribute unavailable weight proportionally
        if unavailable_weight > 0 and available_weights:
            total_available = sum(available_weights.values())
            if total_available > 0:
                for name in available_weights:
                    available_weights[name] *= (1.0 / total_available)

        # Score each indicator
        for ind in indicators:
            weight = available_weights.get(ind.name, 0.0)
            if weight == 0.0:
                continue

            weighted_score = weight * ind.strength

            if ind.signal == Direction.BUY:
                buy_weight += weighted_score
                buy_indicators.append(ind)
            elif ind.signal == Direction.SELL:
                sell_weight += weighted_score
                sell_indicators.append(ind)
            else:
                neutral_count += 1

        # Determine dominant direction
        if buy_weight > sell_weight and buy_weight > 0:
            direction = Direction.BUY
            dominant_weight = buy_weight
            opposing_weight = sell_weight
            agreeing = len(buy_indicators)
        elif sell_weight > buy_weight and sell_weight > 0:
            direction = Direction.SELL
            dominant_weight = sell_weight
            opposing_weight = buy_weight
            agreeing = len(sell_indicators)
        else:
            return None

        total_active = agreeing + (len(buy_indicators) if direction == Direction.SELL else len(sell_indicators))
        total_available_count = total_active + neutral_count

        # --- Component 1: Dominance ratio (0-1) ---
        total_directional = dominant_weight + opposing_weight
        if total_directional > 0:
            dominance = (dominant_weight - opposing_weight) / total_directional
        else:
            dominance = 0.0

        # --- Component 2: Average strength of agreeing indicators (0-1) ---
        agreeing_indicators = buy_indicators if direction == Direction.BUY else sell_indicators
        avg_strength = sum(ind.strength for ind in agreeing_indicators) / agreeing if agreeing > 0 else 0.0

        # --- Component 3: Breadth — fraction of available indicators that agree ---
        breadth = agreeing / total_available_count if total_available_count > 0 else 0.0

        # --- Combine: weighted blend ---
        # dominance (40%) + avg_strength (35%) + breadth (25%)
        raw_score = (dominance * 0.40) + (avg_strength * 0.35) + (breadth * 0.25)

        # Confluence bonus
        if agreeing >= p.confluence_bonus_min:
            raw_score = min(1.0, raw_score * p.confluence_bonus_multiplier)

        # --- Opposing indicator penalty ---
        opposing_indicators = sell_indicators if direction == Direction.BUY else buy_indicators
        if len(opposing_indicators) >= p.opposing_penalty_threshold:
            raw_score *= p.opposing_penalty_multiplier

        # --- Trend alignment penalty ---
        if p.trend_penalty_multiplier < 1.0:
            ema_long_ind = next(
                (ind for ind in indicators if ind.name == "ema_long"),
                None,
            )
            if ema_long_ind and ema_long_ind.signal != Direction.NEUTRAL:
                if ema_long_ind.signal != direction:
                    raw_score *= p.trend_penalty_multiplier

        # --- History learning penalty ---
        if not p.disable_history_penalty:
            try:
                loss_rate = self.store.get_recent_loss_rate(pair_display, direction.value)
                if loss_rate >= 0.8:
                    raw_score *= 0.60
                elif loss_rate >= 0.6:
                    raw_score *= 0.75
            except Exception:
                pass

        confidence = raw_score * 100

        # Apply learned confidence threshold adjustment
        min_conf = p.min_confidence
        if self._learned:
            min_conf += self._learned.get("min_confidence_adjustment", 0)
            min_conf = max(30, min(80, min_conf))  # clamp to sane range

        if confidence < min_conf:
            return None

        # --- Signal cooldown — prevent rapid BUY↔SELL flips on same pair ---
        if p.signal_cooldown_minutes > 0:
            try:
                recent = self.store.has_recent_signal(pair_display, p.signal_cooldown_minutes)
                if recent and recent["direction"] != direction.value:
                    return None  # opposite signal within cooldown window
            except Exception:
                pass

        # --- Market filters: block during high-impact news / session opens ---
        if p.market_filters_enabled:
            self._last_filter_status = market_filters.evaluate(pair_display)
            if self._last_filter_status.block:
                return None
        else:
            self._last_filter_status = None

        # Calculate risk levels
        levels = self.risk_manager.calculate_levels(
            direction=direction,
            entry=current_price,
            atr=atr,
            support=support,
            resistance=resistance,
            pip_size=pip_size,
        )

        return Signal(
            pair=pair_display,
            direction=direction,
            entry_price=round(current_price, 5),
            stop_loss=levels["stop_loss"],
            take_profit_2r=levels["take_profit_2r"],
            take_profit_3r=levels["take_profit_3r"],
            confidence=round(confidence, 1),
            timeframe=timeframe,
            timestamp=datetime.now(timezone.utc),
            indicator_details=indicators,
        )
