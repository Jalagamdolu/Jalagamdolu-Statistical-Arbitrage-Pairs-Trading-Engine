#pragma once
// =============================================================
// rolling_stats.hpp  –  Rolling statistics (header-only)
//
// All functions return vectors of the same length as the input.
// The first (window − 1) elements are NaN (warm-up period).
// =============================================================

#include <vector>
#include <cmath>
#include <stdexcept>
#include <limits>
#include <numeric>

namespace sa {

// -----------------------------------------------------------------
// Rolling mean  –  O(n) sliding-window sum
// -----------------------------------------------------------------

/// Compute rolling arithmetic mean with the given window.
///
/// @param data    Input values.
/// @param window  Look-back period (>= 1).
/// @returns       Vector of length data.size(); indices < window-1 are NaN.
inline std::vector<double>
rolling_mean(const std::vector<double>& data, int window) {
    if (window <= 0)
        throw std::invalid_argument("rolling_mean: window must be >= 1");

    const std::size_t n = data.size();
    std::vector<double> result(n, std::numeric_limits<double>::quiet_NaN());
    if (static_cast<std::size_t>(window) > n) return result;

    // Seed first window
    double sum = 0.0;
    for (int i = 0; i < window; ++i) sum += data[i];
    result[static_cast<std::size_t>(window) - 1] = sum / window;

    // Slide
    for (std::size_t i = static_cast<std::size_t>(window); i < n; ++i) {
        sum += data[i] - data[i - static_cast<std::size_t>(window)];
        result[i] = sum / window;
    }

    return result;
}

// -----------------------------------------------------------------
// Rolling standard deviation  –  sample (Bessel-corrected) σ
// -----------------------------------------------------------------

/// Compute rolling sample standard deviation with the given window.
///
/// Uses a numerically stable two-pass approach over each window.
/// For large windows (> ~200) consider Welford's incremental algorithm,
/// but for typical 20–60-day windows this is sufficiently fast.
///
/// @param data    Input values.
/// @param window  Look-back period (>= 2 for meaningful σ).
/// @returns       Vector of length data.size(); indices < window-1 are NaN.
inline std::vector<double>
rolling_std(const std::vector<double>& data, int window) {
    if (window < 2)
        throw std::invalid_argument("rolling_std: window must be >= 2");

    const std::size_t n   = data.size();
    const std::size_t win = static_cast<std::size_t>(window);
    std::vector<double> result(n, std::numeric_limits<double>::quiet_NaN());
    if (win > n) return result;

    for (std::size_t i = win - 1; i < n; ++i) {
        // Two-pass: mean first, then variance
        double mean = 0.0;
        for (std::size_t k = i - win + 1; k <= i; ++k) mean += data[k];
        mean /= window;

        double var = 0.0;
        for (std::size_t k = i - win + 1; k <= i; ++k) {
            double d = data[k] - mean;
            var += d * d;
        }
        var /= (window - 1);   // Bessel's correction → sample variance
        result[i] = std::sqrt(var);
    }

    return result;
}

// -----------------------------------------------------------------
// Log-price spread
// -----------------------------------------------------------------

/// Compute the cointegration spread for a pair (A, B):
///   spread_t = log(P_A,t) − hedge_ratio × log(P_B,t)
///
/// The spread is expected to be mean-reverting when the pair is
/// cointegrated.
inline std::vector<double>
compute_spread(const std::vector<double>& prices_a,
               const std::vector<double>& prices_b,
               double                     hedge_ratio) {
    if (prices_a.size() != prices_b.size())
        throw std::invalid_argument("compute_spread: price vectors must be the same length");

    const std::size_t n = prices_a.size();
    std::vector<double> spread(n);
    for (std::size_t i = 0; i < n; ++i) {
        spread[i] = std::log(prices_a[i]) - hedge_ratio * std::log(prices_b[i]);
    }
    return spread;
}

// -----------------------------------------------------------------
// Z-score
// -----------------------------------------------------------------

/// Element-wise Z-score:  z_t = (spread_t − μ_t) / σ_t
///
/// NaN is returned wherever μ or σ is NaN, or when σ < ε (flat spread).
inline std::vector<double>
compute_zscore(const std::vector<double>& spread,
               const std::vector<double>& rmean,
               const std::vector<double>& rstd) {
    const std::size_t n = spread.size();
    if (rmean.size() != n || rstd.size() != n)
        throw std::invalid_argument("compute_zscore: all vectors must be the same length");

    constexpr double EPS = 1e-10;
    const double     NaN = std::numeric_limits<double>::quiet_NaN();
    std::vector<double> z(n, NaN);

    for (std::size_t i = 0; i < n; ++i) {
        if (!std::isnan(rmean[i]) && !std::isnan(rstd[i]) && rstd[i] > EPS) {
            z[i] = (spread[i] - rmean[i]) / rstd[i];
        }
    }
    return z;
}

} // namespace sa
