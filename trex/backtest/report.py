"""Backtest performance reporting."""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from trex.backtest.runner import BacktestResult


def print_report(result: BacktestResult):
    console = Console()

    # Summary panel
    summary = Table(show_header=False, box=None, padding=(0, 2))
    summary.add_column("Metric", style="bold cyan")
    summary.add_column("Value", style="white")

    summary.add_row("Pair", result.pair)
    summary.add_row("Total Trades", str(result.total_trades))
    summary.add_row("Wins / Losses", f"{result.wins} / {result.losses}")

    wr_color = "green" if result.win_rate >= 50 else "red"
    summary.add_row("Win Rate", f"[{wr_color}]{result.win_rate:.1f}%[/{wr_color}]")

    pip_color = "green" if result.total_pips > 0 else "red"
    summary.add_row("Total Pips", f"[{pip_color}]{result.total_pips:.1f}[/{pip_color}]")
    summary.add_row("Avg Win (pips)", f"[green]{result.avg_win_pips:.1f}[/green]")
    summary.add_row("Avg Loss (pips)", f"[red]{result.avg_loss_pips:.1f}[/red]")

    pf_color = "green" if result.profit_factor > 1.0 else "red"
    pf_str = f"{result.profit_factor:.2f}" if result.profit_factor != float("inf") else "INF"
    summary.add_row("Profit Factor", f"[{pf_color}]{pf_str}[/{pf_color}]")
    summary.add_row("Max Consec. Wins", f"[green]{result.max_consecutive_wins}[/green]")
    summary.add_row("Max Consec. Losses", f"[red]{result.max_consecutive_losses}[/red]")

    console.print(Panel(summary, title="[bold]T-REX Backtest Report[/bold]", border_style="cyan"))

    # Recent trades table
    if result.trades:
        trades_table = Table(title="Last 20 Trades", border_style="dim")
        trades_table.add_column("#", style="dim")
        trades_table.add_column("Direction")
        trades_table.add_column("Entry", justify="right")
        trades_table.add_column("Exit", justify="right")
        trades_table.add_column("Pips", justify="right")
        trades_table.add_column("Result")

        for i, t in enumerate(result.trades[-20:], 1):
            dir_style = "green" if t.direction.value == "BUY" else "red"
            pips_style = "green" if t.pnl_pips > 0 else "red"
            result_icon = "[green]WIN[/green]" if t.won else "[red]LOSS[/red]"

            trades_table.add_row(
                str(i),
                f"[{dir_style}]{t.direction.value}[/{dir_style}]",
                f"{t.entry_price:.5f}",
                f"{t.exit_price:.5f}",
                f"[{pips_style}]{t.pnl_pips:.1f}[/{pips_style}]",
                result_icon,
            )

        console.print(trades_table)
