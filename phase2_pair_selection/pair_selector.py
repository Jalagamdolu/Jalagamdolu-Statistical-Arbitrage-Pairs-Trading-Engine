"""
Phase 2 – Pair Selection Module
Statistical Arbitrage Pairs Trading Engine

Workflow
--------
1. Load the aligned price matrix produced by Phase 1.
2. Compute Pearson correlation on log-returns.
3. Identify candidate pairs above a correlation threshold.
4. Run the Engle-Granger cointegration test on every candidate pair.
5. Rank pairs by cointegration p-value (ascending = most cointegrated first).
6. Persist results (correlation matrix, full cointegration table, top-N pairs).
7. Generate visualisations: heatmap, p-value bar chart, spread plots.
"""

from __future__ import annotations

import itertools
import logging
from pathlib import Path
from typing import Optional

import matplotlib
matplotlib.use("Agg")          # non-interactive backend – safe for scripts
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns
from statsmodels.tsa.stattools import coint

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default paths  (project-root relative)
# ---------------------------------------------------------------------------
_THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT: Path = _THIS_DIR.parent
ALIGNED_PRICES_PATH: Path = PROJECT_ROOT / "data" / "aligned_prices.csv"
RESULTS_DIR: Path = PROJECT_ROOT / "results" / "phase2"
PLOTS_DIR: Path = RESULTS_DIR / "plots"

# ---------------------------------------------------------------------------
# Plot styling
# ---------------------------------------------------------------------------
plt.rcParams.update(
    {
        "figure.facecolor": "#0d1117",
        "axes.facecolor": "#161b22",
        "axes.edgecolor": "#30363d",
        "axes.labelcolor": "#c9d1d9",
        "axes.titlecolor": "#f0f6fc",
        "xtick.color": "#8b949e",
        "ytick.color": "#8b949e",
        "text.color": "#c9d1d9",
        "grid.color": "#21262d",
        "grid.linestyle": "--",
        "grid.linewidth": 0.5,
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "figure.titlesize": 15,
        "figure.titleweight": "bold",
    }
)

_ACCENT = "#58a6ff"       # blue highlight
_GOOD   = "#3fb950"       # green – significant cointegration
_WARN   = "#d29922"       # yellow – borderline
_BAD    = "#f85149"       # red – not significant


# ===========================================================================
# 1. Data loading
# ===========================================================================

def load_aligned_prices(
    path: Path = ALIGNED_PRICES_PATH,
    min_valid_frac: float = 0.9,
) -> pd.DataFrame:
    """
    Load the aligned price matrix from a CSV file.

    Parameters
    ----------
    path            : Path  – CSV written by Phase 1's build_aligned_price_matrix().
    min_valid_frac  : float – Drop columns with fewer than this fraction of
                              non-NaN values.  Defaults to 0.90.

    Returns
    -------
    pd.DataFrame  – Rows = dates, columns = ticker symbols.

    Raises
    ------
    FileNotFoundError  – If *path* does not exist.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"Aligned price matrix not found at {path}.\n"
            "Run Phase 1 first:  python -m phase1_data_collection"
        )

    df = pd.read_csv(path, index_col="Date", parse_dates=True)
    df.index = pd.to_datetime(df.index)
    df.sort_index(inplace=True)

    # Drop tickers that are too sparse
    valid_frac = df.notna().mean()
    sparse = valid_frac[valid_frac < min_valid_frac].index.tolist()
    if sparse:
        logger.warning("Dropping %d sparse tickers: %s", len(sparse), sparse)
        df.drop(columns=sparse, inplace=True)

    logger.info(
        "Loaded price matrix: %d dates × %d tickers  (%s → %s)",
        len(df),
        df.shape[1],
        df.index[0].date(),
        df.index[-1].date(),
    )
    return df


# ===========================================================================
# 2. Correlation matrix
# ===========================================================================

def compute_correlation_matrix(
    price_matrix: pd.DataFrame,
    method: str = "pearson",
) -> pd.DataFrame:
    """
    Compute pairwise correlation of *log returns*.

    Computing correlation on log-returns (rather than raw prices) removes the
    trend component and gives a stationary measure of co-movement.

    Parameters
    ----------
    price_matrix : pd.DataFrame – Aligned adjusted-close prices.
    method       : str          – "pearson" | "spearman" | "kendall".

    Returns
    -------
    pd.DataFrame  – N×N symmetric correlation matrix.
    """
    log_returns = np.log(price_matrix / price_matrix.shift(1)).dropna()
    corr = log_returns.corr(method=method)
    logger.info("Correlation matrix computed (%d × %d).", *corr.shape)
    return corr


def get_top_correlated_pairs(
    corr_matrix: pd.DataFrame,
    min_correlation: float = 0.70,
    top_n: Optional[int] = None,
) -> pd.DataFrame:
    """
    Extract unique pairs from the upper triangle of the correlation matrix
    that exceed *min_correlation*.

    Parameters
    ----------
    corr_matrix     : pd.DataFrame – Output of compute_correlation_matrix().
    min_correlation : float        – Minimum |correlation| threshold.
    top_n           : int | None   – If set, return only the top-N pairs.

    Returns
    -------
    pd.DataFrame  columns = ["ticker_a", "ticker_b", "correlation"]
                  sorted by correlation descending.
    """
    tickers = corr_matrix.columns.tolist()
    rows: list[dict] = []

    for i, j in itertools.combinations(range(len(tickers)), 2):
        corr_val = corr_matrix.iloc[i, j]
        if abs(corr_val) >= min_correlation:
            rows.append(
                {
                    "ticker_a": tickers[i],
                    "ticker_b": tickers[j],
                    "correlation": round(corr_val, 6),
                }
            )

    df = (
        pd.DataFrame(rows)
        .sort_values("correlation", ascending=False)
        .reset_index(drop=True)
    )

    if top_n is not None:
        df = df.head(top_n)

    logger.info(
        "Found %d pairs with |correlation| ≥ %.2f.", len(df), min_correlation
    )
    return df


# ===========================================================================
# 3. Cointegration testing
# ===========================================================================

def run_cointegration_tests(
    price_matrix: pd.DataFrame,
    candidate_pairs: pd.DataFrame,
    significance_level: float = 0.05,
) -> pd.DataFrame:
    """
    Run the Engle-Granger cointegration test for every pair in *candidate_pairs*.

    The test checks whether a linear combination of two non-stationary I(1)
    price series is itself stationary (i.e., the pair shares a long-run
    equilibrium).

    Parameters
    ----------
    price_matrix      : pd.DataFrame – Aligned price matrix.
    candidate_pairs   : pd.DataFrame – Output of get_top_correlated_pairs().
    significance_level: float        – Threshold for the 'is_cointegrated' flag.

    Returns
    -------
    pd.DataFrame  columns:
        ticker_a, ticker_b, correlation,
        coint_t_stat,  p_value,
        crit_value_1pct, crit_value_5pct, crit_value_10pct,
        is_cointegrated, hedge_ratio
    """
    if candidate_pairs.empty:
        logger.warning("No candidate pairs supplied – nothing to test.")
        return pd.DataFrame()

    results: list[dict] = []
    total = len(candidate_pairs)

    for idx, row in candidate_pairs.iterrows():
        ta, tb = row["ticker_a"], row["ticker_b"]

        # Align and drop NaNs for this pair only
        pair_df = price_matrix[[ta, tb]].dropna()
        if len(pair_df) < 60:
            logger.warning(
                "Skipping %s/%s – fewer than 60 common observations.", ta, tb
            )
            continue

        y1, y2 = pair_df[ta].values, pair_df[tb].values

        try:
            t_stat, p_value, crit_vals = coint(y1, y2, trend="c")
        except Exception as exc:
            logger.error("Cointegration test failed for %s/%s: %s", ta, tb, exc)
            continue

        # Compute OLS hedge ratio  β = cov(y1,y2) / var(y2)
        hedge_ratio = float(np.cov(y1, y2)[0, 1] / np.var(y2))

        results.append(
            {
                "ticker_a": ta,
                "ticker_b": tb,
                "correlation": round(row["correlation"], 6),
                "coint_t_stat": round(t_stat, 6),
                "p_value": round(p_value, 6),
                "crit_value_1pct": round(crit_vals[0], 4),
                "crit_value_5pct": round(crit_vals[1], 4),
                "crit_value_10pct": round(crit_vals[2], 4),
                "is_cointegrated": p_value < significance_level,
                "hedge_ratio": round(hedge_ratio, 6),
                "n_observations": len(pair_df),
            }
        )

        if (idx + 1) % 50 == 0 or (idx + 1) == total:
            logger.info("  Tested %d / %d pairs …", idx + 1, total)

    coint_df = (
        pd.DataFrame(results)
        .sort_values("p_value", ascending=True)
        .reset_index(drop=True)
    )

    n_coint = coint_df["is_cointegrated"].sum()
    logger.info(
        "Cointegration tests done.  %d / %d pairs cointegrated at %.0f%% level.",
        n_coint,
        len(coint_df),
        significance_level * 100,
    )
    return coint_df


# ===========================================================================
# 4. Ranking helper
# ===========================================================================

def rank_pairs(
    coint_df: pd.DataFrame,
    top_n: int = 20,
) -> pd.DataFrame:
    """
    Return the top-N cointegrated pairs, ranked by p-value ascending.

    Pairs that fail the cointegration test entirely are listed at the bottom
    with a note, giving a complete league-table view.
    """
    ranked = coint_df.sort_values("p_value", ascending=True).reset_index(drop=True)
    ranked.index = ranked.index + 1          # 1-based rank
    ranked.index.name = "rank"
    return ranked.head(top_n)


# ===========================================================================
# 5. Persistence
# ===========================================================================

def save_results(
    corr_matrix: pd.DataFrame,
    coint_df: pd.DataFrame,
    top_pairs: pd.DataFrame,
    results_dir: Path = RESULTS_DIR,
) -> dict[str, Path]:
    """
    Save all Phase 2 outputs to *results_dir*.

    Returns
    -------
    dict[str, Path]  – Mapping of output name → file path.
    """
    results_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    # Correlation matrix
    corr_path = results_dir / "correlation_matrix.csv"
    corr_matrix.to_csv(corr_path)
    paths["correlation_matrix"] = corr_path
    logger.info("  💾 Correlation matrix  → %s", corr_path)

    # Full cointegration results
    coint_path = results_dir / "cointegration_results.csv"
    coint_df.to_csv(coint_path, index=False)
    paths["cointegration_results"] = coint_path
    logger.info("  💾 Cointegration table → %s", coint_path)

    # Top ranked pairs
    top_path = results_dir / "top_pairs.csv"
    top_pairs.to_csv(top_path, index=True)
    paths["top_pairs"] = top_path
    logger.info("  💾 Top pairs           → %s", top_path)

    return paths


# ===========================================================================
# 6. Visualisations
# ===========================================================================

def plot_correlation_heatmap(
    corr_matrix: pd.DataFrame,
    plots_dir: Path = PLOTS_DIR,
    max_tickers: int = 30,
) -> Path:
    """
    Plot a styled correlation heatmap and save it as a PNG.

    If more than *max_tickers* are present, only the first *max_tickers* are
    shown so the labels stay readable.
    """
    plots_dir.mkdir(parents=True, exist_ok=True)

    # Optionally trim to keep the heatmap readable
    if corr_matrix.shape[0] > max_tickers:
        logger.info(
            "Heatmap: showing first %d of %d tickers for readability.",
            max_tickers,
            corr_matrix.shape[0],
        )
        cm = corr_matrix.iloc[:max_tickers, :max_tickers]
    else:
        cm = corr_matrix

    n = len(cm)
    fig_size = max(12, n * 0.5)
    fig, ax = plt.subplots(figsize=(fig_size, fig_size * 0.85))
    fig.patch.set_facecolor("#0d1117")

    # Custom diverging palette: red → white → blue
    cmap = sns.diverging_palette(10, 220, s=80, l=55, n=256, as_cmap=True)

    mask = np.triu(np.ones_like(cm, dtype=bool), k=1)   # show lower triangle

    sns.heatmap(
        cm,
        mask=mask,
        cmap=cmap,
        vmin=-1,
        vmax=1,
        center=0,
        annot=n <= 20,          # show numbers only when readable
        fmt=".2f",
        annot_kws={"size": 7},
        linewidths=0.4,
        linecolor="#21262d",
        ax=ax,
        cbar_kws={"shrink": 0.6, "label": "Pearson correlation (log-returns)"},
    )

    # Colour-bar styling
    cbar = ax.collections[0].colorbar
    cbar.ax.yaxis.label.set_color("#c9d1d9")
    cbar.ax.tick_params(colors="#8b949e")

    ax.set_title(
        "NIFTY 50  –  Log-Return Correlation Matrix", pad=16, fontsize=14
    )
    tick_labels = [t.replace(".NS", "") for t in cm.columns]
    ax.set_xticklabels(tick_labels, rotation=45, ha="right", fontsize=8)
    ax.set_yticklabels(tick_labels, rotation=0, fontsize=8)

    fig.tight_layout()
    out_path = plots_dir / "correlation_heatmap.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    logger.info("  📊 Correlation heatmap  → %s", out_path)
    return out_path


def plot_cointegration_pvalues(
    coint_df: pd.DataFrame,
    plots_dir: Path = PLOTS_DIR,
    top_n: int = 30,
) -> Path:
    """
    Horizontal bar chart of the top-N pairs ranked by cointegration p-value.
    """
    plots_dir.mkdir(parents=True, exist_ok=True)

    df = coint_df.head(top_n).copy()
    df["pair_label"] = (
        df["ticker_a"].str.replace(".NS", "", regex=False)
        + "  /  "
        + df["ticker_b"].str.replace(".NS", "", regex=False)
    )
    # Reverse so the best pair sits at the top
    df = df.iloc[::-1].reset_index(drop=True)

    bar_colors = [
        _GOOD if p < 0.05 else (_WARN if p < 0.10 else _BAD)
        for p in df["p_value"]
    ]

    fig, ax = plt.subplots(figsize=(11, max(6, len(df) * 0.38)))
    fig.patch.set_facecolor("#0d1117")

    bars = ax.barh(df["pair_label"], df["p_value"], color=bar_colors, height=0.65)

    # Significance lines
    ax.axvline(0.05, color=_GOOD, linewidth=1.2, linestyle="--", label="5% threshold")
    ax.axvline(0.10, color=_WARN, linewidth=1.0, linestyle=":",  label="10% threshold")

    # Value labels
    for bar, p in zip(bars, df["p_value"]):
        ax.text(
            bar.get_width() + 0.003, bar.get_y() + bar.get_height() / 2,
            f"{p:.4f}", va="center", fontsize=8, color="#c9d1d9",
        )

    ax.set_xlabel("Engle-Granger p-value  (lower = more cointegrated)", labelpad=8)
    ax.set_title(
        f"Top {top_n} Candidate Pairs – Cointegration p-values", pad=12
    )
    ax.legend(loc="lower right", framealpha=0.2, fontsize=9)
    ax.set_xlim(0, max(df["p_value"].max() * 1.15, 0.12))
    ax.xaxis.set_major_formatter(mticker.FormatStrFormatter("%.3f"))
    ax.grid(axis="x")

    fig.tight_layout()
    out_path = plots_dir / "cointegration_pvalues.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    logger.info("  📊 Cointegration p-values → %s", out_path)
    return out_path


def plot_pair_spread(
    price_matrix: pd.DataFrame,
    ticker_a: str,
    ticker_b: str,
    hedge_ratio: float,
    plots_dir: Path = PLOTS_DIR,
    rank: int = 1,
) -> Path:
    """
    Plot normalised price series and the residual spread for a single pair.

    The spread is:  spread = log(P_a) - hedge_ratio * log(P_b)
    The shaded band marks ±1 standard deviation of the spread.
    """
    plots_dir.mkdir(parents=True, exist_ok=True)

    pair_df = price_matrix[[ticker_a, ticker_b]].dropna()
    log_a = np.log(pair_df[ticker_a])
    log_b = np.log(pair_df[ticker_b])
    spread = log_a - hedge_ratio * log_b

    label_a = ticker_a.replace(".NS", "")
    label_b = ticker_b.replace(".NS", "")

    # Normalise prices to 100 at start for visual comparison
    norm_a = pair_df[ticker_a] / pair_df[ticker_a].iloc[0] * 100
    norm_b = pair_df[ticker_b] / pair_df[ticker_b].iloc[0] * 100

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(13, 8), gridspec_kw={"height_ratios": [1.4, 1]}
    )
    fig.patch.set_facecolor("#0d1117")
    fig.suptitle(
        f"Rank #{rank}  –  {label_a}  /  {label_b}  Pair Analysis",
        y=0.98, fontsize=13,
    )

    # --- Top panel: normalised prices ---
    ax1.plot(norm_a.index, norm_a.values, color=_ACCENT, linewidth=1.3, label=label_a)
    ax1.plot(norm_b.index, norm_b.values, color="#ff7b72", linewidth=1.3, label=label_b)
    ax1.set_ylabel("Normalised Price (base = 100)")
    ax1.legend(loc="upper left", framealpha=0.2)
    ax1.set_title("Normalised Price Series", fontsize=10, pad=6)
    ax1.grid(True)
    ax1.tick_params(labelbottom=False)

    # --- Bottom panel: spread ---
    mu, sigma = spread.mean(), spread.std()
    ax2.plot(spread.index, spread.values, color=_ACCENT, linewidth=1.0, label="Spread")
    ax2.axhline(mu, color="white", linewidth=0.8, linestyle="--", label="Mean")
    ax2.fill_between(
        spread.index,
        mu - sigma, mu + sigma,
        color=_ACCENT, alpha=0.12, label="±1σ",
    )
    ax2.fill_between(
        spread.index,
        mu - 2 * sigma, mu + 2 * sigma,
        color=_ACCENT, alpha=0.06, label="±2σ",
    )
    ax2.set_ylabel(f"Spread  [log({label_a}) − {hedge_ratio:.3f}×log({label_b})]")
    ax2.set_xlabel("Date")
    ax2.legend(loc="upper left", framealpha=0.2, fontsize=8)
    ax2.set_title("Cointegration Spread", fontsize=10, pad=6)
    ax2.grid(True)

    fig.tight_layout(rect=[0, 0, 1, 0.97])
    safe_name = f"rank{rank:02d}_{label_a}_{label_b}_spread.png"
    out_path = plots_dir / safe_name
    fig.savefig(out_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    logger.info("  📊 Spread plot          → %s", out_path)
    return out_path


def plot_top_pairs_spreads(
    price_matrix: pd.DataFrame,
    coint_df: pd.DataFrame,
    plots_dir: Path = PLOTS_DIR,
    top_n: int = 5,
) -> list[Path]:
    """Generate spread plots for the top-N cointegrated pairs."""
    cointegrated = coint_df[coint_df["is_cointegrated"]].head(top_n)
    if cointegrated.empty:
        logger.warning(
            "No cointegrated pairs at 5%% – plotting top-%d by p-value instead.", top_n
        )
        cointegrated = coint_df.head(top_n)

    paths: list[Path] = []
    for rank, (_, row) in enumerate(cointegrated.iterrows(), start=1):
        p = plot_pair_spread(
            price_matrix,
            ticker_a=row["ticker_a"],
            ticker_b=row["ticker_b"],
            hedge_ratio=row["hedge_ratio"],
            plots_dir=plots_dir,
            rank=rank,
        )
        paths.append(p)
    return paths


def plot_correlation_distribution(
    corr_matrix: pd.DataFrame,
    plots_dir: Path = PLOTS_DIR,
) -> Path:
    """Histogram of all unique pair correlations."""
    plots_dir.mkdir(parents=True, exist_ok=True)

    # Extract upper triangle (excluding diagonal)
    upper = corr_matrix.where(
        np.triu(np.ones(corr_matrix.shape, dtype=bool), k=1)
    ).stack()

    fig, ax = plt.subplots(figsize=(10, 5))
    fig.patch.set_facecolor("#0d1117")

    ax.hist(upper.values, bins=40, color=_ACCENT, alpha=0.75, edgecolor="#21262d")
    ax.axvline(0.70, color=_GOOD, linewidth=1.5, linestyle="--", label="Threshold 0.70")
    ax.axvline(upper.mean(), color=_WARN, linewidth=1.2, linestyle=":",
               label=f"Mean {upper.mean():.3f}")
    ax.set_xlabel("Pearson Correlation")
    ax.set_ylabel("Pair Count")
    ax.set_title("Distribution of Pairwise Correlations  (all NIFTY 50 pairs)")
    ax.legend(framealpha=0.2, fontsize=9)
    ax.grid(True)

    fig.tight_layout()
    out_path = plots_dir / "correlation_distribution.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    logger.info("  📊 Correlation distribution → %s", out_path)
    return out_path


# ===========================================================================
# 7. High-level runner
# ===========================================================================

def run_phase2(
    aligned_prices_path: Path = ALIGNED_PRICES_PATH,
    results_dir: Path = RESULTS_DIR,
    plots_dir: Path = PLOTS_DIR,
    min_correlation: float = 0.60,
    significance_level: float = 0.05,
    top_n_pairs: int = 20,
    spread_plots: int = 5,
) -> dict:
    """
    Execute the full Phase 2 pipeline.

    Parameters
    ----------
    aligned_prices_path : Path  – Path to aligned_prices.csv from Phase 1.
    results_dir         : Path  – Directory for CSV outputs.
    plots_dir           : Path  – Directory for PNG plots.
    min_correlation     : float – Minimum |correlation| for candidate pairs.
    significance_level  : float – p-value threshold for cointegration.
    top_n_pairs         : int   – Number of pairs to rank and save.
    spread_plots        : int   – Number of spread plots to generate.

    Returns
    -------
    dict with keys: price_matrix, corr_matrix, coint_df, top_pairs, file_paths
    """
    logger.info("=" * 60)
    logger.info("Phase 2 – Pair Selection  START")
    logger.info("=" * 60)

    # Step 1: Load data
    price_matrix = load_aligned_prices(aligned_prices_path)

    # Step 2: Correlation
    logger.info("\n[Step 2] Computing correlation matrix …")
    corr_matrix = compute_correlation_matrix(price_matrix)
    candidate_pairs = get_top_correlated_pairs(corr_matrix, min_correlation=min_correlation)

    if candidate_pairs.empty:
        logger.warning(
            "No pairs above correlation threshold %.2f.  "
            "Try lowering --min-correlation.",
            min_correlation,
        )
        return {}

    # Step 3: Cointegration
    logger.info("\n[Step 3] Running cointegration tests on %d pairs …", len(candidate_pairs))
    coint_df = run_cointegration_tests(
        price_matrix, candidate_pairs, significance_level=significance_level
    )

    # Step 4: Rank
    logger.info("\n[Step 4] Ranking pairs …")
    top_pairs = rank_pairs(coint_df, top_n=top_n_pairs)

    # Print summary table
    display_cols = ["ticker_a", "ticker_b", "correlation", "p_value", "is_cointegrated"]
    print("\n" + "=" * 70)
    print(f"  TOP {top_n_pairs} PAIRS  (ranked by cointegration p-value)")
    print("=" * 70)
    print(top_pairs[display_cols].to_string())
    print("=" * 70)

    # Step 5: Save
    logger.info("\n[Step 5] Saving results …")
    file_paths = save_results(corr_matrix, coint_df, top_pairs, results_dir=results_dir)

    # Step 6: Visualise
    logger.info("\n[Step 6] Generating visualisations …")
    plots_dir.mkdir(parents=True, exist_ok=True)
    file_paths["heatmap"] = plot_correlation_heatmap(corr_matrix, plots_dir=plots_dir)
    file_paths["coint_pvalues"] = plot_cointegration_pvalues(coint_df, plots_dir=plots_dir)
    file_paths["corr_distribution"] = plot_correlation_distribution(corr_matrix, plots_dir=plots_dir)
    spread_paths = plot_top_pairs_spreads(
        price_matrix, coint_df, plots_dir=plots_dir, top_n=spread_plots
    )
    file_paths["spread_plots"] = spread_paths

    logger.info("\n" + "=" * 60)
    logger.info("Phase 2 complete. All outputs written to: %s", results_dir)
    logger.info("=" * 60)

    return {
        "price_matrix": price_matrix,
        "corr_matrix": corr_matrix,
        "coint_df": coint_df,
        "top_pairs": top_pairs,
        "file_paths": file_paths,
    }
