"""Terminal dashboard using Rich."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from config.profiles import DEFAULT_PROFILE, StrategyProfile
from trex.data.fetcher import DataFetcher
from trex.data.pairs import PairInfo, get_all_pairs, get_pair
from trex.data.signal_store import SignalStore
from trex.engine.signal import Direction, IndicatorResult, Signal
from trex.engine.signal_scorer import SignalScorer
from trex.indicators.calc import calculate_all


@dataclass
class PairScanResult:
    """Scan result for a single pair — includes indicator data regardless of signal."""
    pair: PairInfo
    price: float = 0.0
    change_pct: float = 0.0
    indicators: list[IndicatorResult] = field(default_factory=list)
    signal: Signal | None = None
    buy_count: int = 0
    sell_count: int = 0
    neutral_count: int = 0
    buy_weight: float = 0.0
    sell_weight: float = 0.0
    bid: float = 0.0
    ask: float = 0.0
    price_time: str = ""
    data_source: str = ""
    filter_blocked: bool = False
    filter_reasons: list[str] = field(default_factory=list)


def _run_scan(
    fetcher: DataFetcher, pairs: list[PairInfo], timeframe: str, scorer: SignalScorer,
    signal_store: SignalStore | None = None,
    profile: StrategyProfile | None = None,
) -> tuple[list[Signal], list[PairScanResult], dict[str, dict]]:
    """Run scan and return signals + per-pair scan data + market data."""
    p = profile or DEFAULT_PROFILE
    signals = []
    scan_results = []
    market_data = {}
    data = fetcher.fetch_multi(pairs, timeframe)

    # Fetch bid/ask quotes for all pairs
    quotes = fetcher.fetch_quotes_multi(pairs)

    # Scalp mode needs fewer bars
    min_bars = 50 if p.name == "scalp" else 200

    for pair in pairs:
        result = PairScanResult(pair=pair)

        # Set bid/ask from quotes
        quote = quotes.get(pair.key, {})
        result.bid = quote.get("bid", 0.0)
        result.ask = quote.get("ask", 0.0)

        result.data_source = fetcher.source_for(pair.key)

        if pair.key not in data:
            scan_results.append(result)
            continue

        df = data[pair.key]
        if len(df) < 2:
            scan_results.append(result)
            continue

        curr_price = df["Close"].iloc[-1]
        prev_price = df["Close"].iloc[-2]
        change_pct = ((curr_price - prev_price) / prev_price) * 100
        result.price = curr_price
        result.change_pct = change_pct
        try:
            result.price_time = str(df.index[-1])[:19]
        except Exception:
            pass
        market_data[pair.display] = {"price": curr_price, "change_pct": change_pct}

        if len(df) < min_bars:
            scan_results.append(result)
            continue

        try:
            indicators = calculate_all(df, p)
        except Exception:
            scan_results.append(result)
            continue

        result.indicators = indicators

        # Count buy/sell/neutral and compute weighted scores
        for ind in indicators:
            weight = p.indicator_weights.get(ind.name, 0.0)
            if ind.signal == Direction.BUY:
                result.buy_count += 1
                result.buy_weight += weight * ind.strength
            elif ind.signal == Direction.SELL:
                result.sell_count += 1
                result.sell_weight += weight * ind.strength
            else:
                result.neutral_count += 1

        sr_result = next(ind for ind in indicators if ind.name == "support_resistance")
        atr_val = sr_result.value.get("atr", 0)
        if not atr_val:
            scan_results.append(result)
            continue

        signal = scorer.score(
            pair_display=pair.display,
            timeframe=timeframe,
            indicators=indicators,
            current_price=curr_price,
            atr=atr_val,
            support=sr_result.value.get("support"),
            resistance=sr_result.value.get("resistance"),
            pip_size=pair.pip_size,
        )

        # Capture filter status independent of scoring (so we report blocks
        # even when the signal would also have failed confidence/cooldown).
        if p.market_filters_enabled:
            fs = scorer.check_filters(pair.display)
            if fs.block:
                result.filter_blocked = True
                result.filter_reasons = list(fs.reasons)

        if signal:
            result.signal = signal
            signals.append(signal)
            if signal_store:
                signal_store.save_signal(signal)

        scan_results.append(result)

    return sorted(signals, key=lambda s: s.confidence, reverse=True), scan_results, market_data


def _build_signals_table(signals: list[Signal], profile: StrategyProfile | None = None) -> Table:
    p = profile or DEFAULT_PROFILE
    rr1, rr2 = p.rr_ratios

    table = Table(title=None, border_style="cyan", show_lines=True)
    table.add_column("Pair", style="bold white", width=10)
    table.add_column("Signal", width=6, justify="center")
    table.add_column("Confidence", width=10, justify="center")
    table.add_column("Entry", justify="right", width=10)
    table.add_column("Stop Loss", justify="right", width=10)
    table.add_column(f"TP (1:{rr1:g})", justify="right", width=10)
    table.add_column(f"TP (1:{rr2:g})", justify="right", width=10)

    if not signals:
        table.add_row(
            "[dim]No signals above threshold[/dim]", "", "", "", "", "", ""
        )
        return table

    for sig in signals:
        dir_style = "bold green" if sig.direction == Direction.BUY else "bold red"
        dir_text = f"[{dir_style}]{sig.direction_str}[/{dir_style}]"

        if sig.confidence >= 75:
            conf_style = "bold green"
        elif sig.confidence >= 65:
            conf_style = "yellow"
        else:
            conf_style = "dim yellow"

        conf_text = f"[{conf_style}]{sig.confidence:.0f}%[/{conf_style}]"
        decimals = 3 if "JPY" in sig.pair else 5

        table.add_row(
            sig.pair,
            dir_text,
            conf_text,
            f"{sig.entry_price:.{decimals}f}",
            f"[red]{sig.stop_loss:.{decimals}f}[/red]",
            f"[green]{sig.take_profit_2r:.{decimals}f}[/green]",
            f"[green]{sig.take_profit_3r:.{decimals}f}[/green]",
        )

    return table


def _format_price(value: float, pair_display: str) -> str:
    """Format a price value based on pair type."""
    if value == 0:
        return "[dim]--[/dim]"
    if "JPY" in pair_display:
        return f"{value:.3f}"
    if "BTC" in pair_display:
        return f"{value:.2f}"
    return f"{value:.5f}"


def _build_market_overview_table(scan_results: list[PairScanResult]) -> Table:
    """Show buy/sell indicator data + bid/ask for ALL pairs."""
    table = Table(title=None, border_style="blue", show_lines=True)
    table.add_column("Pair", style="bold white", width=9)
    table.add_column("Bid", justify="right", width=11, style="cyan")
    table.add_column("Ask", justify="right", width=11, style="cyan")
    table.add_column("Spread", justify="right", width=6, style="dim")
    table.add_column("Price", justify="right", width=11)
    table.add_column("Time", width=8, style="dim")
    table.add_column("Src", width=3, style="dim")
    table.add_column("Chg%", justify="right", width=7)
    table.add_column("Bias", width=7, justify="center")
    table.add_column("B/S", justify="center", width=5)
    table.add_column("Indicators", style="white")

    for r in scan_results:
        if r.price == 0 and r.bid == 0:
            table.add_row(r.pair.display, "[dim]--[/dim]", "[dim]--[/dim]", "", "[dim]no data[/dim]", "", "", "", "", "", "")
            continue

        # Bid/Ask
        bid_str = _format_price(r.bid, r.pair.display)
        ask_str = _format_price(r.ask, r.pair.display)

        # Spread in pips
        if r.bid > 0 and r.ask > 0:
            spread_pips = (r.ask - r.bid) / r.pair.pip_size
            spread_str = f"{spread_pips:.1f}"
        else:
            spread_str = "[dim]--[/dim]"

        # Price
        price_str = _format_price(r.price, r.pair.display)

        # Change %
        chg_color = "green" if r.change_pct >= 0 else "red"
        chg_str = f"[{chg_color}]{r.change_pct:+.2f}%[/{chg_color}]" if r.price > 0 else ""

        # Price time and source
        time_str = r.price_time[11:19] if len(r.price_time) >= 19 else r.price_time[:10] if r.price_time else "--"
        src_map = {"twelvedata": "TD", "yahoo": "YF"}
        src_str = src_map.get(r.data_source, "TD")

        if not r.indicators:
            table.add_row(r.pair.display, bid_str, ask_str, spread_str, price_str, time_str, src_str, chg_str, "[dim]--[/dim]", "", "[dim]insufficient data[/dim]")
            continue

        # Determine bias
        if r.buy_weight > r.sell_weight and r.buy_count > r.sell_count:
            bias = "[bold green]BUY[/bold green]"
        elif r.sell_weight > r.buy_weight and r.sell_count > r.buy_count:
            bias = "[bold red]SELL[/bold red]"
        elif r.buy_weight > r.sell_weight:
            bias = "[green]BUY[/green]"
        elif r.sell_weight > r.buy_weight:
            bias = "[red]SELL[/red]"
        else:
            bias = "[dim]NEUT[/dim]"

        # Buy/Sell count
        bs_str = f"[green]{r.buy_count}[/green]/[red]{r.sell_count}[/red]"

        # Indicator mini breakdown
        parts = []
        for ind in r.indicators:
            if ind.value.get("available") is False:
                continue
            if ind.signal == Direction.BUY:
                parts.append(f"[green]{ind.name[:3]}[/green]")
            elif ind.signal == Direction.SELL:
                parts.append(f"[red]{ind.name[:3]}[/red]")
            else:
                parts.append(f"[dim]{ind.name[:3]}[/dim]")

        indicator_text = " ".join(parts)
        if r.filter_blocked:
            indicator_text = f"[bold yellow]⏸ BLOCKED[/bold yellow] [dim]{indicator_text}[/dim]"

        table.add_row(
            r.pair.display,
            bid_str,
            ask_str,
            spread_str,
            price_str,
            time_str,
            src_str,
            chg_str,
            bias,
            bs_str,
            indicator_text,
        )

    return table


def _build_indicator_table(signals: list[Signal]) -> Table:
    table = Table(title=None, border_style="dim", show_lines=False)
    table.add_column("Pair", style="bold", width=10)
    table.add_column("Indicator Breakdown", style="white")

    for sig in signals:
        parts = []
        for ind in sig.indicator_details:
            if ind.signal == Direction.BUY:
                color = "green"
                arrow = "▲"
            elif ind.signal == Direction.SELL:
                color = "red"
                arrow = "▼"
            else:
                color = "dim"
                arrow = "—"

            if ind.value.get("available") is False:
                parts.append(f"[dim]{ind.name}(n/a)[/dim]")
            else:
                parts.append(f"[{color}]{ind.name}({arrow}{ind.strength:.1f})[/{color}]")

        table.add_row(sig.pair, "  ".join(parts))

    return table


def _apply_ai_gate(signals: list[Signal], profile: StrategyProfile) -> tuple[list[Signal], list[dict]]:
    """Run bull/bear debate on signals. Returns (gated_signals, gate_results)."""
    try:
        from trex.ai.debate import debate_signal
    except Exception:
        return signals, []

    gate_results = []
    gated = []
    for sig in signals[:3]:
        try:
            gate = debate_signal(sig)
            gate_results.append({"pair": sig.pair, **gate})
            if gate["adjustment"] != 0:
                sig.confidence = round(max(0, sig.confidence + gate["adjustment"]), 1)
            if sig.confidence >= profile.min_confidence:
                gated.append(sig)
        except Exception:
            gated.append(sig)

    # Keep signals that weren't gated (beyond top 3)
    gated.extend(signals[3:])
    return gated, gate_results


def _get_ai_analysis(signals: list[Signal], market_data: dict, pairs: list[str], timeframe: str) -> str:
    """Get AI analysis — returns empty string if not available."""
    try:
        if signals:
            from trex.ai.analyst import analyze_signal
            analyses = []
            for sig in signals[:3]:
                analysis = analyze_signal(sig)
                analyses.append(f"### {sig.pair}\n{analysis}")
            return "\n\n---\n\n".join(analyses)
        else:
            from trex.ai.analyst import analyze_no_signals
            return analyze_no_signals(
                pairs_scanned=pairs,
                timeframe=timeframe,
                market_data=market_data,
            )
    except ConnectionError as e:
        return f"_{e}_"
    except Exception as e:
        return f"_AI analysis error: {e}_"


def run_dashboard(
    pair_keys: list[str] | None = None,
    timeframe: str | None = None,
    with_ai: bool = False,
    strategy: str = "swing",
):
    from config.profiles import get_profile
    profile = get_profile(strategy)
    tf = timeframe or profile.default_timeframe

    console = Console()
    fetcher = DataFetcher()
    scorer = SignalScorer(profile=profile)
    store = SignalStore()
    refresh = profile.refresh_intervals.get(tf, 60)

    if pair_keys:
        pairs = [get_pair(k) for k in pair_keys]
    else:
        pairs = get_all_pairs()

    pair_names = ", ".join(p.display for p in pairs)
    ai_label = " | [bold magenta]AI: ON[/bold magenta]" if with_ai else ""
    strategy_label = f" | [bold yellow]{profile.display_name}[/bold yellow]"

    console.print(f"\n[bold cyan]T-REX Forex Signal Engine[/bold cyan]")
    console.print(f"Scanning {len(pairs)} pairs on {tf} | Refresh: {refresh}s | Strategy: {profile.display_name}{' | AI: ON' if with_ai else ''}\n")

    try:
        with Live(console=console, refresh_per_second=1) as live:
            while True:
                fetcher.clear_cache()
                signals, scan_results, market_data = _run_scan(fetcher, pairs, tf, scorer, store, profile)

                # AI debate gate
                gate_info = ""
                if with_ai and signals:
                    signals, gates = _apply_ai_gate(signals, profile)
                    for g in gates:
                        if g["adjustment"] != 0:
                            winner = g.get("winner", "")
                            gate_info += f"\n[yellow]AI debate {g['pair']}: {g['adjustment']:+d}% — {winner} wins ({g['reason']})[/yellow]"

                # Risk guard
                risk_info = ""
                if signals:
                    from trex.engine.risk_guard import run_risk_checks
                    for w in run_risk_checks(signals):
                        risk_info += f"\n[bold red]RISK: {w['message']}[/bold red]"

                # Filter banner
                filter_info = ""
                seen_filter_lines: set[str] = set()
                for r in scan_results:
                    if not r.filter_blocked:
                        continue
                    for reason in r.filter_reasons:
                        line = f"[bold yellow]⏸ {r.pair.display}: {reason}[/bold yellow]"
                        if line in seen_filter_lines:
                            continue
                        seen_filter_lines.add(line)
                        filter_info += f"\n{line}"

                now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

                layout = Layout()

                panels = [
                    Layout(
                        Panel(
                            f"[bold]Pairs:[/bold] {pair_names} | [bold]TF:[/bold] {tf} | [bold]Updated:[/bold] {now}{strategy_label}{ai_label}{gate_info}{risk_info}{filter_info}",
                            title="[bold cyan]T-REX FOREX SIGNALS[/bold cyan]",
                            border_style="cyan",
                        ),
                        name="header",
                        size=3 + gate_info.count("\n") + risk_info.count("\n") + filter_info.count("\n"),
                    ),
                    Layout(
                        Panel(_build_market_overview_table(scan_results), title="Market Overview (All Pairs)", border_style="blue"),
                        name="overview",
                    ),
                    Layout(
                        Panel(_build_signals_table(signals, profile), title="Active Signals", border_style="green"),
                        name="signals",
                    ),
                ]

                if signals:
                    panels.append(
                        Layout(
                            Panel(_build_indicator_table(signals), title="Signal Detail", border_style="dim"),
                            name="indicators",
                            size=len(signals) + 3,
                        ),
                    )

                if with_ai:
                    pair_displays = [p.display for p in pairs]
                    ai_text = _get_ai_analysis(signals, market_data, pair_displays, tf)
                    panels.append(
                        Layout(
                            Panel(
                                Markdown(ai_text),
                                title="[bold magenta]AI Analysis[/bold magenta]",
                                border_style="magenta",
                                padding=(1, 2),
                            ),
                            name="ai",
                        )
                    )

                layout.split_column(*panels)
                live.update(layout)
                time.sleep(refresh)

    except KeyboardInterrupt:
        console.print("\n[yellow]Dashboard stopped.[/yellow]")


def run_scan_once(
    pair_keys: list[str] | None = None,
    timeframe: str | None = None,
    with_ai: bool = False,
    strategy: str = "swing",
):
    """Single scan without live dashboard."""
    from config.profiles import get_profile
    profile = get_profile(strategy)
    tf = timeframe or profile.default_timeframe

    console = Console()
    fetcher = DataFetcher()
    scorer = SignalScorer(profile=profile)
    store = SignalStore()

    if pair_keys:
        pairs = [get_pair(k) for k in pair_keys]
    else:
        pairs = get_all_pairs()

    console.print(f"\n[bold cyan]T-REX Forex Signal Scanner[/bold cyan]")
    ai_label = " | [bold magenta]AI: ON[/bold magenta]" if with_ai else ""
    console.print(f"Strategy: {profile.display_name} | Scanning {len(pairs)} pairs on {tf}...{ai_label}\n")

    signals, scan_results, market_data = _run_scan(fetcher, pairs, tf, scorer, store, profile)

    # AI debate gate
    if with_ai and signals:
        signals, gates = _apply_ai_gate(signals, profile)
        for g in gates:
            winner = g.get("winner", "")
            winner_icon = {"bull": "[green]Bull wins[/green]", "bear": "[red]Bear wins[/red]"}.get(winner, "[dim]Draw[/dim]")
            if g["adjustment"] != 0:
                console.print(f"[yellow]AI debate {g['pair']}: {g['adjustment']:+d}% — {winner_icon} — {g['reason']}[/yellow]")
        if gates:
            console.print()

    # Risk guard
    if signals:
        from trex.engine.risk_guard import run_risk_checks
        risk_warnings = run_risk_checks(signals)
        for w in risk_warnings:
            console.print(f"[bold red]RISK:[/bold red] {w['message']}")
        if risk_warnings:
            console.print()

    # Filter banner (sessions / news)
    blocked_pairs = [r for r in scan_results if r.filter_blocked]
    if blocked_pairs:
        seen_reasons: set[str] = set()
        for r in blocked_pairs:
            for reason in r.filter_reasons:
                key = f"{r.pair.display}|{reason}"
                if key in seen_reasons:
                    continue
                seen_reasons.add(key)
                console.print(f"[bold yellow]⏸ {r.pair.display}:[/bold yellow] {reason}")
        console.print()

    # Always show market overview with buy/sell data for all pairs
    console.print(_build_market_overview_table(scan_results))
    console.print()

    if signals:
        console.print(_build_signals_table(signals, profile))
        console.print()
        console.print(_build_indicator_table(signals))
    else:
        console.print("[yellow]No signals above confidence threshold.[/yellow]")

    if with_ai:
        console.print()
        pair_displays = [p.display for p in pairs]
        ai_text = _get_ai_analysis(signals, market_data, pair_displays, tf)
        console.print(Panel(
            Markdown(ai_text),
            title="[bold magenta]AI Analysis[/bold magenta]",
            border_style="magenta",
            padding=(1, 2),
        ))

    return signals
