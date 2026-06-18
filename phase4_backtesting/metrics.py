"""
Phase 4 – Performance Metrics
Statistical Arbitrage Pairs Trading Engine

Calculates all performance metrics from trade history and portfolio returns.

Metrics
-------
Total Return (%)              CAGR (%)
Sharpe Ratio                  Sortino Ratio
Maximum Drawdown (%)          Annualised Volatility (%)
Win Rate (%)                  Loss Rate (%)
Average Trade Return (%)      Profit Factor
Number of Trades              Average Holding Period (Days)
Best Trade PnL (INR)          Worst Trade PnL (INR)
Total Net PnL (INR)
"""

from __future__ import annotations

import logging
import math
from typing import Dict, List, Union

import numpy as np
import pandas as pd

from .config import BacktestConfig
from .models import CompletedTrade

logger = logging.getLogger(__name__)

MetricValue = Union[float, int, str]


def _safe_divide(a: float, b: float, fallback: float = 0.0) -> float:
    """Division that returns *fallback* instead of raising on zero denominator."""
    return a / b if b != 0 else fallback


def compute_metrics(
    trades: List[CompletedTrade],
    portfolio_history: pd.DataFrame,
    config: BacktestConfig,
) -> Dict[str, MetricValue]:
    """
    Compute the full set of performance metrics.

    Parameters
    ----------
    trades : list[CompletedTrade]
        All completed trades from the backtest.
    portfolio_history : pd.DataFrame
        Output of PortfolioTracker.build_history().
    config : BacktestConfig
        Configuration object (provides risk-free rate and trading days).

    Returns
    -------
    dict mapping metric name → value.
    """
    metrics: Dict[str, MetricValue] = {}

    if not trades or portfolio_history.empty:
        logger.warning("No trades or empty history – all metrics will be zero/NaN.")
        return metrics

    # ── Basic counts ────────────────────────────────────────────────────
    n_trades = len(trades)
    metrics["Number of Trades"] = n_trades

    # ── PnL aggregates ──────────────────────────────────────────────────
    net_pnls     = [t.net_pnl for t in trades]
    pct_returns  = [t.pct_return for t in trades]

    winners = [p for p in net_pnls if p > 0]
    losers  = [p for p in net_pnls if p <= 0]

    win_rate  = _safe_divide(len(winners), n_trades) * 100
    loss_rate = _safe_divide(len(losers), n_trades) * 100
    avg_trade_return = float(np.mean(pct_returns)) * 100 if pct_returns else 0.0
    profit_factor = _safe_divide(
        sum(winners), abs(sum(losers)),
        fallback=float("inf") if winners else 0.0,
    )
    avg_holding = float(np.mean([t.holding_period_days for t in trades]))

    metrics["Win Rate (%)"]                = round(win_rate, 2)
    metrics["Loss Rate (%)"]               = round(loss_rate, 2)
    metrics["Average Trade Return (%)"]    = round(avg_trade_return, 4)
    metrics["Profit Factor"]               = round(profit_factor, 4)
    metrics["Average Holding Period (Days)"] = round(avg_holding, 1)
    metrics["Total Net PnL (INR)"]         = round(sum(net_pnls), 2)
    metrics["Best Trade PnL (INR)"]        = round(max(net_pnls), 2)
    metrics["Worst Trade PnL (INR)"]       = round(min(net_pnls), 2)

    # ── Portfolio-level metrics ─────────────────────────────────────────
    start_val = config.starting_capital
    end_val   = float(portfolio_history["Portfolio Value"].iloc[-1])

    total_return_pct = _safe_divide(end_val - start_val, start_val) * 100
    metrics["Total Return (%)"] = round(total_return_pct, 4)

    # CAGR: (end/start)^(1/years) - 1
    n_days = len(portfolio_history)
    years  = n_days / config.trading_days_per_year
    if years > 0 and end_val > 0:
        cagr = (math.pow(end_val / start_val, 1.0 / years) - 1.0) * 100
    else:
        cagr = 0.0
    metrics["CAGR (%)"] = round(cagr, 4)

    # ── Daily returns ───────────────────────────────────────────────────
    daily_ret = portfolio_history["Daily Return (%)"] / 100.0
    daily_ret = daily_ret.replace([np.inf, -np.inf], np.nan).dropna()

    ann_vol = float(daily_ret.std()) * math.sqrt(config.trading_days_per_year) * 100
    metrics["Annualised Volatility (%)"] = round(ann_vol, 4)

    # Sharpe Ratio  (annualised excess return / annualised excess volatility)
    daily_rf = config.risk_free_rate / config.trading_days_per_year
    excess   = daily_ret - daily_rf
    sharpe   = _safe_divide(
        float(excess.mean()) * config.trading_days_per_year,
        float(excess.std())  * math.sqrt(config.trading_days_per_year),
    )
    metrics["Sharpe Ratio"] = round(sharpe, 4)

    # Sortino Ratio  (annualised excess return / annualised downside deviation)
    downside = excess[excess < 0]
    downside_std = float(downside.std()) * math.sqrt(config.trading_days_per_year) if len(downside) > 0 else 0.0
    sortino = _safe_divide(
        float(excess.mean()) * config.trading_days_per_year,
        downside_std,
    )
    metrics["Sortino Ratio"] = round(sortino, 4)

    # ── Drawdown ────────────────────────────────────────────────────────
    pv = portfolio_history["Portfolio Value"]
    rolling_max = pv.cummax()
    drawdown = (pv - rolling_max) / rolling_max * 100
    max_drawdown = float(drawdown.min())
    metrics["Maximum Drawdown (%)"] = round(max_drawdown, 4)

    logger.info(
        "Metrics computed | Return=%.2f%%  CAGR=%.2f%%  Sharpe=%.2f  "
        "MaxDD=%.2f%%  WinRate=%.1f%%  Trades=%d",
        total_return_pct, cagr, sharpe, max_drawdown, win_rate, n_trades,
    )
    return metrics


def compute_per_pair_metrics(
    trades: List[CompletedTrade],
) -> pd.DataFrame:
    """
    Compute total net PnL and win rate for each individual pair.

    Returns
    -------
    pd.DataFrame with columns: Pair, Total Net PnL (INR), Win Rate (%), Trades
    sorted by Total Net PnL descending.
    """
    if not trades:
        return pd.DataFrame()

    pairs: Dict[str, list] = {}
    for t in trades:
        pairs.setdefault(t.pair, []).append(t.net_pnl)

    rows = []
    for pair, pnls in pairs.items():
        wins = sum(1 for p in pnls if p > 0)
        rows.append({
            "Pair": pair,
            "Total Net PnL (INR)": round(sum(pnls), 2),
            "Win Rate (%)": round(wins / len(pnls) * 100, 1),
            "Trades": len(pnls),
        })

    return (
        pd.DataFrame(rows)
        .sort_values("Total Net PnL (INR)", ascending=False)
        .reset_index(drop=True)
    )


def save_metrics(
    metrics: Dict[str, MetricValue],
    config: BacktestConfig,
) -> None:
    """Persist the metrics dict as a two-column CSV."""
    path = config.metrics_path
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(
        [{"Metric": k, "Value": v} for k, v in metrics.items()]
    )
    df.to_csv(path, index=False)
    logger.info("Performance metrics saved → %s", path)
