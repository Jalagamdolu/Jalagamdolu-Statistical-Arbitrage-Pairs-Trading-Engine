"""
Statistical Arbitrage Pairs Trading Engine
Phase 4: Backtesting Execution Runner

This script loads generated signals, loads historical price data, executes trade simulations
for all cointegrated pairs, builds the portfolio value history, calculates performance metrics,
plots charts, and outputs reports.
"""

import logging
import os
import sys
from pathlib import Path
import pandas as pd

# Ensure the project root is in python path
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from phase4_backtesting.config import BacktestConfig
from phase4_backtesting.signal_loader import load_signal_files
from phase4_backtesting.simulator import simulate_pair_trades
from phase4_backtesting.portfolio import PortfolioTracker
from phase4_backtesting.metrics import compute_metrics, save_metrics
from phase4_backtesting.visualiser import generate_all_charts
from phase4_backtesting.reporter import generate_report, save_trade_log

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("run_backtest")

def main():
    # 1. Initialize configuration
    config = BacktestConfig()
    
    # 2. Loading signals (and loading historical price data as part of initialization)
    logger.info("Loading signals...")
    
    # Load historical price data from previous phases
    aligned_prices_path = PROJECT_ROOT / "data" / "aligned_prices.csv"
    if aligned_prices_path.exists():
        logger.info("Loading historical price data from %s...", aligned_prices_path)
        try:
            aligned_prices = pd.read_csv(aligned_prices_path, parse_dates=["Date"], index_col="Date")
            logger.info("Loaded historical price data: %d rows, %d assets.", len(aligned_prices), len(aligned_prices.columns))
        except Exception as e:
            logger.error("Failed to load historical price data: %s", e)
    else:
        logger.warning("Historical price data not found at %s.", aligned_prices_path)
        
    # Load all signals CSV files from results/signals/
    try:
        signal_pairs = load_signal_files(config)
    except Exception as e:
        logger.error("Error loading signal files: %s", e)
        sys.exit(1)
        
    # 3. Running simulations
    logger.info("Running simulations...")
    tracker = PortfolioTracker(config)
    all_trades = []
    
    for pair_label, signal_df in signal_pairs:
        logger.info("Simulating trades for pair: %s...", pair_label)
        try:
            completed_trades, daily_pnl_series = simulate_pair_trades(
                pair_label=pair_label,
                signal_df=signal_df,
                config=config,
                portfolio_value_fn=tracker.current_value
            )
            all_trades.extend(completed_trades)
            tracker.add_pair_pnl(pair_label, daily_pnl_series)
        except Exception as e:
            logger.error("Error simulating trades for pair %s: %s", pair_label, e)
            
    # Build portfolio history
    logger.info("Building portfolio history...")
    portfolio_history = tracker.build_history(all_trades)
    
    # Save portfolio history
    tracker.save()
    
    # Save trade log
    save_trade_log(all_trades, config)
    
    # 4. Calculating metrics
    logger.info("Calculating metrics...")
    metrics = compute_metrics(all_trades, portfolio_history, config)
    save_metrics(metrics, config)
    
    # 5. Generating charts
    logger.info("Generating charts...")
    chart_paths = generate_all_charts(portfolio_history, config, all_trades)
    
    # 6. Generating reports
    logger.info("Generating reports...")
    report_paths = generate_report(all_trades, metrics, portfolio_history, chart_paths, config)
    
    # 7. Backtest complete
    logger.info("Backtest complete.")

if __name__ == "__main__":
    main()
