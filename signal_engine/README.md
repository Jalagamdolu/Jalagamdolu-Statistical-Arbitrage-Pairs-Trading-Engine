# Signal Engine — C++17

> **Phase 3 (C++) — Signal Generation**  
> Part of the Statistical Arbitrage Pairs Trading Engine for NIFTY 50 stocks.

A self-contained C++17 signal engine that reads the CSV outputs produced by the
Python Phase 1/2 pipeline, computes rolling statistics, Z-scores and
BUY/SELL/HOLD signals for every cointegrated pair.

---

## Architecture

```
signal_engine/
├── include/
│   ├── types.hpp           # PriceRecord, PairInfo, SpreadRow, SignalSummary, Signal enum
│   ├── csv_parser.hpp      # CSV reader (price CSVs + cointegration_results.csv)
│   ├── rolling_stats.hpp   # rolling_mean, rolling_std, compute_spread, compute_zscore
│   └── signal_generator.hpp# generate_signals, generate_positions, compute_summary
├── src/
│   └── main.cpp            # Orchestrator + CLI + CSV writers
├── CMakeLists.txt
├── build.bat               # Windows one-click build
└── README.md
```

**All code is header-only libraries + one TU (`main.cpp`).  
Zero external dependencies — STL and `<filesystem>` only.**

---

## Signal Logic

### Spread Construction

```
spread_t = log(P_A,t) − hedge_ratio × log(P_B,t)
```

`hedge_ratio` is read directly from the Phase 2 `cointegration_results.csv`.

### Rolling Statistics

| Statistic | Formula |
|---|---|
| Rolling Mean μ_t | Sliding-window arithmetic mean over the last `W` days |
| Rolling Std σ_t | Sample std deviation (Bessel-corrected, ddof=1) |
| Z-score Z_t | `(spread_t − μ_t) / σ_t` |

### Signal Rules

| Z-score | Stateless signal | Interpretation |
|---|---|---|
| Z < −entry_z | **BUY** | Spread is cheap → buy A, sell B |
| Z > +entry_z | **SELL** | Spread is expensive → sell A, buy B |
| otherwise | **HOLD** | No actionable signal |

Default `entry_z = 2.0` (±2 standard deviations).

### Position Tracking (stateful)

The engine also emits an integer `Position` column (+1 / 0 / −1) that tracks open
positions:

| Condition | Action |
|---|---|
| Flat + Z < −entry_z | Open **long** (+1) |
| Flat + Z > +entry_z | Open **short** (−1) |
| Long + Z > −exit_z | **Close** long → flat |
| Short + Z < exit_z | **Close** short → flat |

Default `exit_z = 0.5`.

---

## Build

### Prerequisites

One of:
- **MinGW-w64 / g++** (recommended for Windows)  `winget install mingw`
- **MSVC** (Visual Studio 2019+ or Build Tools)
- **CMake 3.16+** (auto-detects available compiler)

### Option A — One-click Windows build

```cmd
cd signal_engine
build.bat
```

Tries `g++` → `cl` → `cmake` in order. Produces `signal_engine.exe`.

### Option B — Manual g++

```bash
cd signal_engine
g++ -std=c++17 -O2 -Wall -Iinclude src/main.cpp -o signal_engine.exe
```

### Option C — CMake

```bash
cd signal_engine
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
```

---

## Run

Always run from the **project root** (where `data/` and `results/` live):

```bash
# Default: process cointegrated pairs, window=30, entry_z=2.0, exit_z=0.5
signal_engine\signal_engine.exe

# Custom parameters
signal_engine\signal_engine.exe \
    --window 20 \
    --entry-z 1.5 \
    --exit-z 0.3

# Process ALL 14 candidate pairs (including non-cointegrated)
signal_engine\signal_engine.exe --all-pairs

# Verbose mode: prints last 10 rows per pair to console
signal_engine\signal_engine.exe --verbose

# Custom paths
signal_engine\signal_engine.exe \
    --data-dir   data/raw \
    --pairs-file results/phase2/cointegration_results.csv \
    --output-dir results/signals
```

---

## Output Files

All written to `results/signals/` (relative to project root):

### `rankXX_A_B_signals.csv`

One file per processed pair.

| Column | Description |
|---|---|
| `Date` | Trading date |
| `PriceA` | Adjusted close of ticker A |
| `PriceB` | Adjusted close of ticker B |
| `Spread` | `log(P_A) − hedge_ratio × log(P_B)` |
| `RollingMean` | `W`-day rolling mean of spread (NaN during warm-up) |
| `RollingStd` | `W`-day rolling sample σ of spread |
| `ZScore` | `(Spread − RollingMean) / RollingStd` |
| `Signal` | `BUY` / `SELL` / `HOLD` |
| `Position` | Stateful position: `+1` long / `0` flat / `-1` short |

### `summary.csv`

| Column | Description |
|---|---|
| `ticker_a`, `ticker_b` | Pair tickers |
| `total_rows` | Number of data rows |
| `buy_signals` | Count of BUY rows |
| `sell_signals` | Count of SELL rows |
| `hold_signals` | Count of HOLD rows |
| `mean_z_score` | Mean Z-score over rolling period |
| `min_z_score` | Minimum Z-score |
| `max_z_score` | Maximum Z-score |

---

## Options Reference

| Option | Default | Description |
|---|---|---|
| `--data-dir` | `data/raw` | Directory containing per-ticker CSVs |
| `--pairs-file` | `results/phase2/cointegration_results.csv` | Phase 2 pairs CSV |
| `--output-dir` | `results/signals` | Output directory |
| `--window` | `30` | Rolling window (trading days) |
| `--entry-z` | `2.0` | Z-score threshold to open a position |
| `--exit-z` | `0.5` | Z-score threshold to close a position |
| `--all-pairs` | off | Process all pairs, not just cointegrated ones |
| `--verbose` | off | Print last 10 rows per pair to stdout |
| `--help` | — | Show usage |

---

## Implementation Notes

### Why log-prices for the spread?

Log-price differences are approximately equal to percentage returns and are
scale-invariant — essential when ticker A and ticker B have different price
levels (e.g., JSWSTEEL ≈ ₹900 vs TATASTEEL ≈ ₹130).

### Numerical stability of rolling_std

`rolling_std` uses a two-pass algorithm (compute mean first, then variance) to
avoid catastrophic cancellation in the naive one-pass Σx² − (Σx)²/n formula.
Bessel's correction (ddof=1) gives an unbiased estimator of population σ.

### Position exit logic

Positions are closed when the Z-score reverts through `exit_z` (default ±0.5),
not at zero. This is standard practice to avoid whipsaw from crossing zero
repeatedly in a low-volatility period.

---

## Dependencies

| Component | Standard |
|---|---|
| Containers | `<vector>`, `<string>`, `<unordered_map>` |
| File I/O | `<fstream>`, `<filesystem>` |
| Math | `<cmath>` |
| Output | `<iostream>`, `<iomanip>`, `<sstream>` |

**No third-party libraries required.**
