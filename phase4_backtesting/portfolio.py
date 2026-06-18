"""
Phase 4 – Portfolio Tracker
Statistical Arbitrage Pairs Trading Engine

Builds a daily portfolio-value time-series from all completed trades and
their associated PnL series.
"""

from __future__ import annotations

import logging
from typing import List, Optional

import numpy as np
import pandas as pd

from .config import BacktestConfig
from .models import CompletedTrade

logger = logging.getLogger(__name__)


class PortfolioTracker:
    """
    Tracks portfolio value, daily returns and capital utilisation over time.

    Usage
    -----
    tracker = PortfolioTracker(config)
    tracker.add_pair_pnl("HINDALCO-TATASTEEL", daily_pnl_series)
    tracker.add_pair_pnl("JSWSTEEL-TATASTEEL",  daily_pnl_series2)
    history = tracker.build_history()
    """

    def __init__(self, config: BacktestConfig) -> None:
        self.config = config
        self._pair_pnl: dict[str, pd.Series] = {}
        self._history: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ #
    # Current portfolio value (used by the simulator for position sizing)  #
    # ------------------------------------------------------------------ #

    def current_value(self) -> float:
        """
        Return the current portfolio value.

        Before ``build_history`` is called this returns the starting capital.
        After ``build_history`` this returns the final portfolio value.
        """
        if self._history is None:
            return self.config.starting_capital
        return float(self._history["Portfolio Value"].iloc[-1])

    def add_pair_pnl(self, pair_label: str, daily_pnl: pd.Series) -> None:
        """Register the daily PnL series for one pair."""
        self._pair_pnl[pair_label] = daily_pnl
        # Invalidate cached history
        self._history = None

    # ------------------------------------------------------------------ #
    # History construction                                                 #
    # ------------------------------------------------------------------ #

    def build_history(self, trades: List[CompletedTrade]) -> pd.DataFrame:
        """
        Construct a full daily portfolio history DataFrame.

        Columns
        -------
        Date                  : index
        Daily PnL (INR)       : sum of PnL from all pairs on that day
        Portfolio Value (INR) : running portfolio value
        Daily Return (%)      : day-over-day percentage return
        Cumulative Return (%) : total return since inception
        Open Positions        : number of open trades on that day
        Capital Utilised (%)  : % of portfolio tied up in open trades

        Parameters
        ----------
        trades : list[CompletedTrade]
            All completed trades (used to compute open-position count).
        """
        if not self._pair_pnl:
            logger.warning("No pair PnL registered – returning empty history.")
            return pd.DataFrame()

        # Merge all pair PnL series into a single daily total
        combined = pd.DataFrame(self._pair_pnl).fillna(0.0)
        combined["Daily PnL (INR)"] = combined.sum(axis=1)
        daily_pnl = combined[["Daily PnL (INR)"]].sort_index()

        # Build a full date range from first trade entry to last exit
        if trades:
            first_date = min(t.entry_date for t in trades)
            last_date  = max(t.exit_date  for t in trades)
            full_idx = pd.bdate_range(str(first_date), str(last_date))
            daily_pnl = daily_pnl.reindex(full_idx, fill_value=0.0)

        # Cumulative portfolio value
        starting = self.config.starting_capital
        daily_pnl["Portfolio Value"] = starting + daily_pnl["Daily PnL (INR)"].cumsum()

        # Daily return
        daily_pnl["Daily Return (%)"] = (
            daily_pnl["Daily PnL (INR)"]
            / daily_pnl["Portfolio Value"].shift(1).fillna(starting)
        ) * 100

        # Cumulative return
        daily_pnl["Cumulative Return (%)"] = (
            (daily_pnl["Portfolio Value"] - starting) / starting
        ) * 100

        # Open positions per day
        if trades:
            daily_pnl["Open Positions"] = daily_pnl.index.map(
                lambda d: sum(
                    1 for t in trades
                    if pd.Timestamp(t.entry_date) <= d < pd.Timestamp(t.exit_date)
                )
            )
        else:
            daily_pnl["Open Positions"] = 0

        # Capital utilisation: (open positions × capital_per_trade) capped at 100 %
        daily_pnl["Capital Utilised (%)"] = (
            daily_pnl["Open Positions"] * self.config.capital_per_trade * 100
        ).clip(upper=100.0)

        daily_pnl.index.name = "Date"
        self._history = daily_pnl

        logger.info(
            "Portfolio history built: %d business days  (%.2f → %.2f INR)",
            len(daily_pnl),
            starting,
            daily_pnl["Portfolio Value"].iloc[-1],
        )
        return self._history

    def save(self) -> None:
        """Persist the portfolio history to CSV."""
        if self._history is None:
            raise RuntimeError("Call build_history() before save().")
        path = self.config.portfolio_history_path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._history.round(6).to_csv(path)
        logger.info("Portfolio history saved → %s", path)

    @property
    def history(self) -> Optional[pd.DataFrame]:
        return self._history

    def daily_returns_series(self) -> pd.Series:
        """Return the daily fractional return series (not percentage)."""
        if self._history is None:
            raise RuntimeError("Call build_history() first.")
        return self._history["Daily Return (%)"] / 100.0
