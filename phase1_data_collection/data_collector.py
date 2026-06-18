"""
Phase 1 - Data Collection Module
Statistical Arbitrage Pairs Trading Engine

Downloads 2 years of daily adjusted close price data for all NIFTY 50 constituent
stocks using yfinance, stores them as individual CSVs, handles missing values,
and aligns dates across the universe.
"""

import os
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import yfinance as yf

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# NIFTY 50 constituents (NSE tickers with .NS suffix for yfinance)
# ---------------------------------------------------------------------------
NIFTY50_TICKERS: list[str] = [
    "ADANIENT.NS", "ADANIPORTS.NS", "APOLLOHOSP.NS", "ASIANPAINT.NS",
    "AXISBANK.NS",  "BAJAJ-AUTO.NS", "BAJAJFINSV.NS", "BAJFINANCE.NS",
    "BHARTIARTL.NS","BPCL.NS",       "BRITANNIA.NS",  "CIPLA.NS",
    "COALINDIA.NS", "DIVISLAB.NS",   "DRREDDY.NS",    "EICHERMOT.NS",
    "GRASIM.NS",    "HCLTECH.NS",    "HDFC.NS",       "HDFCBANK.NS",
    "HDFCLIFE.NS",  "HEROMOTOCO.NS", "HINDALCO.NS",   "HINDUNILVR.NS",
    "ICICIBANK.NS", "INDUSINDBK.NS", "INFY.NS",       "ITC.NS",
    "JSWSTEEL.NS",  "KOTAKBANK.NS",  "LT.NS",         "M&M.NS",
    "MARUTI.NS",    "NESTLEIND.NS",
      "NTPC.NS",       "ONGC.NS",
    "POWERGRID.NS", "RELIANCE.NS",   "SBILIFE.NS",    "SBIN.NS",
    "SUNPHARMA.NS", "TATAMOTORS.NS", "TATASTEEL.NS",  "TCS.NS",
    "TECHM.NS",     "TITAN.NS",      "ULTRACEMCO.NS", "UPL.NS",
    "WIPRO.NS",     "ZOMATO.NS",
]

# ---------------------------------------------------------------------------
# Default paths
# ---------------------------------------------------------------------------
_THIS_DIR = Path(__file__).resolve().parent
# Store data at the project root level (one level above this package)
DATA_DIR: Path = _THIS_DIR.parent / "data" / "raw"


# ===========================================================================
# Core public functions
# ===========================================================================

def download_stock_data(
    ticker: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    interval: str = "1d",
    auto_adjust: bool = True,
) -> pd.DataFrame:
    """
    Download historical OHLCV data for a single ticker using yfinance.

    Parameters
    ----------
    ticker      : str  – Yahoo Finance ticker symbol (e.g. "RELIANCE.NS").
    start_date  : str  – ISO date string "YYYY-MM-DD".  Defaults to 2 years ago.
    end_date    : str  – ISO date string "YYYY-MM-DD".  Defaults to today.
    interval    : str  – Data frequency.  Defaults to "1d" (daily).
    auto_adjust : bool – If True, returns split/dividend-adjusted prices.

    Returns
    -------
    pd.DataFrame
        DataFrame with a DatetimeIndex and columns
        [Open, High, Low, Close, Volume].  Returns empty DataFrame on failure.
    """
    today = datetime.today()
    if end_date is None:
        end_date = today.strftime("%Y-%m-%d")
    if start_date is None:
        start_date = (today - timedelta(days=730)).strftime("%Y-%m-%d")

    logger.info("Downloading %s  [%s → %s]", ticker, start_date, end_date)
    try:
        df: pd.DataFrame = yf.download(
            ticker,
            start=start_date,
            end=end_date,
            interval=interval,
            auto_adjust=auto_adjust,
            progress=False,
            threads=False,
        )

        if df.empty:
            logger.warning("No data returned for %s.", ticker)
            return pd.DataFrame()

        # Flatten MultiIndex columns produced by yfinance ≥ 0.2.x
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        # Ensure DatetimeIndex is tz-naive for consistent CSV storage
        df.index = pd.to_datetime(df.index)
        if df.index.tz is not None:
            df.index = df.index.tz_localize(None)

        # Drop rows where ALL price columns are NaN
        df.dropna(how="all", inplace=True)

        logger.info(
            "  ✓ %s  –  %d rows  (%s → %s)",
            ticker,
            len(df),
            df.index[0].date(),
            df.index[-1].date(),
        )
        return df

    except Exception as exc:
        logger.error("Failed to download %s: %s", ticker, exc)
        return pd.DataFrame()


def save_to_csv(
    df: pd.DataFrame,
    ticker: str,
    data_dir: Path = DATA_DIR,
) -> Path:
    """
    Persist a stock DataFrame as a CSV file.

    Parameters
    ----------
    df       : pd.DataFrame – DataFrame returned by download_stock_data().
    ticker   : str          – Ticker symbol; used to derive the filename.
    data_dir : Path         – Directory where the CSV will be written.

    Returns
    -------
    Path  – Absolute path of the written CSV file.

    Raises
    ------
    ValueError  – If *df* is empty.
    """
    if df.empty:
        raise ValueError(f"Cannot save empty DataFrame for {ticker}.")

    data_dir.mkdir(parents=True, exist_ok=True)

    # Sanitise ticker name for use as a filename (e.g. "BAJAJ-AUTO.NS" → safe)
    safe_name = ticker.replace(":", "_").replace("/", "_")
    filepath: Path = data_dir / f"{safe_name}.csv"

    df.to_csv(filepath, index=True, index_label="Date")
    logger.info("  💾 Saved  →  %s", filepath)
    return filepath


def load_data(
    ticker: str,
    data_dir: Path = DATA_DIR,
    price_col: str = "Close",
) -> pd.Series:
    """
    Load a previously saved CSV for *ticker* and return the chosen price series.

    Parameters
    ----------
    ticker    : str  – Ticker symbol (must match the saved filename).
    data_dir  : Path – Directory where CSVs are stored.
    price_col : str  – Column to return.  Defaults to "Close" (adjusted close
                       when downloaded with auto_adjust=True).

    Returns
    -------
    pd.Series  – Named series with DatetimeIndex.

    Raises
    ------
    FileNotFoundError  – If the CSV does not exist.
    KeyError           – If *price_col* is absent from the CSV.
    """
    safe_name = ticker.replace(":", "_").replace("/", "_")
    filepath: Path = data_dir / f"{safe_name}.csv"

    if not filepath.exists():
        raise FileNotFoundError(
            f"No CSV found for {ticker} at {filepath}. "
            "Run download_stock_data() and save_to_csv() first."
        )

    df = pd.read_csv(filepath, index_col="Date", parse_dates=True)
    df.index = pd.to_datetime(df.index)

    if price_col not in df.columns:
        raise KeyError(
            f"Column '{price_col}' not found in {filepath}. "
            f"Available columns: {list(df.columns)}"
        )

    series = df[price_col].rename(ticker)
    return series


# ===========================================================================
# Higher-level helpers
# ===========================================================================

def download_all_nifty50(
    tickers: list[str] = NIFTY50_TICKERS,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    data_dir: Path = DATA_DIR,
) -> dict[str, pd.DataFrame]:
    """
    Download and save data for every ticker in *tickers*.

    Skips tickers that return empty DataFrames and continues with the rest.

    Returns
    -------
    dict[str, pd.DataFrame]
        Mapping of ticker → raw DataFrame (only successfully downloaded ones).
    """
    results: dict[str, pd.DataFrame] = {}

    for ticker in tickers:
        df = download_stock_data(ticker, start_date=start_date, end_date=end_date)
        if not df.empty:
            try:
                save_to_csv(df, ticker, data_dir=data_dir)
                results[ticker] = df
            except Exception as exc:
                logger.error("Could not save %s: %s", ticker, exc)
        else:
            logger.warning("Skipping %s — no data.", ticker)

    logger.info(
        "\n✅ Download complete.  %d / %d tickers succeeded.",
        len(results),
        len(tickers),
    )
    return results


def build_aligned_price_matrix(
    tickers: Optional[list[str]] = None,
    data_dir: Path = DATA_DIR,
    price_col: str = "Close",
    fill_method: str = "ffill",
    min_periods: int = 400,
) -> pd.DataFrame:
    """
    Load all saved CSVs and return a single aligned price matrix.

    Steps
    -----
    1. Load the chosen *price_col* for every ticker.
    2. Outer-join on dates → preserves all trading days across exchanges.
    3. Forward-fill gaps (holidays, suspensions) up to 5 consecutive NaNs.
    4. Back-fill any leading NaNs (stocks listed mid-window).
    5. Drop tickers with fewer than *min_periods* valid observations.

    Parameters
    ----------
    tickers     : list[str] | None  – Subset to load.  Defaults to NIFTY50_TICKERS.
    data_dir    : Path              – Directory containing the CSV files.
    price_col   : str               – Column to use.  Defaults to "Close".
    fill_method : str               – "ffill", "bfill", or "none".
    min_periods : int               – Tickers with fewer valid rows are dropped.

    Returns
    -------
    pd.DataFrame
        Rows = trading dates (DatetimeIndex), columns = ticker symbols.
    """
    if tickers is None:
        tickers = NIFTY50_TICKERS

    series_list: list[pd.Series] = []
    missing: list[str] = []

    for ticker in tickers:
        try:
            s = load_data(ticker, data_dir=data_dir, price_col=price_col)
            series_list.append(s)
        except FileNotFoundError:
            logger.warning("CSV not found for %s – excluded from matrix.", ticker)
            missing.append(ticker)
        except KeyError as exc:
            logger.warning("Column issue for %s: %s", ticker, exc)
            missing.append(ticker)

    if not series_list:
        raise RuntimeError(
            "No data loaded. Run download_all_nifty50() first."
        )

    price_matrix: pd.DataFrame = pd.concat(series_list, axis=1, join="outer")
    price_matrix.sort_index(inplace=True)

    # ---- Missing-value handling -----------------------------------------
    if fill_method == "ffill":
        price_matrix = price_matrix.ffill(limit=5)
        price_matrix = price_matrix.bfill(limit=5)
    elif fill_method == "bfill":
        price_matrix = price_matrix.bfill(limit=5)
        price_matrix = price_matrix.ffill(limit=5)
    # "none" → leave NaNs as-is

    # Drop tickers that are too sparse
    valid_counts = price_matrix.notna().sum()
    to_drop = valid_counts[valid_counts < min_periods].index.tolist()
    if to_drop:
        logger.warning(
            "Dropping %d tickers with < %d valid rows: %s",
            len(to_drop), min_periods, to_drop,
        )
        price_matrix.drop(columns=to_drop, inplace=True)

    if missing:
        logger.warning("Tickers excluded (CSV not found): %s", missing)

    logger.info(
        "Aligned price matrix: %d dates × %d tickers.",
        len(price_matrix),
        len(price_matrix.columns),
    )
    return price_matrix


