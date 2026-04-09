"""Paper trading engine — autonomous mock trading with strategy-based signal execution."""

import json
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from config.profiles import DEFAULT_PROFILE, StrategyProfile, get_profile
from config.settings import SIGNAL_HISTORY_PATH
from trex.data.fetcher import DataFetcher
from trex.data.pairs import PairInfo, get_all_pairs, get_pair
from trex.data.signal_store import SignalStore
from trex.engine.signal import Direction, Signal
from trex.engine.signal_scorer import SignalScorer
from trex.engine.strategy_learner import StrategyLearner
from trex.indicators import bollinger, candlestick, ema, macd, news, rsi, support_resistance, volume


PAPER_TRADES_PATH = os.path.join(os.path.dirname(SIGNAL_HISTORY_PATH), "paper_trades.json")


@dataclass
class PaperTrade:
    id: str
    signal_id: str
    pair: str
    direction: str  # "BUY" or "SELL"
    entry_price: float
    stop_loss: float
    take_profit_2r: float
    take_profit_3r: float
    confidence: float
    timeframe: str
    strategy: str
    opened_at: str
    closed_at: str | None = None
    exit_price: float | None = None
    outcome: str | None = None  # WIN_2R, WIN_3R, STOPPED_OUT
    pnl_pips: float = 0.0
    pip_size: float = 0.0001


class PaperTrader:
    """Runs autonomous paper trading — scans, executes, monitors, and learns."""

    def __init__(
        self,
        strategy: str = "swing",
        pair_keys: list[str] | None = None,
        timeframe: str | None = None,
    ):
        self.profile = get_profile(strategy)
        self.timeframe = timeframe or self.profile.default_timeframe
        self.pairs = [get_pair(k) for k in pair_keys] if pair_keys else self._default_pairs()
        self.fetcher = DataFetcher()
        self.store = SignalStore()
        self.scorer = SignalScorer(profile=self.profile)
        self.learner = StrategyLearner()
        self.open_trades: dict[str, PaperTrade] = {}  # pair_key -> trade
        self.closed_trades: list[PaperTrade] = []
        self.running = False
        self._trades_since_learn = 0
        self._load_state()

    def _default_pairs(self) -> list[PairInfo]:
        """Only use default-checked pairs for paper trading."""
        from config.settings import PAIRS
        return [get_pair(k) for k, v in PAIRS.items() if v.get("default_checked", True)]

    def _load_state(self):
        """Load persisted paper trades on startup."""
        if not os.path.exists(PAPER_TRADES_PATH):
            return
        try:
            with open(PAPER_TRADES_PATH) as f:
                data = json.load(f)
            for t in data.get("open", []):
                trade = PaperTrade(**t)
                self.open_trades[trade.pair] = trade
            for t in data.get("closed", []):
                self.closed_trades.append(PaperTrade(**t))
        except (json.JSONDecodeError, TypeError):
            pass

    def _save_state(self):
        """Persist paper trades to disk."""
        os.makedirs(os.path.dirname(PAPER_TRADES_PATH), exist_ok=True)
        data = {
            "open": [asdict(t) for t in self.open_trades.values()],
            "closed": [asdict(t) for t in self.closed_trades[-200:]],
        }
        with open(PAPER_TRADES_PATH, "w") as f:
            json.dump(data, f, indent=2)

    def _scan_for_signals(self) -> list[tuple[Signal, PairInfo]]:
        """Run a scan cycle and return signals with their pair info."""
        self.fetcher.clear_cache()
        min_bars = 50 if self.profile.name == "scalp" else 200
        data = self.fetcher.fetch_multi(self.pairs, self.timeframe)
        signals = []

        for pair in self.pairs:
            if pair.key not in data:
                continue
            df = data[pair.key]
            if len(df) < min_bars:
                continue

            try:
                indicators = [
                    rsi.calculate(df),
                    macd.calculate(df),
                    bollinger.calculate(df),
                    ema.calculate_short(df),
                    ema.calculate_long(df),
                    support_resistance.calculate(df),
                    volume.calculate(df),
                    news.calculate(),
                    candlestick.calculate(df),
                ]
            except Exception:
                continue

            sr_result = next(ind for ind in indicators if ind.name == "support_resistance")
            atr_val = sr_result.value.get("atr", 0)
            if not atr_val:
                continue

            signal = self.scorer.score(
                pair_display=pair.display,
                timeframe=self.timeframe,
                indicators=indicators,
                current_price=float(df["Close"].iloc[-1]),
                atr=atr_val,
                support=sr_result.value.get("support"),
                resistance=sr_result.value.get("resistance"),
                pip_size=pair.pip_size,
            )

            if signal:
                signals.append((signal, pair))

        return signals

    def _check_open_trades(self):
        """Check open trades against current prices, close if SL/TP hit."""
        if not self.open_trades:
            return

        # Fetch current prices for pairs with open trades
        open_pairs = []
        for pair_display, trade in self.open_trades.items():
            try:
                pair_info = get_pair(trade.pair.replace("/", "").replace(" ", ""))
                open_pairs.append(pair_info)
            except ValueError:
                continue

        if not open_pairs:
            return

        quotes = self.fetcher.fetch_quotes_multi(open_pairs)

        closed_keys = []
        for pair_info in open_pairs:
            pair_display = pair_info.display
            if pair_display not in self.open_trades:
                continue

            trade = self.open_trades[pair_display]
            quote = quotes.get(pair_info.key, {})
            bid = quote.get("bid", 0.0)
            ask = quote.get("ask", 0.0)

            if bid <= 0 or ask <= 0:
                continue

            # Use mid price for evaluation
            current_price = (bid + ask) / 2

            outcome = None
            exit_price = 0.0

            if trade.direction == "BUY":
                # Check SL (sell at bid)
                if bid <= trade.stop_loss:
                    outcome = "STOPPED_OUT"
                    exit_price = bid
                # Check TP 2R (sell at bid)
                elif bid >= trade.take_profit_2r:
                    outcome = "WIN_2R"
                    exit_price = bid
            else:  # SELL
                # Check SL (buy at ask)
                if ask >= trade.stop_loss:
                    outcome = "STOPPED_OUT"
                    exit_price = ask
                # Check TP 2R (buy at ask)
                elif ask <= trade.take_profit_2r:
                    outcome = "WIN_2R"
                    exit_price = ask

            if outcome:
                trade.outcome = outcome
                trade.exit_price = exit_price
                trade.closed_at = datetime.now(timezone.utc).isoformat()

                if trade.direction == "BUY":
                    trade.pnl_pips = (exit_price - trade.entry_price) / trade.pip_size
                else:
                    trade.pnl_pips = (trade.entry_price - exit_price) / trade.pip_size

                # Record outcome in signal store for history learning
                self.store.update_outcome(trade.signal_id, outcome, notes="paper-trade auto")

                self.closed_trades.append(trade)
                closed_keys.append(pair_display)

        for key in closed_keys:
            del self.open_trades[key]

        # Trigger strategy learning after every 5 closed trades
        if closed_keys:
            self._trades_since_learn += len(closed_keys)
            if self._trades_since_learn >= 5:
                self._run_learning()
                self._trades_since_learn = 0

    def _open_trade(self, signal: Signal, pair: PairInfo):
        """Open a paper trade from a signal."""
        # Save signal to store and get ID
        signal_id = self.store.save_signal(signal)
        if not signal_id:
            return  # duplicate

        trade = PaperTrade(
            id=signal_id,
            signal_id=signal_id,
            pair=pair.display,
            direction=signal.direction.value,
            entry_price=signal.entry_price,
            stop_loss=signal.stop_loss,
            take_profit_2r=signal.take_profit_2r,
            take_profit_3r=signal.take_profit_3r,
            confidence=signal.confidence,
            timeframe=signal.timeframe,
            strategy=self.profile.name,
            opened_at=datetime.now(timezone.utc).isoformat(),
            pip_size=pair.pip_size,
        )

        self.open_trades[pair.display] = trade

    def _run_learning(self):
        """Run strategy learner on completed trade history and rebuild scorer."""
        try:
            entries = self.store.get_all()
            result = self.learner.learn_and_save(entries)
            if not result.get("skip"):
                # Rebuild scorer with new learned adjustments
                self.scorer = SignalScorer(profile=self.profile)
        except Exception:
            pass

    def get_learned_adjustments(self) -> dict | None:
        """Get current learned adjustments."""
        return self.learner.load()

    def run_cycle(self) -> dict:
        """Run one scan-check-execute cycle. Returns cycle summary."""
        # 1. Check existing open trades
        self._check_open_trades()

        # 2. Scan for new signals
        signals = self._scan_for_signals()

        # 3. Open trades for signals on pairs without open trades
        new_trades = []
        for signal, pair in signals:
            if pair.display in self.open_trades:
                continue  # already have a trade on this pair
            self._open_trade(signal, pair)
            new_trades.append(pair.display)

        # 4. Persist state
        self._save_state()

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "signals_found": len(signals),
            "new_trades": new_trades,
            "open_count": len(self.open_trades),
            "closed_this_cycle": [
                t.pair for t in self.closed_trades
                if t.closed_at and t.closed_at > (datetime.now(timezone.utc).isoformat()[:10])
            ],
        }

    def get_status(self) -> dict:
        """Get current paper trading status."""
        stats = self._compute_stats()
        open_list = []
        for t in self.open_trades.values():
            open_list.append({
                "id": t.id,
                "pair": t.pair,
                "direction": t.direction,
                "entry_price": t.entry_price,
                "stop_loss": t.stop_loss,
                "take_profit_2r": t.take_profit_2r,
                "confidence": t.confidence,
                "opened_at": t.opened_at,
            })

        return {
            "running": self.running,
            "strategy": self.profile.name,
            "timeframe": self.timeframe,
            "pairs": [p.display for p in self.pairs],
            "open_trades": open_list,
            "stats": stats,
        }

    def _compute_stats(self) -> dict:
        """Compute win/loss/pnl stats from closed trades."""
        if not self.closed_trades:
            return {"total": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "total_pips": 0.0, "avg_pips": 0.0}

        wins = sum(1 for t in self.closed_trades if t.outcome in ("WIN_2R", "WIN_3R"))
        losses = sum(1 for t in self.closed_trades if t.outcome == "STOPPED_OUT")
        total = wins + losses
        total_pips = sum(t.pnl_pips for t in self.closed_trades)

        return {
            "total": total,
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / total * 100, 1) if total > 0 else 0.0,
            "total_pips": round(total_pips, 1),
            "avg_pips": round(total_pips / total, 1) if total > 0 else 0.0,
        }

    def get_closed_trades(self, limit: int = 50) -> list[dict]:
        """Get recent closed trades."""
        trades = self.closed_trades[-limit:]
        return [asdict(t) for t in reversed(trades)]

    def run_loop(self, on_cycle=None):
        """Run paper trading loop continuously."""
        self.running = True
        interval = self.profile.refresh_intervals.get(self.timeframe, 60)

        while self.running:
            try:
                result = self.run_cycle()
                if on_cycle:
                    on_cycle(result)
            except Exception as e:
                if on_cycle:
                    on_cycle({"error": str(e)})
            time.sleep(interval)

    def stop(self):
        self.running = False
        self._save_state()

    def reset(self):
        """Clear all paper trades."""
        self.open_trades.clear()
        self.closed_trades.clear()
        self._save_state()
