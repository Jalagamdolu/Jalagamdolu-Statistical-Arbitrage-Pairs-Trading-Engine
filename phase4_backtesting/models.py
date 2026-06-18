"""
Phase 4 – Trade Models
Statistical Arbitrage Pairs Trading Engine

Defines the data-classes that represent a single open position and a
completed (closed) trade.  These are the atoms of the backtesting engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations (simple strings — avoids an extra enum import for clarity)
# ---------------------------------------------------------------------------
DIRECTION_LONG  = "Long"
DIRECTION_SHORT = "Short"


@dataclass
class OpenPosition:
    """
    Represents a currently open pairs-trade position.

    Attributes
    ----------
    pair : str
        Label e.g. "HINDALCO-TATASTEEL".
    entry_date : date
        Date the position was opened.
    direction : str
        "Long"  → long Asset A / short Asset B (BUY signal).
        "Short" → short Asset A / long Asset B (SELL signal).
    entry_price_a : float
        Closing price of Asset A on entry date.
    entry_price_b : float
        Closing price of Asset B on entry date.
    capital_allocated : float
        INR allocated to this trade (per leg).
    units_a : float
        Number of (fractional) units of Asset A.
    units_b : float
        Number of (fractional) units of Asset B.
    """

    pair: str
    entry_date: date
    direction: str
    entry_price_a: float
    entry_price_b: float
    capital_allocated: float
    units_a: float
    units_b: float


@dataclass
class CompletedTrade:
    """
    Represents a fully closed pairs-trade position.

    All monetary values are in INR.  Percentage values are expressed as
    decimals (0.05 = 5 %).
    """

    pair: str
    entry_date: date
    exit_date: date
    direction: str
    entry_price_a: float
    entry_price_b: float
    exit_price_a: float
    exit_price_b: float
    capital_allocated: float
    gross_pnl: float
    transaction_costs: float
    net_pnl: float
    pct_return: float
    holding_period_days: int

    @property
    def is_winner(self) -> bool:
        """Return True if the trade closed with a positive net PnL."""
        return self.net_pnl > 0

    def to_dict(self) -> dict:
        """Serialise to a plain dict suitable for pandas DataFrame creation."""
        return {
            "Pair": self.pair,
            "Entry Date": str(self.entry_date),
            "Exit Date": str(self.exit_date),
            "Direction": self.direction,
            "Entry Price A": round(self.entry_price_a, 4),
            "Entry Price B": round(self.entry_price_b, 4),
            "Exit Price A": round(self.exit_price_a, 4),
            "Exit Price B": round(self.exit_price_b, 4),
            "Capital Allocated (INR)": round(self.capital_allocated, 2),
            "Gross PnL (INR)": round(self.gross_pnl, 2),
            "Transaction Costs (INR)": round(self.transaction_costs, 2),
            "Net PnL (INR)": round(self.net_pnl, 2),
            "Return (%)": round(self.pct_return * 100, 4),
            "Holding Period (Days)": self.holding_period_days,
        }
