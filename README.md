# Statistical Arbitrage Pairs Trading Engine

> **Phase 1 – Data Collection**

A modular Python project that builds a complete statistical-arbitrage pairs-trading
engine for NIFTY 50 stocks.  Phase 1 downloads, cleans, and aligns two years of
daily adjusted-close prices for all 50 constituents.

---

## Project Structure

```
Jalagamdolu-Statistical-Arbitrage-Pairs-Trading-Engine/
├── phase1_data_collection/
│   ├── __init__.py           # Package exports
│   └── data_collector.py     # Core module (all reusable functions)
├── data/
│   ├── raw/                  # Per-ticker CSV files (auto-created on first run)
│   └── aligned_prices.csv    # Date-aligned price matrix (auto-created on first run)
├── requirements.txt
└── README.md
```

---

## Phase 1 — Data Collection

### What it does

| Step | Detail |
|---|---|
| **Download** | Fetches 2 years of daily OHLCV data per ticker via `yfinance` with `auto_adjust=True` (split/dividend-adjusted close). |
| **Save** | Persists each ticker as an individual CSV under `data/raw/`. |
| **Align** | Outer-joins all per-ticker series on the date axis, forward-fills gaps (≤5 consecutive NaNs), and back-fills leading NaNs for late-listed stocks. |
| **Filter** | Drops tickers with fewer than 400 valid rows to avoid sparse series distorting pair statistics. |

### Public API

```python
from phase1_data_collection import (
    download_stock_data,    # single ticker → pd.DataFrame
    save_to_csv,            # DataFrame → CSV file
    load_data,              # CSV → pd.Series (adjusted close)
    download_all_nifty50,   # all 50 tickers in one call
    build_aligned_price_matrix,  # multi-ticker aligned DataFrame
)
```

#### `download_stock_data(ticker, start_date, end_date, interval, auto_adjust)`

Downloads historical data for a single NSE ticker.

```python
df = download_stock_data("RELIANCE.NS", start_date="2023-01-01")
print(df.head())
```

#### `save_to_csv(df, ticker, data_dir)`

Saves the DataFrame to `data/raw/<TICKER>.csv`.

```python
save_to_csv(df, "RELIANCE.NS")
```

#### `load_data(ticker, data_dir, price_col)`

Loads a saved CSV and returns the adjusted close `pd.Series`.

```python
series = load_data("RELIANCE.NS")
```

#### `download_all_nifty50(tickers, start_date, end_date, data_dir)`

Downloads and saves all 50 tickers in a single call.

```python
results = download_all_nifty50()
```

#### `build_aligned_price_matrix(tickers, data_dir, price_col, fill_method, min_periods)`

Returns a `pd.DataFrame` with dates as rows and tickers as columns.

```python
matrix = build_aligned_price_matrix()
print(matrix.shape)   # (≈504, 50)
```

---

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/Jalagamdolu/Jalagamdolu-Statistical-Arbitrage-Pairs-Trading-Engine.git
cd Jalagamdolu-Statistical-Arbitrage-Pairs-Trading-Engine
```

### 2. Create and activate a virtual environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run Phase 1

**Option A — Run as a script (downloads all 50 tickers)**

```bash
python -m phase1_data_collection.data_collector
```

**Option B — CLI with custom options**

```bash
# Custom date range
python -m phase1_data_collection.data_collector --start 2023-01-01 --end 2024-12-31

# Download a subset only
python -m phase1_data_collection.data_collector --tickers RELIANCE.NS TCS.NS INFY.NS

# Custom output directory
python -m phase1_data_collection.data_collector --data-dir /path/to/output
```

**Option C — Import as a library**

```python
from phase1_data_collection import download_all_nifty50, build_aligned_price_matrix

# Download everything
results = download_all_nifty50()

# Build the aligned matrix
matrix = build_aligned_price_matrix()
print(matrix.tail())
```

---

## Output Files

| File | Description |
|---|---|
| `data/raw/<TICKER>.NS.csv` | Per-ticker OHLCV CSV with adjusted prices |
| `data/aligned_prices.csv` | Wide-format matrix: dates × tickers (adjusted close) |

Each per-ticker CSV contains:

```
Date,Open,High,Low,Close,Volume
2023-06-19,2432.50,2450.00,2415.30,2441.70,4523100
...
```

---

## Missing Value Strategy

| Scenario | Handling |
|---|---|
| Isolated NaN (holiday / no trade) | Forward-fill (up to 5 consecutive days) |
| Leading NaNs (stock listed mid-window) | Back-fill (up to 5 days) |
| Ticker returns empty DataFrame | Skipped; warning logged |
| Ticker has < 400 valid rows | Excluded from aligned matrix |

---

## NIFTY 50 Tickers (Yahoo Finance format)

```
ADANIENT.NS   ADANIPORTS.NS  APOLLOHOSP.NS  ASIANPAINT.NS  AXISBANK.NS
BAJAJ-AUTO.NS  BAJAJFINSV.NS  BAJFINANCE.NS  BHARTIARTL.NS  BPCL.NS
BRITANNIA.NS   CIPLA.NS       COALINDIA.NS   DIVISLAB.NS    DRREDDY.NS
EICHERMOT.NS   GRASIM.NS      HCLTECH.NS     HDFC.NS        HDFCBANK.NS
HDFCLIFE.NS    HEROMOTOCO.NS  HINDALCO.NS    HINDUNILVR.NS  ICICIBANK.NS
INDUSINDBK.NS  INFY.NS        ITC.NS         JSWSTEEL.NS    KOTAKBANK.NS
LT.NS          M&M.NS         MARUTI.NS      NESTLEIND.NS   NTPC.NS
ONGC.NS        POWERGRID.NS   RELIANCE.NS    SBILIFE.NS     SBIN.NS
SUNPHARMA.NS   TATAMOTORS.NS  TATASTEEL.NS   TCS.NS         TECHM.NS
TITAN.NS       ULTRACEMCO.NS  UPL.NS         WIPRO.NS       ZOMATO.NS
```

---

## Requirements

| Package | Min Version | Purpose |
|---|---|---|
| `pandas` | 2.0.0 | DataFrame operations |
| `numpy` | 1.26.0 | Numerical computations |
| `yfinance` | 0.2.40 | Market data download |
| `requests` | 2.31.0 | HTTP client |
| `requests-cache` | 1.1.0 | Caching for repeated calls |
| `tqdm` | 4.66.0 | Progress bars |

---

## Roadmap

- **Phase 1** ✅ Data Collection & Alignment  
- **Phase 2** 🔜 Cointegration Analysis & Pair Selection  
- **Phase 3** 🔜 Signal Generation (z-score based)  
- **Phase 4** 🔜 Backtesting Engine  
- **Phase 5** 🔜 Performance Analytics & Reporting  

---

## License

MIT © Jalagamdolu