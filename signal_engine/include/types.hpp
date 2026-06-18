#pragma once
// =============================================================
// types.hpp  –  Common types for the NIFTY 50 Signal Engine
// =============================================================

#include <string>
#include <vector>
#include <limits>
#include <cstdint>

namespace sa {

// -----------------------------------------------------------------
// Signal enum
// -----------------------------------------------------------------
enum class Signal : int8_t {
    BUY  = -1,  // spread below mean → expect reversion up  → buy pair
    HOLD =  0,  // no actionable signal
    SELL =  1,  // spread above mean → expect reversion down → sell pair
};

inline std::string signal_to_string(Signal s) noexcept {
    switch (s) {
        case Signal::BUY:  return "BUY";
        case Signal::SELL: return "SELL";
        case Signal::HOLD: return "HOLD";
    }
    return "HOLD";
}

// -----------------------------------------------------------------
// Data records
// -----------------------------------------------------------------

/// One row from a per-ticker price CSV  (Date + adjusted close)
struct PriceRecord {
    std::string date;
    double      close{std::numeric_limits<double>::quiet_NaN()};
};

/// Metadata for one cointegrated pair from Phase 2 output
struct PairInfo {
    int         rank{};
    std::string ticker_a;
    std::string ticker_b;
    double      correlation{};
    double      p_value{};
    bool        is_cointegrated{false};
    double      hedge_ratio{};
    int         n_observations{};
};

/// One row in the per-pair signal output CSV
struct SpreadRow {
    std::string date;
    double      price_a{};
    double      price_b{};
    double      spread{};
    double      rolling_mean{std::numeric_limits<double>::quiet_NaN()};
    double      rolling_std{std::numeric_limits<double>::quiet_NaN()};
    double      z_score{std::numeric_limits<double>::quiet_NaN()};
    Signal      signal{Signal::HOLD};
    int         position{};   // stateful position: +1 long / 0 flat / -1 short
};

/// Aggregate statistics written to summary.csv
struct SignalSummary {
    std::string ticker_a;
    std::string ticker_b;
    int    total_rows{};
    int    buy_signals{};
    int    sell_signals{};
    int    hold_signals{};
    double mean_z_score{};
    double min_z_score{};
    double max_z_score{};
};

} // namespace sa
