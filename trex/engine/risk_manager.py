"""Risk management - Stop Loss and Take Profit calculation."""

from trex.engine.signal import Direction


class RiskManager:
    def __init__(
        self,
        atr_sl_multiplier: float = 2.0,
        min_sl_atr_fraction: float = 1.0,
        rr_ratios: tuple[float, ...] = (2.0, 3.0),
    ):
        self.atr_sl_multiplier = atr_sl_multiplier
        self.min_sl_atr_fraction = min_sl_atr_fraction
        self.rr_ratios = rr_ratios

    def calculate_levels(
        self,
        direction: Direction,
        entry: float,
        atr: float,
        support: float | None = None,
        resistance: float | None = None,
        pip_size: float = 0.0001,
    ) -> dict:
        atr_stop_distance = atr * self.atr_sl_multiplier
        min_stop_distance = atr * self.min_sl_atr_fraction
        buffer = pip_size * 5  # 5 pip buffer beyond S/R

        if direction == Direction.BUY:
            # SL below entry - use S/R if available and logical
            atr_sl = entry - atr_stop_distance
            if support and support < entry and (entry - support) < atr_stop_distance * 1.5:
                sl = support - buffer
            else:
                sl = atr_sl

            # Enforce minimum SL distance
            if (entry - sl) < min_stop_distance:
                sl = entry - min_stop_distance

            risk = entry - sl
            tp_2r = entry + (risk * self.rr_ratios[0])
            tp_3r = entry + (risk * self.rr_ratios[1])

        else:  # SELL
            atr_sl = entry + atr_stop_distance
            if resistance and resistance > entry and (resistance - entry) < atr_stop_distance * 1.5:
                sl = resistance + buffer
            else:
                sl = atr_sl

            # Enforce minimum SL distance
            if (sl - entry) < min_stop_distance:
                sl = entry + min_stop_distance

            risk = sl - entry
            tp_2r = entry - (risk * self.rr_ratios[0])
            tp_3r = entry - (risk * self.rr_ratios[1])

        return {
            "stop_loss": round(sl, 5),
            "take_profit_2r": round(tp_2r, 5),
            "take_profit_3r": round(tp_3r, 5),
            "risk_distance": round(risk, 5),
        }
