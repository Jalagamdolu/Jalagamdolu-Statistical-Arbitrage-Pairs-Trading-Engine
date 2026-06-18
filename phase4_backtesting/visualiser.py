"""
Phase 4 – Visualisation
Statistical Arbitrage Pairs Trading Engine

Generates and saves all performance charts to ``results/phase4/charts/``.

Charts
------
1. equity_curve.png         – Portfolio value over time
2. drawdown_curve.png       – Rolling drawdown from peak
3. daily_returns_dist.png   – Histogram of daily returns
4. cumulative_return.png    – Cumulative return curve
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib
matplotlib.use("Agg")  # non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

from .config import BacktestConfig
from .models import CompletedTrade

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Dark-theme styling (consistent with Phase 2)
# ---------------------------------------------------------------------------
plt.rcParams.update(
    {
        "figure.facecolor": "#0d1117",
        "axes.facecolor": "#161b22",
        "axes.edgecolor": "#30363d",
        "axes.labelcolor": "#c9d1d9",
        "axes.titlecolor": "#f0f6fc",
        "xtick.color": "#8b949e",
        "ytick.color": "#8b949e",
        "text.color": "#c9d1d9",
        "grid.color": "#21262d",
        "grid.linestyle": "--",
        "grid.linewidth": 0.5,
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "figure.titlesize": 15,
        "figure.titleweight": "bold",
    }
)

_BLUE   = "#58a6ff"
_GREEN  = "#3fb950"
_RED    = "#f85149"
_YELLOW = "#d29922"
_WHITE  = "#c9d1d9"


def _save(fig: plt.Figure, path: Path) -> Path:
    """Save *fig* to *path* and close it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    logger.info("  📊 Chart saved → %s", path)
    return path


def plot_equity_curve(
    portfolio_history: pd.DataFrame,
    config: BacktestConfig,
    trades: Optional[List[CompletedTrade]] = None,
) -> Path:
    """
    Line chart of portfolio value over time with trade markers.
    """
    fig, ax = plt.subplots(figsize=(14, 6))
    fig.patch.set_facecolor("#0d1117")

    pv = portfolio_history["Portfolio Value"]
    ax.plot(pv.index, pv.values, color=_BLUE, linewidth=1.6, label="Portfolio Value")

    # Fill above/below starting capital
    start = config.starting_capital
    ax.fill_between(
        pv.index, pv.values, start,
        where=(pv.values >= start), color=_GREEN, alpha=0.15, label="Profit zone",
    )
    ax.fill_between(
        pv.index, pv.values, start,
        where=(pv.values < start), color=_RED, alpha=0.15, label="Loss zone",
    )
    ax.axhline(start, color=_WHITE, linewidth=0.8, linestyle="--", label="Starting Capital")

    # Trade markers
    if trades:
        for t in trades:
            y = pv.get(pd.Timestamp(t.exit_date), None)
            if y is not None:
                color = _GREEN if t.net_pnl > 0 else _RED
                ax.scatter(pd.Timestamp(t.exit_date), y, color=color, s=25, zorder=5, alpha=0.8)

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"₹{x:,.0f}"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    plt.xticks(rotation=30, ha="right")
    ax.set_title("Equity Curve – Portfolio Value Over Time", pad=12)
    ax.set_xlabel("Date")
    ax.set_ylabel("Portfolio Value (INR)")
    ax.legend(loc="upper left", framealpha=0.2, fontsize=9)
    ax.grid(True)

    fig.tight_layout()
    return _save(fig, config.charts_dir / "equity_curve.png")


def plot_drawdown_curve(
    portfolio_history: pd.DataFrame,
    config: BacktestConfig,
) -> Path:
    """
    Area chart showing rolling drawdown from the running peak.
    """
    fig, ax = plt.subplots(figsize=(14, 5))
    fig.patch.set_facecolor("#0d1117")

    pv = portfolio_history["Portfolio Value"]
    rolling_max = pv.cummax()
    drawdown = (pv - rolling_max) / rolling_max * 100

    ax.fill_between(drawdown.index, drawdown.values, 0, color=_RED, alpha=0.45, label="Drawdown")
    ax.plot(drawdown.index, drawdown.values, color=_RED, linewidth=0.8)

    max_dd = drawdown.min()
    max_dd_date = drawdown.idxmin()
    ax.scatter(max_dd_date, max_dd, color=_YELLOW, s=60, zorder=5,
               label=f"Max DD: {max_dd:.2f}%")

    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.1f%%"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    plt.xticks(rotation=30, ha="right")
    ax.set_title("Drawdown Curve – Decline from Peak Portfolio Value", pad=12)
    ax.set_xlabel("Date")
    ax.set_ylabel("Drawdown (%)")
    ax.legend(loc="lower left", framealpha=0.2, fontsize=9)
    ax.grid(True)

    fig.tight_layout()
    return _save(fig, config.charts_dir / "drawdown_curve.png")


def plot_daily_returns_distribution(
    portfolio_history: pd.DataFrame,
    config: BacktestConfig,
) -> Path:
    """
    Histogram of daily returns with a normal distribution overlay.
    """
    fig, ax = plt.subplots(figsize=(12, 5))
    fig.patch.set_facecolor("#0d1117")

    daily_ret = portfolio_history["Daily Return (%)"].dropna()
    daily_ret = daily_ret.replace([np.inf, -np.inf], np.nan).dropna()

    n_bins = min(60, max(20, len(daily_ret) // 5))
    ax.hist(daily_ret, bins=n_bins, color=_BLUE, alpha=0.70,
            edgecolor="#21262d", label="Daily Returns")

    # Normal distribution overlay
    mu, sigma = daily_ret.mean(), daily_ret.std()
    x = np.linspace(daily_ret.min(), daily_ret.max(), 300)
    from scipy.stats import norm
    pdf = norm.pdf(x, mu, sigma)
    pdf_scaled = pdf * len(daily_ret) * (daily_ret.max() - daily_ret.min()) / n_bins
    ax.plot(x, pdf_scaled, color=_YELLOW, linewidth=1.5, label=f"Normal fit μ={mu:.3f}% σ={sigma:.3f}%")

    ax.axvline(0, color=_WHITE, linewidth=0.8, linestyle="--")
    ax.axvline(mu, color=_GREEN, linewidth=1.2, linestyle=":", label=f"Mean: {mu:.3f}%")

    ax.set_title("Daily Returns Distribution", pad=12)
    ax.set_xlabel("Daily Return (%)")
    ax.set_ylabel("Frequency")
    ax.legend(loc="upper right", framealpha=0.2, fontsize=9)
    ax.grid(True)

    fig.tight_layout()
    return _save(fig, config.charts_dir / "daily_returns_dist.png")


def plot_cumulative_return(
    portfolio_history: pd.DataFrame,
    config: BacktestConfig,
) -> Path:
    """
    Cumulative return curve (in %) from inception to end date.
    """
    fig, ax = plt.subplots(figsize=(14, 5))
    fig.patch.set_facecolor("#0d1117")

    cum_ret = portfolio_history["Cumulative Return (%)"]

    ax.plot(cum_ret.index, cum_ret.values, color=_GREEN, linewidth=1.6,
            label="Cumulative Return")
    ax.fill_between(cum_ret.index, cum_ret.values, 0,
                    where=(cum_ret.values >= 0), color=_GREEN, alpha=0.12)
    ax.fill_between(cum_ret.index, cum_ret.values, 0,
                    where=(cum_ret.values < 0), color=_RED, alpha=0.12)
    ax.axhline(0, color=_WHITE, linewidth=0.8, linestyle="--")

    final_ret = cum_ret.iloc[-1]
    ax.annotate(
        f"Final: {final_ret:+.2f}%",
        xy=(cum_ret.index[-1], final_ret),
        xytext=(-80, 20 if final_ret >= 0 else -30),
        textcoords="offset points",
        color=_GREEN if final_ret >= 0 else _RED,
        fontsize=10,
        arrowprops=dict(arrowstyle="->", color=_WHITE, lw=0.8),
    )

    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.1f%%"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    plt.xticks(rotation=30, ha="right")
    ax.set_title("Cumulative Return Curve", pad=12)
    ax.set_xlabel("Date")
    ax.set_ylabel("Cumulative Return (%)")
    ax.legend(loc="upper left", framealpha=0.2, fontsize=9)
    ax.grid(True)

    fig.tight_layout()
    return _save(fig, config.charts_dir / "cumulative_return.png")


def generate_all_charts(
    portfolio_history: pd.DataFrame,
    config: BacktestConfig,
    trades: Optional[List[CompletedTrade]] = None,
) -> Dict[str, Path]:
    """
    Convenience function that generates all four standard charts.

    Returns
    -------
    dict mapping chart name → file path.
    """
    logger.info("Generating charts → %s", config.charts_dir)
    paths: Dict[str, Path] = {}

    paths["equity_curve"]           = plot_equity_curve(portfolio_history, config, trades)
    paths["drawdown_curve"]         = plot_drawdown_curve(portfolio_history, config)
    paths["daily_returns_dist"]     = plot_daily_returns_distribution(portfolio_history, config)
    paths["cumulative_return"]      = plot_cumulative_return(portfolio_history, config)

    logger.info("All charts generated.")
    return paths
