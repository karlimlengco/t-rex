"""T-REX Web Dashboard — Flask app with REST API."""

import json
import os
import sys

import numpy as np

# Ensure project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from flask import Flask, jsonify, request, render_template

from config.profiles import PROFILES, get_profile
from config.settings import PAIRS, TIMEFRAMES
from trex.data.fetcher import DataFetcher
from trex.data.pairs import PairInfo, get_all_pairs, get_pair
from trex.data.signal_store import SignalStore
from trex.engine.signal import Direction
from trex.engine.signal_scorer import SignalScorer
from trex.indicators import bollinger, candlestick, ema, macd, news, rsi, support_resistance, volume

app = Flask(
    __name__,
    template_folder=os.path.join(os.path.dirname(__file__), "templates"),
    static_folder=os.path.join(os.path.dirname(__file__), "static"),
)


def _convert_numpy(obj):
    """Recursively convert numpy types to native Python for JSON serialization."""
    if isinstance(obj, dict):
        return {k: _convert_numpy(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_convert_numpy(v) for v in obj]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj

fetcher = DataFetcher()
store = SignalStore()


@app.after_request
def _cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@app.route("/api/config")
def api_config():
    pair_list = [
        {"key": k, "display": v["display"], "default_checked": v.get("default_checked", True)}
        for k, v in PAIRS.items()
    ]
    profile_list = [
        {
            "name": p.name,
            "display": p.display_name,
            "timeframes": p.timeframes,
            "default_tf": p.default_timeframe,
            "refresh": p.refresh_intervals,
        }
        for p in PROFILES.values()
    ]
    return jsonify({"pairs": pair_list, "profiles": profile_list, "timeframes": TIMEFRAMES})


def _serialize_scan_result(pair: PairInfo, df, indicators, signal, quote, profile, data_source: str = "unknown"):
    """Convert scan result to JSON-serializable dict."""
    curr_price = float(df["Close"].iloc[-1]) if len(df) >= 1 else 0.0
    prev_price = float(df["Close"].iloc[-2]) if len(df) >= 2 else curr_price
    change_pct = ((curr_price - prev_price) / prev_price) * 100 if prev_price else 0.0

    # Extract timestamp of the last bar from the DataFrame index
    price_time = ""
    try:
        last_idx = df.index[-1]
        price_time = str(last_idx)[:19]  # "2025-01-01 12:00:00"
    except Exception:
        pass

    bid = quote.get("bid", 0.0)
    ask = quote.get("ask", 0.0)
    spread_pips = (ask - bid) / pair.pip_size if bid > 0 and ask > 0 else 0.0

    weights = profile.indicator_weights

    buy_count = sum(1 for i in indicators if i.signal == Direction.BUY)
    sell_count = sum(1 for i in indicators if i.signal == Direction.SELL)
    buy_weight = sum(
        weights.get(i.name, 0) * i.strength
        for i in indicators if i.signal == Direction.BUY
    )
    sell_weight = sum(
        weights.get(i.name, 0) * i.strength
        for i in indicators if i.signal == Direction.SELL
    )

    if buy_weight > sell_weight and buy_count > sell_count:
        bias = "BUY"
    elif sell_weight > buy_weight and sell_count > buy_count:
        bias = "SELL"
    elif buy_weight > sell_weight:
        bias = "BUY"
    elif sell_weight > buy_weight:
        bias = "SELL"
    else:
        bias = "NEUTRAL"

    indicator_list = []
    for ind in indicators:
        available = ind.value.get("available", True)
        indicator_list.append({
            "name": ind.name,
            "signal": ind.signal.value,
            "strength": round(float(ind.strength), 2),
            "available": bool(available is not False),
            "value": _convert_numpy(ind.value),
        })

    result = {
        "pair": pair.display,
        "pair_key": pair.key,
        "price": round(curr_price, 5),
        "price_time": price_time,
        "data_source": data_source,
        "bid": round(bid, 5),
        "ask": round(ask, 5),
        "spread_pips": round(spread_pips, 1),
        "change_pct": round(change_pct, 2),
        "bias": bias,
        "buy_count": buy_count,
        "sell_count": sell_count,
        "indicators": indicator_list,
        "signal": None,
    }

    if signal:
        decimals = 3 if "JPY" in pair.display else 5
        result["signal"] = {
            "direction": signal.direction.value,
            "confidence": signal.confidence,
            "entry_price": round(signal.entry_price, decimals),
            "stop_loss": round(signal.stop_loss, decimals),
            "take_profit_2r": round(signal.take_profit_2r, decimals),
            "take_profit_3r": round(signal.take_profit_3r, decimals),
        }

    return result


@app.route("/")
def index():
    pair_list = [{"key": k, "display": v["display"], "default_checked": v.get("default_checked", True)} for k, v in PAIRS.items()]
    profile_list = [{"name": p.name, "display": p.display_name, "timeframes": p.timeframes, "default_tf": p.default_timeframe, "refresh": p.refresh_intervals} for p in PROFILES.values()]
    return render_template("index.html", pairs=pair_list, profiles=profile_list)


@app.route("/api/scan")
def api_scan():
    strategy = request.args.get("strategy", "swing")
    try:
        profile = get_profile(strategy)
    except ValueError:
        profile = get_profile("swing")

    timeframe = request.args.get("tf", profile.default_timeframe)
    pair_keys = request.args.get("pairs", "")

    if pair_keys:
        pairs = [get_pair(k.strip().upper()) for k in pair_keys.split(",") if k.strip()]
    else:
        pairs = get_all_pairs()

    scorer = SignalScorer(profile=profile)

    fetcher.clear_cache()
    data = fetcher.fetch_multi(pairs, timeframe)
    quotes = fetcher.fetch_quotes_multi(pairs)

    # Scalp mode needs fewer bars to start (shorter timeframes have less history)
    min_bars = 50 if profile.name == "scalp" else 200

    results = []
    signals = []

    for pair in pairs:
        if pair.key not in data:
            continue

        df = data[pair.key]
        if len(df) < min_bars:
            continue

        try:
            inds = [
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

        sr_result = next(ind for ind in inds if ind.name == "support_resistance")
        atr_val = sr_result.value.get("atr", 0)
        if not atr_val:
            continue

        signal = scorer.score(
            pair_display=pair.display,
            timeframe=timeframe,
            indicators=inds,
            current_price=float(df["Close"].iloc[-1]),
            atr=atr_val,
            support=sr_result.value.get("support"),
            resistance=sr_result.value.get("resistance"),
            pip_size=pair.pip_size,
        )

        if signal:
            store.save_signal(signal)
            signals.append(signal)

        quote = quotes.get(pair.key, {})
        results.append(_serialize_scan_result(pair, df, inds, signal, quote, profile, data_source=fetcher.source_for(pair.key)))

    # Risk guard — portfolio-level checks (always runs when signals exist)
    risk_warnings = []
    if signals:
        from trex.engine.risk_guard import run_risk_checks
        risk_warnings = run_risk_checks(signals)

    # AI debate gate + analysis (optional — add ?ai=1)
    ai_analysis = None
    ai_gates = []
    if request.args.get("ai"):
        try:
            from trex.ai.analyst import analyze_no_signals, analyze_signal
            from trex.ai.debate import debate_signal

            # Debate each signal — bull/bear/judge adjusts confidence
            gated_signals = []
            for sig in signals[:3]:
                gate = debate_signal(sig)
                ai_gates.append({"pair": sig.pair, **gate})

                # Apply adjustment to signal confidence
                if gate["adjustment"] != 0:
                    sig.confidence = round(max(0, sig.confidence + gate["adjustment"]), 1)

                    # Update the serialized result to reflect new confidence
                    for r in results:
                        if r["pair"] == sig.pair and r["signal"]:
                            r["signal"]["confidence"] = sig.confidence
                            r["signal"]["ai_adjustment"] = gate["adjustment"]
                            r["signal"]["ai_reason"] = gate["reason"]
                            r["signal"]["ai_winner"] = gate.get("winner", "")

                # Drop signal if AI pushed it below minimum confidence
                if sig.confidence >= profile.min_confidence:
                    gated_signals.append(sig)

            # Update signals list after gating
            signals = gated_signals

            # Now generate analysis text
            if signals:
                analyses = []
                for sig in signals[:3]:
                    analyses.append({"pair": sig.pair, "analysis": analyze_signal(sig)})
                ai_analysis = analyses
            else:
                market_data = {r["pair"]: {"price": r["price"], "change_pct": r["change_pct"]} for r in results}
                ai_analysis = analyze_no_signals(
                    pairs_scanned=[p.display for p in pairs],
                    timeframe=timeframe,
                    market_data=market_data,
                )
        except Exception as e:
            ai_analysis = f"AI unavailable: {e}"

    response = {
        "strategy": profile.name,
        "timeframe": timeframe,
        "pairs": results,
        "signal_count": len(signals),
        "ai_analysis": ai_analysis,
    }
    if ai_gates:
        response["ai_gates"] = ai_gates
    if risk_warnings:
        response["risk_warnings"] = risk_warnings

    return jsonify(response)


@app.route("/api/history")
def api_history():
    pair = request.args.get("pair")
    limit = request.args.get("limit", 20, type=int)

    pair_display = None
    if pair:
        pair_display = get_pair(pair.upper()).display

    entries = store.get_recent(limit=limit, pair=pair_display)
    return jsonify({"entries": entries})


@app.route("/api/history/stats")
def api_history_stats():
    return jsonify(store.get_stats())


@app.route("/api/outcome", methods=["POST"])
def api_outcome():
    body = request.get_json(force=True)
    signal_id = body.get("id", "")
    outcome = body.get("outcome", "")
    notes = body.get("notes")

    valid_outcomes = {"WIN_2R", "WIN_3R", "STOPPED_OUT", "EXPIRED", "BREAKEVEN"}
    if outcome not in valid_outcomes:
        return jsonify({"error": f"Invalid outcome. Must be one of: {', '.join(sorted(valid_outcomes))}"}), 400

    if store.update_outcome(signal_id, outcome, notes):
        return jsonify({"ok": True})
    return jsonify({"error": "Signal ID not found"}), 404


# ── Paper Trading API ──────────────────────────────────────

_paper_trader = None
_paper_thread = None


@app.route("/api/paper/status")
def api_paper_status():
    if not _paper_trader:
        return jsonify({
            "running": False,
            "strategy": None,
            "timeframe": None,
            "pairs": [],
            "open_trades": [],
            "stats": {"total": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "total_pips": 0.0, "avg_pips": 0.0},
        })
    return jsonify(_paper_trader.get_status())


@app.route("/api/paper/start", methods=["POST"])
def api_paper_start():
    import threading
    from trex.engine.paper_trader import PaperTrader
    global _paper_trader, _paper_thread

    if _paper_trader and _paper_trader.running:
        return jsonify({"error": "Paper trader already running"}), 400

    body = request.get_json(force=True) if request.data else {}
    strategy = body.get("strategy", "swing")
    timeframe = body.get("tf")
    pair_keys = body.get("pairs")

    _paper_trader = PaperTrader(
        strategy=strategy,
        pair_keys=pair_keys,
        timeframe=timeframe,
    )

    _paper_thread = threading.Thread(target=_paper_trader.run_loop, daemon=True)
    _paper_thread.start()

    return jsonify({"ok": True, "status": _paper_trader.get_status()})


@app.route("/api/paper/stop", methods=["POST"])
def api_paper_stop():
    global _paper_trader
    if not _paper_trader or not _paper_trader.running:
        return jsonify({"error": "Paper trader not running"}), 400

    _paper_trader.stop()
    return jsonify({"ok": True, "stats": _paper_trader._compute_stats()})


@app.route("/api/paper/trades")
def api_paper_trades():
    if not _paper_trader:
        return jsonify({"trades": []})
    limit = request.args.get("limit", 50, type=int)
    return jsonify({"trades": _paper_trader.get_closed_trades(limit=limit)})


@app.route("/api/paper/reset", methods=["POST"])
def api_paper_reset():
    global _paper_trader
    if _paper_trader and _paper_trader.running:
        return jsonify({"error": "Stop paper trader before resetting"}), 400
    if _paper_trader:
        _paper_trader.reset()
    _paper_trader = None
    return jsonify({"ok": True})


@app.route("/api/paper/learned")
def api_paper_learned():
    from trex.engine.strategy_learner import StrategyLearner
    learner = StrategyLearner()
    adj = learner.load()
    if not adj:
        return jsonify({"learned": False})
    return jsonify({"learned": True, **adj})


@app.route("/api/paper/learn", methods=["POST"])
def api_paper_learn():
    """Force a learning cycle from current signal history."""
    from trex.engine.strategy_learner import StrategyLearner
    learner = StrategyLearner()
    entries = store.get_all()
    result = learner.learn_and_save(entries)
    return jsonify(result)


@app.route("/api/paper/learned/reset", methods=["POST"])
def api_paper_learned_reset():
    from trex.engine.strategy_learner import StrategyLearner
    StrategyLearner().reset()
    return jsonify({"ok": True})


def run_web(host: str = "127.0.0.1", port: int = 5000):
    """Start the web dashboard."""
    print(f"\n  T-REX Web Dashboard")
    print(f"  http://{host}:{port}\n")
    app.run(host=host, port=port, debug=False)
