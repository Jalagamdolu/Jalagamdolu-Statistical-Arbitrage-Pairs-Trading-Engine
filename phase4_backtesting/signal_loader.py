"""
Phase 4 – Signal Loader
Statistical Arbitrage Pairs Trading Engine

Discovers and loads all signal CSV files produced by the C++ signal engine
(Phase 3) from the ``results/signals/`` directory.

Signal CSV columns expected
---------------------------
Date, PriceA, PriceB, Spread, RollingMean, RollingStd, ZScore, Signal, Position
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import List, Tuple

import pandas as pd

from .config import BacktestConfig

logger = logging.getLogger(__name__)


def _extract_pair_name(filename: str) -> str:
    """
    Derive a human-readable pair label from the CSV filename.

    E.g. ``rank00_HINDALCO_TATASTEEL_signals.csv``
         → ``HINDALCO-TATASTEEL``
    """
    stem = Path(filename).stem                          # drop .csv
    # Remove a leading rank token like "rank00_"
    stem = re.sub(r"^rank\d+_", "", stem)
    # Remove a trailing "_signals" token
    stem = re.sub(r"_signals$", "", stem)
    # Replace underscores with hyphens for readability
    return stem.replace("_", "-")


def load_signal_files(
    config: BacktestConfig,
) -> List[Tuple[str, pd.DataFrame]]:
    """
    Scan ``config.signals_dir`` for ``*_signals.csv`` files and load each one.

    Returns
    -------
    list of (pair_label, DataFrame) tuples, one per signal file.
    Each DataFrame is indexed by Date (datetime) and contains at minimum:
        PriceA, PriceB, Signal
    """
    signals_dir: Path = config.signals_dir
    if not signals_dir.exists():
        raise FileNotFoundError(
            f"Signals directory not found: {signals_dir}\n"
            "Run the signal engine (Phase 3) first."
        )

    pattern = "*_signals.csv"
    csv_files = sorted(signals_dir.glob(pattern))
    if not csv_files:
        raise FileNotFoundError(
            f"No signal files matching '{pattern}' found in {signals_dir}.\n"
            "Run the signal engine (Phase 3) first."
        )

    logger.info("Found %d signal file(s) in %s.", len(csv_files), signals_dir)

    result: List[Tuple[str, pd.DataFrame]] = []

    for csv_path in csv_files:
        pair_label = _extract_pair_name(csv_path.name)
        try:
            df = pd.read_csv(
                csv_path,
                parse_dates=[config.date_col],
                index_col=config.date_col,
            )
            df.index = pd.to_datetime(df.index)
            df.sort_index(inplace=True)

            # Validate required columns
            required = {config.price_a_col, config.price_b_col, config.signal_col}
            missing = required - set(df.columns)
            if missing:
                logger.warning(
                    "Skipping %s – missing columns: %s", csv_path.name, missing
                )
                continue

            # Drop rows where prices are NaN
            df = df.dropna(subset=[config.price_a_col, config.price_b_col])

            logger.info(
                "  Loaded %-30s  %d rows  (%s → %s)",
                pair_label,
                len(df),
                df.index[0].date(),
                df.index[-1].date(),
            )
            result.append((pair_label, df))

        except Exception as exc:
            logger.error("Failed to load %s: %s", csv_path.name, exc)

    if not result:
        raise RuntimeError("No usable signal files could be loaded.")

    return result
