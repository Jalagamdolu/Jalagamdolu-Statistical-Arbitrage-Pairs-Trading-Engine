"""
phase2_pair_selection/__main__.py

Invoked as:
    python -m phase2_pair_selection  [options]
"""

import argparse
import logging
from pathlib import Path

from phase2_pair_selection.pair_selector import (
    ALIGNED_PRICES_PATH,
    RESULTS_DIR,
    PLOTS_DIR,
    run_phase2,
)

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Phase 2 – Cointegration-based pair selection for NIFTY 50."
    )
    parser.add_argument(
        "--prices", default=str(ALIGNED_PRICES_PATH),
        help=f"Path to aligned_prices.csv (default: {ALIGNED_PRICES_PATH}).",
    )
    parser.add_argument(
        "--results-dir", default=str(RESULTS_DIR),
        help=f"Directory for CSV outputs (default: {RESULTS_DIR}).",
    )
    parser.add_argument(
        "--plots-dir", default=str(PLOTS_DIR),
        help=f"Directory for PNG plots (default: {PLOTS_DIR}).",
    )
    parser.add_argument(
        "--min-correlation", type=float, default=0.60,
        help="Minimum |Pearson correlation| to consider a pair (default: 0.60).",
    )
    parser.add_argument(
        "--significance", type=float, default=0.05,
        help="p-value threshold for cointegration significance (default: 0.05).",
    )
    parser.add_argument(
        "--top-n", type=int, default=20,
        help="Number of top pairs to rank and save (default: 20).",
    )
    parser.add_argument(
        "--spread-plots", type=int, default=5,
        help="Number of spread plots to generate (default: 5).",
    )
    args = parser.parse_args()

    run_phase2(
        aligned_prices_path=Path(args.prices),
        results_dir=Path(args.results_dir),
        plots_dir=Path(args.plots_dir),
        min_correlation=args.min_correlation,
        significance_level=args.significance,
        top_n_pairs=args.top_n,
        spread_plots=args.spread_plots,
    )


if __name__ == "__main__":
    main()
