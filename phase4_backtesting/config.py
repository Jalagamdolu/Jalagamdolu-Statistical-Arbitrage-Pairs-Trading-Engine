"""
Phase 4 – Backtesting Configuration
Statistical Arbitrage Pairs Trading Engine

All tunable hyperparameters live here so nothing is hard-coded in business logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Project root (two levels up from this file)
# ---------------------------------------------------------------------------
_THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT: Path = _THIS_DIR.parent


@dataclass
class BacktestConfig:
    """
    Central configuration for the Phase 4 backtesting engine.

    Parameters
    ----------
    starting_capital : float
        Initial portfolio cash (INR).
    capital_per_trade : float
        Fraction of current portfolio value to allocate per trade leg
        (e.g. 0.20 → 20 % per trade pair).
    transaction_cost_pct : float
        Round-trip transaction cost as a fraction of trade value
        (e.g. 0.002 → 0.2 %).
    slippage_pct : float
        Slippage applied on entry & exit as a fraction of the price
        (e.g. 0.001 → 0.1 %).
    signal_col : str
        Column name in the signal CSV that carries the signal.
    price_a_col : str
        Column name for Asset A closing price.
    price_b_col : str
        Column name for Asset B closing price.
    signals_dir : Path
        Directory where signal CSV files are stored.
    results_dir : Path
        Root directory for all Phase 4 outputs.
    risk_free_rate : float
        Annualised risk-free rate used in Sharpe / Sortino calculations.
    trading_days_per_year : int
        Number of trading days per year (for annualisation).
    """

    # ── Capital ────────────────────────────────────────────────────────────
    starting_capital: float = 1_000_000.0          # ₹ 10 Lakh
    capital_per_trade: float = 0.25                # 25 % of portfolio per trade

    # ── Costs ──────────────────────────────────────────────────────────────
    transaction_cost_pct: float = 0.002            # 0.20 % round-trip
    slippage_pct: float = 0.001                    # 0.10 % per side

    # ── Signal / column names ──────────────────────────────────────────────
    signal_col: str = "Signal"
    price_a_col: str = "PriceA"
    price_b_col: str = "PriceB"
    date_col: str = "Date"

    # ── Paths ──────────────────────────────────────────────────────────────
    signals_dir: Path = field(
        default_factory=lambda: PROJECT_ROOT / "results" / "signals"
    )
    results_dir: Path = field(
        default_factory=lambda: PROJECT_ROOT / "results" / "phase4"
    )

    # ── Performance metric parameters ─────────────────────────────────────
    risk_free_rate: float = 0.065                  # 6.5 % annualised (approx RBI repo)
    trading_days_per_year: int = 252

    # ── Signal vocabulary ─────────────────────────────────────────────────
    buy_signal: str = "BUY"
    sell_signal: str = "SELL"
    exit_signal: str = "EXIT"
    hold_signal: str = "HOLD"

    def __post_init__(self) -> None:
        """Convert any string paths to Path objects."""
        self.signals_dir = Path(self.signals_dir)
        self.results_dir = Path(self.results_dir)

    # Convenience sub-directories
    @property
    def charts_dir(self) -> Path:
        return self.results_dir / "charts"

    @property
    def trade_log_path(self) -> Path:
        return self.results_dir / "trade_log.csv"

    @property
    def portfolio_history_path(self) -> Path:
        return self.results_dir / "portfolio_history.csv"

    @property
    def metrics_path(self) -> Path:
        return self.results_dir / "performance_metrics.csv"

    @property
    def report_md_path(self) -> Path:
        return self.results_dir / "backtest_report.md"

    @property
    def report_csv_path(self) -> Path:
        return self.results_dir / "backtest_report_summary.csv"
