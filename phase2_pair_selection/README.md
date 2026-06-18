# Phase 2 – Pair Selection & Cointegration Analysis

> Part of the **Statistical Arbitrage Pairs Trading Engine** for NIFTY 50 stocks.

Phase 2 consumes the aligned price matrix produced by Phase 1 and identifies
the best cointegrated stock pairs for statistical-arbitrage trading.

---

## What Phase 2 Does

| Step | What happens |
|---|---|
| **Load** | Reads `data/aligned_prices.csv` (output of Phase 1). |
| **Correlation** | Computes Pearson correlation of log-returns; filters pairs above threshold. |
| **Cointegration** | Runs the Engle-Granger test (`statsmodels.tsa.stattools.coint`) on every candidate pair. |
| **Rank** | Ranks pairs by cointegration p-value (ascending = best first). |
| **Save** | Writes `correlation_matrix.csv`, `cointegration_results.csv`, `top_pairs.csv` to `results/phase2/`. |
| **Visualise** | Generates 4+ PNG plots in `results/phase2/plots/`. |

---

## Project Structure

```
phase2_pair_selection/
├── __init__.py          # Public API exports
├── __main__.py          # python -m phase2_pair_selection entry-point
└── pair_selector.py     # All functions
results/
└── phase2/
    ├── correlation_matrix.csv
    ├── cointegration_results.csv
    ├── top_pairs.csv
    └── plots/
        ├── correlation_heatmap.png
        ├── cointegration_pvalues.png
        ├── correlation_distribution.png
        ├── rank01_<A>_<B>_spread.png
        └── ...
```

---

## Quick Start

### Prerequisites

Run Phase 1 first to download data:

```bash
python -m phase1_data_collection
```

### Install Phase 2 dependencies

```bash
pip install -r requirements.txt
```

### Run Phase 2

```bash
# Default settings (correlation ≥ 0.60, p-value ≤ 0.05, top 20 pairs, 5 spread plots)
python -m phase2_pair_selection

# Custom settings
python -m phase2_pair_selection \
    --min-correlation 0.65 \
    --significance 0.05 \
    --top-n 30 \
    --spread-plots 10
```

---

## Public API

```python
from phase2_pair_selection import (
    load_aligned_prices,
    compute_correlation_matrix,
    get_top_correlated_pairs,
    run_cointegration_tests,
    rank_pairs,
    save_results,
    plot_correlation_heatmap,
    plot_cointegration_pvalues,
    plot_top_pairs_spreads,
    run_phase2,          # convenience: runs all steps
)
```

### Individual function usage

```python
from phase2_pair_selection import run_phase2

# Run everything with defaults
results = run_phase2()

# Access results programmatically
corr_matrix  = results["corr_matrix"]   # pd.DataFrame
coint_df     = results["coint_df"]      # pd.DataFrame – all tested pairs
top_pairs    = results["top_pairs"]     # pd.DataFrame – ranked top-N
```

---

## Theory

### Why Cointegration (not just Correlation)?

Two stocks can be highly correlated yet diverge permanently over time (spurious
regression).  **Cointegration** checks whether a linear combination of their
log-prices is **stationary** — i.e., the spread has a constant long-run mean
it reverts to.  This is a necessary condition for pairs trading profitability.

### Engle-Granger Test

For each candidate pair (A, B):

1. Regress log(P_A) on log(P_B):  `log(P_A) = α + β·log(P_B) + ε`
2. Apply the **Augmented Dickey-Fuller** test to the residuals `ε`.
3. A small p-value (< 0.05) rejects the unit-root null → the residuals are
   stationary → the pair is cointegrated.

The **hedge ratio β** is used to construct the spread in Phase 3.

### Hedge Ratio

```
hedge_ratio = Cov(log P_A, log P_B) / Var(log P_B)
spread      = log(P_A) − hedge_ratio × log(P_B)
```

---

## Output Files

### `correlation_matrix.csv`

N × N Pearson correlation matrix of log-returns.

### `cointegration_results.csv`

| Column | Description |
|---|---|
| `ticker_a`, `ticker_b` | Pair symbols |
| `correlation` | Pearson correlation of log-returns |
| `coint_t_stat` | Engle-Granger test statistic |
| `p_value` | p-value (lower = more cointegrated) |
| `crit_value_1/5/10pct` | Critical values at 1%, 5%, 10% |
| `is_cointegrated` | True if p-value < significance level |
| `hedge_ratio` | OLS β for spread construction |
| `n_observations` | Common trading days used |

### `top_pairs.csv`

Top-N pairs sorted by p-value, with a 1-based rank index.

---

## Visualisations

| Plot | Description |
|---|---|
| `correlation_heatmap.png` | Lower-triangle heatmap of all pairwise correlations |
| `correlation_distribution.png` | Histogram of pairwise correlations with threshold marker |
| `cointegration_pvalues.png` | Horizontal bar chart of top pairs by p-value |
| `rankXX_A_B_spread.png` | Normalised prices + spread ± σ bands for each top pair |

---

## Parameters

| Parameter | Default | Description |
|---|---|---|
| `--min-correlation` | `0.60` | Minimum \|Pearson correlation\| to shortlist a pair |
| `--significance` | `0.05` | p-value threshold for the `is_cointegrated` flag |
| `--top-n` | `20` | Number of pairs to rank and save |
| `--spread-plots` | `5` | Number of individual spread plots to generate |
| `--prices` | `data/aligned_prices.csv` | Override input path |
| `--results-dir` | `results/phase2/` | Override output directory |
| `--plots-dir` | `results/phase2/plots/` | Override plots directory |
