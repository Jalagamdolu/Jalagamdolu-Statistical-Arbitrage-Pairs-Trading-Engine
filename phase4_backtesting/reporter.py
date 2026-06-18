"""
Phase 4 – Report Generator
Statistical Arbitrage Pairs Trading Engine

Produces a professional Markdown report and a CSV summary table containing:
  • Key performance metrics
  • Best / worst performing pair
  • Trade statistics
  • Key findings narrative
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import pandas as pd

from .config import BacktestConfig
from .metrics import compute_per_pair_metrics
from .models import CompletedTrade

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fmt(value: object, is_currency: bool = False, decimals: int = 2) -> str:
    """Pretty-format a metric value."""
    if isinstance(value, float):
        if is_currency:
            return f"₹{value:,.{decimals}f}"
        return f"{value:.{decimals}f}"
    return str(value)


def _key_findings(
    metrics: Dict[str, object],
    per_pair: pd.DataFrame,
    trades: List[CompletedTrade],
) -> List[str]:
    """Generate a bullet-point list of key findings."""
    findings: List[str] = []

    total_ret = metrics.get("Total Return (%)", 0)
    cagr      = metrics.get("CAGR (%)", 0)
    sharpe    = metrics.get("Sharpe Ratio", 0)
    max_dd    = metrics.get("Maximum Drawdown (%)", 0)
    win_rate  = metrics.get("Win Rate (%)", 0)
    n_trades  = metrics.get("Number of Trades", 0)
    pf        = metrics.get("Profit Factor", 0)

    # Overall performance
    direction = "positive" if float(total_ret) >= 0 else "negative"
    findings.append(
        f"The strategy generated a **{float(total_ret):+.2f}%** total return "
        f"({float(cagr):+.2f}% CAGR), indicating a {direction} edge over the "
        "backtest period."
    )

    # Risk-adjusted
    if float(sharpe) > 1.5:
        quality = "excellent"
    elif float(sharpe) > 0.8:
        quality = "good"
    elif float(sharpe) > 0:
        quality = "marginal"
    else:
        quality = "poor"
    findings.append(
        f"The Sharpe Ratio of **{float(sharpe):.2f}** reflects {quality} "
        "risk-adjusted returns."
    )

    # Drawdown
    findings.append(
        f"Maximum Drawdown reached **{float(max_dd):.2f}%**, which is the "
        "worst peak-to-trough decline during the period."
    )

    # Win rate and profit factor
    findings.append(
        f"Win Rate is **{float(win_rate):.1f}%** across {int(n_trades)} completed trades. "
        f"Profit Factor of **{float(pf):.2f}** means gross profits are "
        f"{float(pf):.2f}× gross losses."
    )

    # Best / worst pair
    if not per_pair.empty:
        best = per_pair.iloc[0]
        worst = per_pair.iloc[-1]
        findings.append(
            f"**Best pair**: {best['Pair']} with ₹{best['Total Net PnL (INR)']:,.2f} net PnL "
            f"({best['Win Rate (%)']:.1f}% win rate, {int(best['Trades'])} trades)."
        )
        findings.append(
            f"**Worst pair**: {worst['Pair']} with ₹{worst['Total Net PnL (INR)']:,.2f} net PnL "
            f"({worst['Win Rate (%)']:.1f}% win rate, {int(worst['Trades'])} trades)."
        )

    return findings


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_report(
    trades: List[CompletedTrade],
    metrics: Dict[str, object],
    portfolio_history: pd.DataFrame,
    chart_paths: Dict[str, Path],
    config: BacktestConfig,
) -> Dict[str, Path]:
    """
    Generate the full Markdown report and a CSV summary.

    Parameters
    ----------
    trades : list[CompletedTrade]
    metrics : dict
        Output of compute_metrics().
    portfolio_history : pd.DataFrame
        Output of PortfolioTracker.build_history().
    chart_paths : dict
        Mapping of chart name → absolute Path.
    config : BacktestConfig

    Returns
    -------
    dict with keys ``"markdown"`` and ``"csv"`` pointing to output paths.
    """
    per_pair = compute_per_pair_metrics(trades)
    findings = _key_findings(metrics, per_pair, trades)

    best_pair  = per_pair.iloc[0]["Pair"]  if not per_pair.empty else "N/A"
    worst_pair = per_pair.iloc[-1]["Pair"] if not per_pair.empty else "N/A"

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    start_cap  = _fmt(config.starting_capital, is_currency=True)

    # ── Build Markdown ───────────────────────────────────────────────────
    lines: List[str] = []

    lines += [
        "# Statistical Arbitrage Pairs Trading – Backtest Report",
        "",
        f"**Generated:** {timestamp}  ",
        f"**Starting Capital:** {start_cap}  ",
        f"**Transaction Costs:** {config.transaction_cost_pct*100:.2f}%  ",
        f"**Slippage:** {config.slippage_pct*100:.2f}%  ",
        f"**Risk-Free Rate:** {config.risk_free_rate*100:.2f}%  ",
        "",
        "---",
        "",
    ]

    # Performance Metrics Table
    lines += [
        "## Performance Metrics",
        "",
        "| Metric | Value |",
        "|--------|-------|",
    ]
    for k, v in metrics.items():
        is_cur = "INR" in str(k)
        lines.append(f"| {k} | {_fmt(v, is_currency=is_cur)} |")

    lines += ["", "---", ""]

    # Best / worst pair
    lines += [
        "## Pair Performance Summary",
        "",
        f"- 🏆 **Best Performing Pair:** {best_pair}",
        f"- 📉 **Worst Performing Pair:** {worst_pair}",
        "",
    ]

    if not per_pair.empty:
        lines += [
            "| Pair | Net PnL (INR) | Win Rate (%) | Trades |",
            "|------|--------------|-------------|--------|",
        ]
        for _, row in per_pair.iterrows():
            lines.append(
                f"| {row['Pair']} "
                f"| ₹{row['Total Net PnL (INR)']:,.2f} "
                f"| {row['Win Rate (%)']:.1f}% "
                f"| {int(row['Trades'])} |"
            )
        lines += [""]

    lines += ["---", ""]

    # Trade Statistics
    lines += [
        "## Trade Statistics",
        "",
        f"- **Total Trades:** {len(trades)}",
    ]
    if trades:
        winners  = [t for t in trades if t.net_pnl > 0]
        losers   = [t for t in trades if t.net_pnl <= 0]
        avg_win  = sum(t.net_pnl for t in winners) / len(winners)  if winners  else 0
        avg_loss = sum(t.net_pnl for t in losers)  / len(losers)   if losers   else 0
        lines += [
            f"- **Winning Trades:** {len(winners)}",
            f"- **Losing Trades:** {len(losers)}",
            f"- **Average Win:** ₹{avg_win:,.2f}",
            f"- **Average Loss:** ₹{avg_loss:,.2f}",
        ]
        longs  = [t for t in trades if t.direction == "Long"]
        shorts = [t for t in trades if t.direction == "Short"]
        lines += [
            f"- **Long Trades:** {len(longs)}",
            f"- **Short Trades:** {len(shorts)}",
        ]
    lines += ["", "---", ""]

    # Key Findings
    lines += [
        "## Key Findings",
        "",
    ]
    for finding in findings:
        lines.append(f"- {finding}")
    lines += ["", "---", ""]

    # Charts section
    lines += ["## Performance Charts", ""]
    for name, path in chart_paths.items():
        rel = path.relative_to(config.results_dir) if path.is_absolute() else path
        lines.append(f"![{name}]({rel})")
        lines.append("")

    lines += ["---", "", "*Report generated by Phase 4 – Statistical Arbitrage Backtesting Engine*"]

    md_content = "\n".join(lines)

    # ── Save Markdown ────────────────────────────────────────────────────
    md_path = config.report_md_path
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(md_content, encoding="utf-8")
    logger.info("Markdown report saved → %s", md_path)

    # ── Save CSV summary ─────────────────────────────────────────────────
    csv_rows = [{"Section": "Performance Metric", "Key": k, "Value": str(v)}
                for k, v in metrics.items()]
    if not per_pair.empty:
        for _, row in per_pair.iterrows():
            csv_rows.append({
                "Section": "Pair Performance",
                "Key": row["Pair"],
                "Value": f"Net PnL={row['Total Net PnL (INR)']:.2f}, "
                         f"WinRate={row['Win Rate (%)']:.1f}%, "
                         f"Trades={int(row['Trades'])}",
            })
    csv_rows.append({"Section": "Summary", "Key": "Best Pair",  "Value": best_pair})
    csv_rows.append({"Section": "Summary", "Key": "Worst Pair", "Value": worst_pair})

    csv_df  = pd.DataFrame(csv_rows)
    csv_path = config.report_csv_path
    csv_df.to_csv(csv_path, index=False)
    logger.info("CSV report saved → %s", csv_path)

    return {"markdown": md_path, "csv": csv_path}


def save_trade_log(trades: List[CompletedTrade], config: BacktestConfig) -> Path:
    """Persist the full trade log as a CSV file."""
    if not trades:
        logger.warning("No trades to save.")
        return config.trade_log_path

    df = pd.DataFrame([t.to_dict() for t in trades])
    path = config.trade_log_path
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    logger.info("Trade log saved → %s  (%d trades)", path, len(trades))
    return path
