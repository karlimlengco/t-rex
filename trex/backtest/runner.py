"""Walk-forward backtesting engine."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from config.profiles import DEFAULT_PROFILE, StrategyProfile
from trex.engine.signal import Direction, IndicatorResult
from trex.indicators import bollinger, candlestick, ema, macd, rsi, support_resistance, volume
from trex.engine.signal_scorer import SignalScorer


@dataclass
class Trade:
    direction: Direction
    entry_price: float
    stop_loss: float
    take_profit: float
    entry_bar: int
    exit_price: float = 0.0
    exit_bar: int = 0
    pnl_pips: float = 0.0
    won: bool = False


@dataclass
class BacktestResult:
    pair: str
    timeframe: str
    strategy: str = "swing"
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    total_pips: float = 0.0
    avg_win_pips: float = 0.0
    avg_loss_pips: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    trades: list[Trade] = field(default_factory=list)


class BacktestRunner:
    def __init__(self, profile: StrategyProfile | None = None):
        self.profile = profile or DEFAULT_PROFILE
        self.scorer = SignalScorer(profile=self.profile)
        self.min_bars = 50 if self.profile.name == "scalp" else 200

    def run(self, pair_display: str, df: pd.DataFrame, pip_size: float = 0.0001) -> BacktestResult:
        result = BacktestResult(pair=pair_display, timeframe="backtest", strategy=self.profile.name)
        trades: list[Trade] = []
        open_trade: Trade | None = None

        for i in range(self.min_bars, len(df)):
            window = df.iloc[:i + 1]
            curr_high = df.iloc[i]["High"]
            curr_low = df.iloc[i]["Low"]

            # Check if open trade hit SL or TP
            if open_trade:
                if open_trade.direction == Direction.BUY:
                    if curr_low <= open_trade.stop_loss:
                        open_trade.exit_price = open_trade.stop_loss
                        open_trade.exit_bar = i
                        open_trade.pnl_pips = (open_trade.exit_price - open_trade.entry_price) / pip_size
                        open_trade.won = False
                        trades.append(open_trade)
                        open_trade = None
                    elif curr_high >= open_trade.take_profit:
                        open_trade.exit_price = open_trade.take_profit
                        open_trade.exit_bar = i
                        open_trade.pnl_pips = (open_trade.exit_price - open_trade.entry_price) / pip_size
                        open_trade.won = True
                        trades.append(open_trade)
                        open_trade = None
                else:  # SELL
                    if curr_high >= open_trade.stop_loss:
                        open_trade.exit_price = open_trade.stop_loss
                        open_trade.exit_bar = i
                        open_trade.pnl_pips = (open_trade.entry_price - open_trade.exit_price) / pip_size
                        open_trade.won = False
                        trades.append(open_trade)
                        open_trade = None
                    elif curr_low <= open_trade.take_profit:
                        open_trade.exit_price = open_trade.take_profit
                        open_trade.exit_bar = i
                        open_trade.pnl_pips = (open_trade.entry_price - open_trade.exit_price) / pip_size
                        open_trade.won = True
                        trades.append(open_trade)
                        open_trade = None
                continue  # Don't open new trade while one is open

            # Generate indicators on historical window (no lookahead)
            try:
                indicators = [
                    rsi.calculate(window),
                    macd.calculate(window),
                    bollinger.calculate(window),
                    ema.calculate_short(window),
                    ema.calculate_long(window),
                    support_resistance.calculate(window),
                    volume.calculate(window),
                    IndicatorResult(
                        name="news", signal=Direction.NEUTRAL, strength=0.0,
                        value={"available": False, "reason": "not available in backtest"},
                    ),
                    candlestick.calculate(window),
                ]
            except Exception:
                continue

            sr_result = next(ind for ind in indicators if ind.name == "support_resistance")
            atr_val = sr_result.value.get("atr", 0)
            if not atr_val or atr_val == 0:
                continue

            signal = self.scorer.score(
                pair_display=pair_display,
                timeframe="backtest",
                indicators=indicators,
                current_price=window["Close"].iloc[-1],
                atr=atr_val,
                support=sr_result.value.get("support"),
                resistance=sr_result.value.get("resistance"),
                pip_size=pip_size,
            )

            if signal:
                tp = signal.take_profit_2r

                open_trade = Trade(
                    direction=signal.direction,
                    entry_price=signal.entry_price,
                    stop_loss=signal.stop_loss,
                    take_profit=tp,
                    entry_bar=i,
                )

        # Compile results
        result.trades = trades
        result.total_trades = len(trades)
        result.wins = sum(1 for t in trades if t.won)
        result.losses = result.total_trades - result.wins
        result.win_rate = (result.wins / result.total_trades * 100) if result.total_trades > 0 else 0

        win_pips = [t.pnl_pips for t in trades if t.won]
        loss_pips = [abs(t.pnl_pips) for t in trades if not t.won]

        result.total_pips = sum(t.pnl_pips for t in trades)
        result.avg_win_pips = (sum(win_pips) / len(win_pips)) if win_pips else 0
        result.avg_loss_pips = (sum(loss_pips) / len(loss_pips)) if loss_pips else 0

        gross_wins = sum(win_pips)
        gross_losses = sum(loss_pips)
        result.profit_factor = (gross_wins / gross_losses) if gross_losses > 0 else float("inf")

        # Consecutive wins/losses
        max_cw = max_cl = cw = cl = 0
        for t in trades:
            if t.won:
                cw += 1
                cl = 0
                max_cw = max(max_cw, cw)
            else:
                cl += 1
                cw = 0
                max_cl = max(max_cl, cl)
        result.max_consecutive_wins = max_cw
        result.max_consecutive_losses = max_cl

        return result
