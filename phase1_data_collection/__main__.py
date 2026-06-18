"""
phase1_data_collection/__main__.py

Invoked when the package is run as:
    python -m phase1_data_collection  [options]

Using __main__.py instead of a guard in data_collector.py avoids the
RuntimeWarning that Python emits when -m finds a module already imported
via the package __init__.
"""

import argparse
import logging
from pathlib import Path

from phase1_data_collection.data_collector import (
    NIFTY50_TICKERS,
    DATA_DIR,
    download_all_nifty50,
    build_aligned_price_matrix,
)

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Phase 1 – Download NIFTY 50 historical data."
    )
    parser.add_argument(
        "--start", default=None,
        help="Start date YYYY-MM-DD (default: 2 years ago).",
    )
    parser.add_argument(
        "--end", default=None,
        help="End date YYYY-MM-DD (default: today).",
    )
    parser.add_argument(
        "--data-dir", default=str(DATA_DIR),
        help=f"Output directory (default: {DATA_DIR}).",
    )
    parser.add_argument(
        "--tickers", nargs="+", default=None,
        help="Optional subset of tickers to download.",
    )
    args = parser.parse_args()

    tickers_to_use = args.tickers or NIFTY50_TICKERS
    out_dir = Path(args.data_dir)

    # Step 1: Download and save each ticker
    results = download_all_nifty50(
        tickers=tickers_to_use,
        start_date=args.start,
        end_date=args.end,
        data_dir=out_dir,
    )

    # Step 2: Build the aligned price matrix and save it
    if results:
        matrix = build_aligned_price_matrix(
            tickers=list(results.keys()),
            data_dir=out_dir,
        )
        matrix_path = out_dir.parent / "aligned_prices.csv"
        matrix.to_csv(matrix_path, index=True, index_label="Date")
        logger.info("Aligned price matrix saved → %s", matrix_path)
        print("\n--- Preview (last 5 rows) ---")
        print(matrix.tail())


if __name__ == "__main__":
    main()
