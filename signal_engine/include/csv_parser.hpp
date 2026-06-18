#pragma once
// =============================================================
// csv_parser.hpp  –  CSV I/O utilities (header-only)
//
// Reads:
//   • Per-ticker price CSVs  (Date, Open, High, Low, Close, Volume)
//   • Phase 2 cointegration CSV  (top_pairs.csv / cointegration_results.csv)
// =============================================================

#include "types.hpp"

#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>
#include <algorithm>
#include <filesystem>

namespace sa {

// -----------------------------------------------------------------
// Low-level helpers
// -----------------------------------------------------------------

/// Split a single CSV line into fields, respecting double-quoted values.
inline std::vector<std::string> split_csv_line(const std::string& line) {
    std::vector<std::string> fields;
    fields.reserve(16);
    std::string field;
    field.reserve(32);
    bool in_quotes = false;

    for (char c : line) {
        if (c == '"') {
            in_quotes = !in_quotes;
        } else if (c == ',' && !in_quotes) {
            fields.push_back(field);
            field.clear();
        } else {
            field += c;
        }
    }
    fields.push_back(field);   // last field (no trailing comma)
    return fields;
}

/// Strip leading/trailing whitespace and carriage-returns.
inline std::string trim(const std::string& s) {
    const std::string ws = " \t\r\n";
    auto start = s.find_first_not_of(ws);
    if (start == std::string::npos) return {};
    auto end = s.find_last_not_of(ws);
    return s.substr(start, end - start + 1);
}

/// Build a column-name → index map from a header row.
inline std::unordered_map<std::string, int>
make_col_map(const std::vector<std::string>& header) {
    std::unordered_map<std::string, int> m;
    for (int i = 0; i < static_cast<int>(header.size()); ++i) {
        m[trim(header[i])] = i;
    }
    return m;
}

/// Safe field accessor: returns "" if index out of range.
inline std::string field_at(const std::vector<std::string>& fields, int idx) {
    if (idx < 0 || idx >= static_cast<int>(fields.size())) return {};
    return trim(fields[static_cast<size_t>(idx)]);
}

// -----------------------------------------------------------------
// Price CSV reader
// -----------------------------------------------------------------

/// Read a per-ticker CSV and return (date, adjusted-close) records.
/// Expected columns: Date, Close  (others are ignored).
inline std::vector<PriceRecord>
read_price_csv(const std::filesystem::path& path) {
    std::ifstream file(path);
    if (!file.is_open())
        throw std::runtime_error("Cannot open price file: " + path.string());

    std::vector<PriceRecord> records;
    std::string line;

    // ---- Header ----
    if (!std::getline(file, line))
        throw std::runtime_error("Empty file: " + path.string());

    auto col = make_col_map(split_csv_line(line));
    auto it_date  = col.find("Date");
    auto it_close = col.find("Close");

    if (it_date == col.end() || it_close == col.end())
        throw std::runtime_error(
            "Required columns (Date, Close) missing in: " + path.string());

    const int ci_date  = it_date->second;
    const int ci_close = it_close->second;

    // ---- Data rows ----
    while (std::getline(file, line)) {
        if (line.empty() || line[0] == '\r') continue;
        auto f = split_csv_line(line);

        const std::string date_str  = field_at(f, ci_date);
        const std::string close_str = field_at(f, ci_close);
        if (date_str.empty() || close_str.empty()) continue;

        double close_val{};
        try {
            close_val = std::stod(close_str);
        } catch (...) {
            continue;   // skip non-numeric rows
        }

        if (close_val > 0.0) {
            records.push_back({date_str, close_val});
        }
    }

    return records;
}

// -----------------------------------------------------------------
// Pairs CSV reader  (top_pairs.csv or cointegration_results.csv)
// -----------------------------------------------------------------

/// Parse a Phase 2 pairs CSV and return all PairInfo records.
inline std::vector<PairInfo>
read_pairs_csv(const std::filesystem::path& path) {
    std::ifstream file(path);
    if (!file.is_open())
        throw std::runtime_error("Cannot open pairs file: " + path.string());

    std::vector<PairInfo> pairs;
    std::string line;

    // Header
    if (!std::getline(file, line)) return pairs;
    auto col = make_col_map(split_csv_line(line));

    // Helper to get a column index safely (returns -1 if absent)
    auto ci = [&](const std::string& name) -> int {
        auto it = col.find(name);
        return (it == col.end()) ? -1 : it->second;
    };

    const int c_rank  = ci("rank");
    const int c_ta    = ci("ticker_a");
    const int c_tb    = ci("ticker_b");
    const int c_corr  = ci("correlation");
    const int c_pval  = ci("p_value");
    const int c_coint = ci("is_cointegrated");
    const int c_hedge = ci("hedge_ratio");
    const int c_nobs  = ci("n_observations");

    while (std::getline(file, line)) {
        if (line.empty() || line[0] == '\r') continue;
        auto f = split_csv_line(line);

        PairInfo pi;
        try {
            if (c_rank  >= 0) {
                std::string s = field_at(f, c_rank);
                if (!s.empty()) pi.rank = std::stoi(s);
            }
            pi.ticker_a = field_at(f, c_ta);
            pi.ticker_b = field_at(f, c_tb);
            if (pi.ticker_a.empty() || pi.ticker_b.empty()) continue;

            if (c_corr  >= 0) { std::string s = field_at(f, c_corr);  if (!s.empty()) pi.correlation = std::stod(s); }
            if (c_pval  >= 0) { std::string s = field_at(f, c_pval);  if (!s.empty()) pi.p_value      = std::stod(s); }
            if (c_hedge >= 0) { std::string s = field_at(f, c_hedge); if (!s.empty()) pi.hedge_ratio   = std::stod(s); }
            if (c_nobs  >= 0) { std::string s = field_at(f, c_nobs);  if (!s.empty()) pi.n_observations= std::stoi(s); }
            if (c_coint >= 0) {
                std::string s = field_at(f, c_coint);
                pi.is_cointegrated = (s == "True" || s == "true" || s == "1");
            }
        } catch (...) {
            std::cerr << "[WARN] Skipping malformed row in pairs CSV.\n";
            continue;
        }

        pairs.push_back(std::move(pi));
    }

    return pairs;
}

// -----------------------------------------------------------------
// Date alignment  (inner join by date string)
// -----------------------------------------------------------------

/// Align two price series on their common dates (sorted ascending).
/// On exit: out_dates, out_pa, out_pb are parallel vectors.
inline void align_price_series(
    const std::vector<PriceRecord>& series_a,
    const std::vector<PriceRecord>& series_b,
    std::vector<std::string>&       out_dates,
    std::vector<double>&            out_pa,
    std::vector<double>&            out_pb)
{
    out_dates.clear();
    out_pa.clear();
    out_pb.clear();

    // Build date → price map for series_b  (O(n))
    std::unordered_map<std::string, double> b_map;
    b_map.reserve(series_b.size());
    for (auto& r : series_b) b_map[r.date] = r.close;

    // Iterate series_a in order, emit when date exists in b
    for (auto& ra : series_a) {
        auto it = b_map.find(ra.date);
        if (it != b_map.end()) {
            out_dates.push_back(ra.date);
            out_pa.push_back(ra.close);
            out_pb.push_back(it->second);
        }
    }
}

} // namespace sa
