"""
Phase 2 – Pair Selection
Package initialiser
"""

from .pair_selector import (
    # Data
    load_aligned_prices,
    # Correlation
    compute_correlation_matrix,
    get_top_correlated_pairs,
    # Cointegration
    run_cointegration_tests,
    rank_pairs,
    # Persistence
    save_results,
    # Visualisations
    plot_correlation_heatmap,
    plot_cointegration_pvalues,
    plot_pair_spread,
    plot_top_pairs_spreads,
    plot_correlation_distribution,
    # High-level runner
    run_phase2,
    # Constants
    ALIGNED_PRICES_PATH,
    RESULTS_DIR,
    PLOTS_DIR,
)

__all__ = [
    "load_aligned_prices",
    "compute_correlation_matrix",
    "get_top_correlated_pairs",
    "run_cointegration_tests",
    "rank_pairs",
    "save_results",
    "plot_correlation_heatmap",
    "plot_cointegration_pvalues",
    "plot_pair_spread",
    "plot_top_pairs_spreads",
    "plot_correlation_distribution",
    "run_phase2",
    "ALIGNED_PRICES_PATH",
    "RESULTS_DIR",
    "PLOTS_DIR",
]
