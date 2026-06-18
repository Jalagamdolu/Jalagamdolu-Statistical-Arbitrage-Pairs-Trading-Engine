#pragma once
// =============================================================
// signal_generator.hpp  –  BUY / SELL / HOLD signal logic
//
// Two modes:
//   1. generate_signals()   – stateless, per-row threshold comparison
//   2. generate_positions() – stateful, tracks open positions and
//                             exits when the spread reverts to exit_z
// =============================================================

#include "types.hpp"

#include <vector>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <algorithm>
#include <numeric>

namespace sa {

// -----------------------------------------------------------------
// Signal parameters
// -----------------------------------------------------------------

struct SignalParams {
    double entry_z = 2.0;   ///< |Z| > entry_z triggers entry
    double exit_z  = 0.5;   ///< |Z| < exit_z  triggers position exit
};

// -----------------------------------------------------------------
// 1. Stateless signal generation
// -----------------------------------------------------------------

/// Generate a BUY/SELL/HOLD signal for every row independently.
///
/// Rule:
///   Z < −entry_z  →  BUY  (spread is cheap; expect mean-reversion up)
///   Z > +entry_z  →  SELL (spread is expensive; expect mean-reversion down)
///   otherwise     →  HOLD
///
/// NaN Z-scores → HOLD.
inline std::vector<Signal>
generate_signals(const std::vector<double>& zscores,
                 const SignalParams&         params = {}) {
    const std::size_t n = zscores.size();
    std::vector<Signal> signals(n, Signal::HOLD);

    for (std::size_t i = 0; i < n; ++i) {
        if (std::isnan(zscores[i])) continue;
        if      (zscores[i] < -params.entry_z) signals[i] = Signal::BUY;
        else if (zscores[i] >  params.entry_z) signals[i] = Signal::SELL;
    }

    return signals;
}

// -----------------------------------------------------------------
// 2. Stateful position tracking
// -----------------------------------------------------------------

/// Track an open position and emit integer position codes:
///   +1 = long  the spread  (expecting spread to rise)
///   -1 = short the spread  (expecting spread to fall)
///    0 = flat  (no position)
///
/// Entry logic  (when flat):
///   Z < −entry_z  →  go long  (+1)
///   Z > +entry_z  →  go short (−1)
///
/// Exit logic  (when holding):
///   Long  (+1): exit when Z > −exit_z  (spread reverted toward mean)
///   Short (−1): exit when Z <  exit_z  (spread reverted toward mean)
inline std::vector<int>
generate_positions(const std::vector<double>& zscores,
                   const SignalParams&         params = {}) {
    const std::size_t n = zscores.size();
    std::vector<int> positions(n, 0);
    int pos = 0;

    for (std::size_t i = 0; i < n; ++i) {
        if (!std::isnan(zscores[i])) {
            const double z = zscores[i];
            if (pos == 0) {
                // Entry
                if      (z < -params.entry_z) pos =  1;
                else if (z >  params.entry_z) pos = -1;
            } else if (pos == 1 && z > -params.exit_z) {
                pos = 0;   // exit long
            } else if (pos == -1 && z <  params.exit_z) {
                pos = 0;   // exit short
            }
        }
        positions[i] = pos;
    }

    return positions;
}

// -----------------------------------------------------------------
// 3. Summary statistics
// -----------------------------------------------------------------

/// Compute per-pair aggregate statistics from assembled SpreadRow data.
inline SignalSummary
compute_summary(const std::string&            ticker_a,
                const std::string&            ticker_b,
                const std::vector<SpreadRow>& rows) {
    SignalSummary s;
    s.ticker_a   = ticker_a;
    s.ticker_b   = ticker_b;
    s.total_rows = static_cast<int>(rows.size());

    constexpr double INF = std::numeric_limits<double>::infinity();
    double z_sum  = 0.0;
    double z_min  =  INF;
    double z_max  = -INF;
    int    z_cnt  = 0;

    for (const auto& r : rows) {
        switch (r.signal) {
            case Signal::BUY:  ++s.buy_signals;  break;
            case Signal::SELL: ++s.sell_signals; break;
            case Signal::HOLD: ++s.hold_signals; break;
        }
        if (!std::isnan(r.z_score)) {
            z_sum += r.z_score;
            z_min  = std::min(z_min, r.z_score);
            z_max  = std::max(z_max, r.z_score);
            ++z_cnt;
        }
    }

    if (z_cnt > 0) {
        s.mean_z_score = z_sum / z_cnt;
        s.min_z_score  = z_min;
        s.max_z_score  = z_max;
    }

    return s;
}

} // namespace sa
