"""
Phase 4 – Trade Simulator
Statistical Arbitrage Pairs Trading Engine

Processes a single pair's signal time-series and simulates trades.

Signal format (from the C++ signal engine)
-------------------------------------------
The signal CSV uses a **Position** column whose value indicates the
desired state:

    Position =  0  →  flat (no position)
    Position =  1  →  long  Asset A / short Asset B  (entered via BUY)
    Position = -1  →  short Asset A / long  Asset B  (entered via SELL)

A trade is *opened* on the first row where Position transitions from
``0`` to ``±1`` (i.e. the Signal column is BUY or SELL).

A trade is *closed* on the first row where Position transitions from
``±1`` back to ``0`` (regardless of the Signal column value – the C++
engine may label this row HOLD rather than EXIT).

PnL Model (Long example)
--------------------------
  Entry:  buy  units_a shares of A at price_a × (1 + slippage)
          short units_b shares of B at price_b × (1 - slippage)
  Exit:   sell units_a shares of A at exit_a × (1 - slippage)
          cover units_b shares of B at exit_b × (1 + slippage)

  gross_pnl = pnl_leg_a + pnl_leg_b
  costs     = transaction_cost_pct × 2 × capital_allocated
  net_pnl   = gross_pnl - costs
"""

from __future__ import annotations

import logging
import math
from typing import List, Optional, Tuple

import pandas as pd

from .config import BacktestConfig
from .models import (
    DIRECTION_LONG,
    DIRECTION_SHORT,
    CompletedTrade,
    OpenPosition,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _apply_slippage(price: float, buying: bool, slippage: float) -> float:
    """Return price adjusted for slippage."""
    return price * (1.0 + slippage) if buying else price * (1.0 - slippage)


def _compute_pnl(
    position: OpenPosition,
    exit_price_a: float,
    exit_price_b: float,
    config: BacktestConfig,
) -> Tuple[float, float, float]:
    """
    Calculate gross PnL, total transaction costs and net PnL for closing
    *position* at the given exit prices.

    Returns
    -------
    (gross_pnl, transaction_costs, net_pnl)
    """
    slippage = config.slippage_pct

    if position.direction == DIRECTION_LONG:
        # Long A / Short B
        sell_a  = _apply_slippage(exit_price_a, buying=False, slippage=slippage)
        cover_b = _apply_slippage(exit_price_b, buying=True,  slippage=slippage)
        pnl_a = (sell_a - position.entry_price_a) * position.units_a
        pnl_b = (position.entry_price_b - cover_b) * position.units_b
    else:
        # Short A / Long B
        cover_a = _apply_slippage(exit_price_a, buying=True,  slippage=slippage)
        sell_b  = _apply_slippage(exit_price_b, buying=False, slippage=slippage)
        pnl_a = (position.entry_price_a - cover_a) * position.units_a
        pnl_b = (sell_b - position.entry_price_b) * position.units_b

    gross_pnl = pnl_a + pnl_b

    # Transaction costs: entry + exit, applied to both legs
    transaction_costs = config.transaction_cost_pct * 2 * position.capital_allocated

    net_pnl = gross_pnl - transaction_costs
    return gross_pnl, transaction_costs, net_pnl


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def simulate_pair_trades(
    pair_label: str,
    signal_df: pd.DataFrame,
    config: BacktestConfig,
    portfolio_value_fn,           # callable() → float  (current portfolio value)
) -> Tuple[List[CompletedTrade], pd.Series]:
    """
    Simulate trades for a single pair from its signal DataFrame.

    The function iterates through every row and tracks the **Position**
    column to detect trade opens and closes:

    * ``0 → +1``  (BUY signal)   → open a Long
    * ``0 → -1``  (SELL signal)  → open a Short
    * ``±1 → 0``  (z-score mean-reverted) → close the position

    This approach matches the actual C++ signal engine output, which does
    NOT emit explicit EXIT signals.

    Parameters
    ----------
    pair_label : str
        Human-readable pair name (e.g. "HINDALCO-TATASTEEL").
    signal_df : pd.DataFrame
        Indexed by Date; must contain PriceA, PriceB, Signal, Position.
    config : BacktestConfig
        Configuration object.
    portfolio_value_fn : callable() → float
        Called at trade-open time to get the *current* portfolio value.

    Returns
    -------
    completed_trades : list[CompletedTrade]
    daily_pnl        : pd.Series  (Date index, float values)
        Net PnL attributable to this pair for each trade-exit day.
    """
    completed_trades: List[CompletedTrade] = []
    daily_pnl: dict = {}

    open_position: Optional[OpenPosition] = None

    price_a_col = config.price_a_col
    price_b_col = config.price_b_col
    slippage    = config.slippage_pct

    prev_position_val = 0  # track the previous row's Position value

    for date_idx, row in signal_df.iterrows():
        current_date = date_idx.date()
        price_a = float(row[price_a_col])
        price_b = float(row[price_b_col])

        # Skip rows with invalid prices
        if math.isnan(price_a) or math.isnan(price_b):
            continue

        # Read current position state from the Position column
        try:
            cur_pos = int(float(row.get("Position", 0)))
        except (ValueError, TypeError):
            cur_pos = 0

        signal = str(row.get(config.signal_col, "HOLD")).strip().upper()

        # ── OPEN position: Position transitions 0 → ±1 ──────────────────
        if prev_position_val == 0 and cur_pos != 0:
            if open_position is None:
                direction = DIRECTION_LONG if cur_pos > 0 else DIRECTION_SHORT
                capital = portfolio_value_fn() * config.capital_per_trade

                if direction == DIRECTION_LONG:
                    entry_a = _apply_slippage(price_a, buying=True,  slippage=slippage)
                    entry_b = _apply_slippage(price_b, buying=False, slippage=slippage)
                else:
                    entry_a = _apply_slippage(price_a, buying=False, slippage=slippage)
                    entry_b = _apply_slippage(price_b, buying=True,  slippage=slippage)

                units_a = capital / entry_a if entry_a > 0 else 0.0
                units_b = capital / entry_b if entry_b > 0 else 0.0

                open_position = OpenPosition(
                    pair=pair_label,
                    entry_date=current_date,
                    direction=direction,
                    entry_price_a=entry_a,
                    entry_price_b=entry_b,
                    capital_allocated=capital,
                    units_a=units_a,
                    units_b=units_b,
                )
                logger.debug(
                    "  [%s] OPEN  %s on %s | A=%.2f  B=%.2f | capital=₹%.0f",
                    pair_label, direction, current_date, entry_a, entry_b, capital,
                )

        # ── CLOSE position: Position transitions ±1 → 0 ─────────────────
        elif prev_position_val != 0 and cur_pos == 0 and open_position is not None:
            gross_pnl, costs, net_pnl = _compute_pnl(
                open_position, price_a, price_b, config,
            )
            holding_days = (current_date - open_position.entry_date).days
            pct_return = (
                net_pnl / open_position.capital_allocated
                if open_position.capital_allocated > 0
                else 0.0
            )

            trade = CompletedTrade(
                pair=pair_label,
                entry_date=open_position.entry_date,
                exit_date=current_date,
                direction=open_position.direction,
                entry_price_a=open_position.entry_price_a,
                entry_price_b=open_position.entry_price_b,
                exit_price_a=price_a,
                exit_price_b=price_b,
                capital_allocated=open_position.capital_allocated,
                gross_pnl=gross_pnl,
                transaction_costs=costs,
                net_pnl=net_pnl,
                pct_return=pct_return,
                holding_period_days=holding_days,
            )
            completed_trades.append(trade)
            daily_pnl[current_date] = daily_pnl.get(current_date, 0.0) + net_pnl

            logger.debug(
                "  [%s] CLOSE %s on %s | PnL=₹%.2f  Return=%.2f%%  Held=%d days",
                pair_label, open_position.direction, current_date,
                net_pnl, pct_return * 100, holding_days,
            )
            open_position = None

        prev_position_val = cur_pos

    # If position is still open at end of data, log a warning
    if open_position is not None:
        logger.warning(
            "[%s] Position opened on %s was never closed "
            "(position still ≠ 0 at end of data).",
            pair_label, open_position.entry_date,
        )

    logger.info(
        "  [%s] Simulation complete: %d completed trades.",
        pair_label, len(completed_trades),
    )

    daily_pnl_series = pd.Series(daily_pnl, dtype=float, name=pair_label)
    daily_pnl_series.index = pd.to_datetime(daily_pnl_series.index)
    return completed_trades, daily_pnl_series
