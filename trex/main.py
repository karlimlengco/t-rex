"""T-Rex Forex Signal Engine - Entry Point."""

import argparse
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.profiles import PROFILES
from config.settings import PAIRS, TIMEFRAMES


STRATEGY_CHOICES = list(PROFILES.keys())


def main():
    parser = argparse.ArgumentParser(
        description="T-Rex Forex Signal Engine - High Probability Entry Signals",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m trex scan                               # Scan all pairs (swing mode)
  python -m trex scan --strategy scalp --tf 5m       # Scalp mode, 5m timeframe
  python -m trex scan --pair EURUSD --tf 4h          # Scan specific pair
  python -m trex scan --ai                           # Scan with AI analysis
  python -m trex analyze --pair EURUSD               # Deep AI analysis of a pair
  python -m trex dashboard                           # Live updating dashboard
  python -m trex dashboard --strategy scalp          # Live scalp dashboard
  python -m trex backtest --pair EURUSD              # Backtest EUR/USD (swing)
  python -m trex backtest --strategy scalp --tf 5m   # Backtest scalp strategy
  python -m trex web                                 # Launch web dashboard
  python -m trex web --port 8080                     # Custom port
  python -m trex paper                                # Run paper trading (swing)
  python -m trex paper --strategy scalp --tf 5m       # Paper trade with scalp
  python -m trex paper --pair EURUSD --reset           # Reset and start fresh
  python -m trex history                             # View signal journal
  python -m trex history --stats                     # View win/loss stats
  python -m trex outcome abc123 WIN_2R               # Record trade outcome
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Scan command
    scan_parser = subparsers.add_parser("scan", help="Scan for signals (one-shot)")
    scan_parser.add_argument("--pair", type=str, help=f"Currency pair ({', '.join(PAIRS.keys())})")
    scan_parser.add_argument("--tf", type=str, default=None, choices=TIMEFRAMES, help="Timeframe (default: profile default)")
    scan_parser.add_argument("--strategy", type=str, default="swing", choices=STRATEGY_CHOICES, help="Strategy profile")
    scan_parser.add_argument("--ai", action="store_true", help="Include AI analysis for each signal")

    # Analyze command (deep AI analysis)
    analyze_parser = subparsers.add_parser("analyze", help="Deep AI analysis of a currency pair")
    analyze_parser.add_argument("--pair", type=str, default="EURUSD", help="Currency pair to analyze")
    analyze_parser.add_argument("--tf", type=str, default="1h", choices=TIMEFRAMES, help="Timeframe")

    # Dashboard command
    dash_parser = subparsers.add_parser("dashboard", help="Live signal dashboard")
    dash_parser.add_argument("--pair", type=str, help="Currency pair (or comma-separated)")
    dash_parser.add_argument("--tf", type=str, default=None, choices=TIMEFRAMES, help="Timeframe (default: profile default)")
    dash_parser.add_argument("--strategy", type=str, default="swing", choices=STRATEGY_CHOICES, help="Strategy profile")
    dash_parser.add_argument("--ai", action="store_true", help="Include AI analysis in dashboard")

    # Backtest command
    bt_parser = subparsers.add_parser("backtest", help="Backtest signal strategy")
    bt_parser.add_argument("--pair", type=str, default="EURUSD", help="Currency pair to backtest")
    bt_parser.add_argument("--tf", type=str, default=None, choices=TIMEFRAMES, help="Timeframe (default: profile default)")
    bt_parser.add_argument("--strategy", type=str, default="swing", choices=STRATEGY_CHOICES, help="Strategy profile")

    # History command
    hist_parser = subparsers.add_parser("history", help="View signal history journal")
    hist_parser.add_argument("--pair", type=str, help="Filter by currency pair")
    hist_parser.add_argument("--limit", type=int, default=20, help="Number of signals to show")
    hist_parser.add_argument("--stats", action="store_true", help="Show summary stats only")

    # Outcome command — update a signal's outcome
    out_parser = subparsers.add_parser("outcome", help="Record outcome for a past signal")
    out_parser.add_argument("signal_id", type=str, help="Signal ID (shown in history)")
    out_parser.add_argument("result", type=str, choices=["WIN_2R", "WIN_3R", "STOPPED_OUT", "EXPIRED", "BREAKEVEN"], help="Trade outcome")
    out_parser.add_argument("--notes", type=str, help="Optional notes about the trade")

    # Web dashboard command
    web_parser = subparsers.add_parser("web", help="Launch web dashboard in browser")
    web_parser.add_argument("--host", type=str, default="127.0.0.1", help="Host to bind to")
    web_parser.add_argument("--port", type=int, default=5000, help="Port to listen on")

    # Paper trading command
    paper_parser = subparsers.add_parser("paper", help="Run autonomous paper trading")
    paper_parser.add_argument("--pair", type=str, help="Currency pair (or comma-separated)")
    paper_parser.add_argument("--tf", type=str, default=None, choices=TIMEFRAMES, help="Timeframe")
    paper_parser.add_argument("--strategy", type=str, default="swing", choices=STRATEGY_CHOICES, help="Strategy profile")
    paper_parser.add_argument("--reset", action="store_true", help="Clear all paper trades and start fresh")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    if args.command == "scan":
        from trex.ui.dashboard import run_scan_once

        pair_keys = [args.pair.upper()] if args.pair else None
        run_scan_once(pair_keys=pair_keys, timeframe=args.tf, with_ai=args.ai, strategy=args.strategy)

    elif args.command == "analyze":
        _run_deep_analysis(args)

    elif args.command == "dashboard":
        from trex.ui.dashboard import run_dashboard

        pair_keys = None
        if args.pair:
            pair_keys = [p.strip().upper() for p in args.pair.split(",")]
        run_dashboard(pair_keys=pair_keys, timeframe=args.tf, with_ai=args.ai, strategy=args.strategy)

    elif args.command == "backtest":
        from rich.console import Console

        from config.profiles import get_profile
        from trex.backtest.report import print_report
        from trex.backtest.runner import BacktestRunner
        from trex.data.fetcher import DataFetcher
        from trex.data.pairs import get_pair

        profile = get_profile(args.strategy)
        tf = args.tf or profile.default_timeframe

        console = Console()
        pair = get_pair(args.pair.upper())

        console.print(f"\n[bold cyan]T-REX Backtester[/bold cyan]")
        console.print(f"Strategy: {profile.display_name} | Pair: {pair.display} | TF: {tf}")
        console.print("[dim]Fetching historical data...[/dim]")

        fetcher = DataFetcher()
        df = fetcher.fetch(pair, tf)

        console.print(f"[dim]Got {len(df)} bars. Running backtest...[/dim]\n")

        runner = BacktestRunner(profile=profile)
        result = runner.run(pair_display=pair.display, df=df, pip_size=pair.pip_size)

        print_report(result)

    elif args.command == "web":
        from trex.web.app import run_web
        run_web(host=args.host, port=args.port)

    elif args.command == "paper":
        _run_paper(args)

    elif args.command == "history":
        _run_history(args)

    elif args.command == "outcome":
        _run_outcome(args)


def _run_paper(args):
    from rich.console import Console
    from rich.table import Table

    from trex.engine.paper_trader import PaperTrader

    console = Console()

    pair_keys = None
    if args.pair:
        pair_keys = [p.strip().upper() for p in args.pair.split(",")]

    trader = PaperTrader(
        strategy=args.strategy,
        pair_keys=pair_keys,
        timeframe=args.tf,
    )

    if args.reset:
        trader.reset()
        console.print("[yellow]Paper trades cleared.[/yellow]")

    console.print(f"\n[bold cyan]T-REX Paper Trader[/bold cyan]")
    console.print(f"Strategy: {trader.profile.display_name} | TF: {trader.timeframe}")
    console.print(f"Pairs: {', '.join(p.display for p in trader.pairs)}")
    interval = trader.profile.refresh_intervals.get(trader.timeframe, 60)
    console.print(f"Scan interval: {interval}s")

    if trader.open_trades:
        console.print(f"\n[yellow]Resuming with {len(trader.open_trades)} open trade(s)[/yellow]")
    if trader.closed_trades:
        stats = trader._compute_stats()
        console.print(
            f"History: {stats['total']} trades | "
            f"[green]{stats['wins']}W[/green] / [red]{stats['losses']}L[/red] | "
            f"Win rate: {stats['win_rate']:.0f}% | "
            f"P&L: {stats['total_pips']:+.1f} pips"
        )

    console.print(f"\n[dim]Running... Press Ctrl+C to stop.[/dim]\n")

    def on_cycle(result):
        now = result.get("timestamp", "")[:19].replace("T", " ")
        if "error" in result:
            console.print(f"[red]{now} Error: {result['error']}[/red]")
            return

        parts = [f"[dim]{now}[/dim]"]
        parts.append(f"Signals: {result['signals_found']}")

        if result["new_trades"]:
            for pair in result["new_trades"]:
                t = trader.open_trades.get(pair)
                if t:
                    dir_style = "green" if t.direction == "BUY" else "red"
                    console.print(
                        f"  [bold {dir_style}]OPEN {t.direction}[/bold {dir_style}] "
                        f"{t.pair} @ {t.entry_price:.5f} "
                        f"(conf: {t.confidence:.0f}%, SL: {t.stop_loss:.5f}, TP: {t.take_profit_2r:.5f})"
                    )

        # Show any trades closed this cycle
        recent_closed = [
            t for t in trader.closed_trades[-5:]
            if t.closed_at and t.closed_at >= result["timestamp"][:10]
        ]
        for t in recent_closed:
            if t.outcome == "STOPPED_OUT":
                console.print(
                    f"  [bold red]CLOSED {t.pair} → STOPPED_OUT[/bold red] "
                    f"{t.pnl_pips:+.1f} pips"
                )
            else:
                console.print(
                    f"  [bold green]CLOSED {t.pair} → {t.outcome}[/bold green] "
                    f"{t.pnl_pips:+.1f} pips"
                )

        parts.append(f"Open: {result['open_count']}")
        stats = trader._compute_stats()
        if stats["total"] > 0:
            parts.append(f"Record: {stats['wins']}W/{stats['losses']}L ({stats['win_rate']:.0f}%)")
            parts.append(f"P&L: {stats['total_pips']:+.1f} pips")

        console.print(" | ".join(parts))

    try:
        trader.run_loop(on_cycle=on_cycle)
    except KeyboardInterrupt:
        trader.stop()
        console.print(f"\n[yellow]Paper trader stopped.[/yellow]")
        stats = trader._compute_stats()
        if stats["total"] > 0:
            console.print(
                f"Final: {stats['total']} trades | "
                f"[green]{stats['wins']}W[/green] / [red]{stats['losses']}L[/red] | "
                f"Win rate: {stats['win_rate']:.0f}% | "
                f"P&L: {stats['total_pips']:+.1f} pips\n"
            )


def _run_history(args):
    from rich.console import Console
    from rich.table import Table

    from trex.data.signal_store import SignalStore

    console = Console()
    store = SignalStore()

    if args.stats:
        stats = store.get_stats()
        console.print(f"\n[bold cyan]T-REX Signal History Stats[/bold cyan]")
        if stats["total"] == 0:
            console.print("[yellow]No completed signals yet. Use 'trex outcome <id> <result>' to record outcomes.[/yellow]")
        else:
            console.print(f"  Completed: {stats['total']}  |  Wins: [green]{stats['wins']}[/green]  |  Losses: [red]{stats['losses']}[/red]  |  Win Rate: {stats['win_rate']:.0f}%")
        console.print(f"  Pending:   {stats['pending']}\n")
        return

    pair_filter = None
    if args.pair:
        from trex.data.pairs import get_pair
        pair_filter = get_pair(args.pair.upper()).display

    entries = store.get_recent(limit=args.limit, pair=pair_filter)

    if not entries:
        console.print("\n[yellow]No signals in history yet. Run a scan to start recording.[/yellow]\n")
        return

    console.print(f"\n[bold cyan]T-REX Signal History[/bold cyan]")
    console.print(f"Showing {len(entries)} most recent signals\n")

    table = Table(border_style="cyan", show_lines=True)
    table.add_column("ID", style="dim", width=8)
    table.add_column("Pair", style="bold", width=9)
    table.add_column("Dir", width=4, justify="center")
    table.add_column("Conf", width=5, justify="center")
    table.add_column("Entry", justify="right", width=10)
    table.add_column("SL", justify="right", width=10)
    table.add_column("Outcome", width=12, justify="center")
    table.add_column("Time", style="dim", width=19)

    for e in entries:
        dir_style = "green" if e["direction"] == "BUY" else "red"
        dir_text = f"[{dir_style}]{e['direction']}[/{dir_style}]"

        outcome = e.get("outcome") or "PENDING"
        if outcome in ("WIN_2R", "WIN_3R", "BREAKEVEN"):
            out_text = f"[bold green]{outcome}[/bold green]"
        elif outcome == "STOPPED_OUT":
            out_text = f"[bold red]{outcome}[/bold red]"
        elif outcome == "EXPIRED":
            out_text = f"[yellow]{outcome}[/yellow]"
        else:
            out_text = f"[dim]{outcome}[/dim]"

        ts = e.get("timestamp", "")[:19].replace("T", " ")

        table.add_row(
            e["id"],
            e["pair"],
            dir_text,
            f"{e['confidence']:.0f}%",
            f"{e['entry_price']:.5f}",
            f"{e['stop_loss']:.5f}",
            out_text,
            ts,
        )

    console.print(table)
    console.print("\n[dim]Update outcomes: python -m trex outcome <ID> WIN_2R|WIN_3R|STOPPED_OUT|EXPIRED|BREAKEVEN[/dim]\n")


def _run_outcome(args):
    from rich.console import Console

    from trex.data.signal_store import SignalStore

    console = Console()
    store = SignalStore()

    if store.update_outcome(args.signal_id, args.result, args.notes):
        console.print(f"[green]Updated signal {args.signal_id} → {args.result}[/green]")
    else:
        console.print(f"[red]Signal ID '{args.signal_id}' not found.[/red]")


def _run_deep_analysis(args):
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.panel import Panel

    from trex.ai.analyst import deep_analysis
    from trex.data.fetcher import DataFetcher
    from trex.data.pairs import get_pair
    from trex.indicators import bollinger, candlestick, ema, macd, news, rsi, support_resistance, volume

    console = Console()
    pair = get_pair(args.pair.upper())

    console.print(f"\n[bold cyan]T-REX AI Deep Analysis[/bold cyan]")
    console.print(f"Pair: {pair.display} | TF: {args.tf}")
    console.print("[dim]Fetching data and running AI analysis...[/dim]\n")

    fetcher = DataFetcher()
    df = fetcher.fetch(pair, args.tf)

    if len(df) < 200:
        console.print("[red]Insufficient data for analysis.[/red]")
        return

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

    sr_result = next(ind for ind in indicators if ind.name == "support_resistance")
    ema_long_result = next(ind for ind in indicators if ind.name == "ema_long")

    recent_closes = df["Close"].tail(5).tolist()
    sr_levels = sr_result.value.get("levels", [])
    atr = sr_result.value.get("atr", 0)
    ema_200 = ema_long_result.value.get("slow_ema")

    try:
        analysis = deep_analysis(
            pair_display=pair.display,
            timeframe=args.tf,
            current_price=df["Close"].iloc[-1],
            indicators=indicators,
            recent_closes=recent_closes,
            atr=atr,
            sr_levels=sr_levels,
            ema_200_value=ema_200,
        )
    except ConnectionError as e:
        console.print(f"[red]{e}[/red]")
        return
    except Exception as e:
        console.print(f"[red]AI analysis error: {e}[/red]")
        return

    console.print(Panel(
        Markdown(analysis),
        title=f"[bold cyan]AI Analysis: {pair.display} ({args.tf})[/bold cyan]",
        border_style="cyan",
        padding=(1, 2),
    ))


if __name__ == "__main__":
    main()
