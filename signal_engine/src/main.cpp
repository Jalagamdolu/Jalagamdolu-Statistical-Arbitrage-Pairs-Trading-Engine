// =============================================================
// main.cpp  –  NIFTY 50 Statistical Arbitrage Signal Engine
//
// Reads Phase 1/2 CSV outputs, computes rolling statistics and
// Z-score signals, writes per-pair signal CSVs + summary.
//
// Build:
//   g++ -std=c++17 -O2 -Wall -Iinclude src/main.cpp -o signal_engine
//
// Run (from project root):
//   ./signal_engine [options]
//   signal_engine.exe [options]      (Windows)
// =============================================================

#include "csv_parser.hpp"
#include "rolling_stats.hpp"
#include "signal_generator.hpp"

#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

namespace fs = std::filesystem;

// ---------------------------------------------------------------
// Config  (populated from CLI args)
// ---------------------------------------------------------------
struct Config {
    fs::path data_dir      = "data/raw";
    fs::path pairs_file    = "results/phase2/cointegration_results.csv";
    fs::path output_dir    = "results/signals";
    int      window        = 30;      // rolling window (trading days)
    double   entry_z       = 2.0;     // |Z| threshold to open a position
    double   exit_z        = 0.5;     // |Z| threshold to close a position
    bool     all_pairs     = false;   // if true, process every pair (not just cointegrated)
    bool     verbose       = false;
};

// ---------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------

/// Replace characters unsafe in filenames
static std::string sanitise(const std::string& ticker) {
    std::string s = ticker;
    for (char& c : s) if (c == ':' || c == '/') c = '_';
    return s;
}

/// Extract "JSWSTEEL" from "JSWSTEEL.NS"
static std::string short_name(const std::string& ticker) {
    auto pos = ticker.find('.');
    return (pos == std::string::npos) ? ticker : ticker.substr(0, pos);
}

/// Format a double for CSV output; returns empty string for NaN.
static std::string fmt(double v, int prec = 6) {
    if (std::isnan(v)) return "";
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(prec) << v;
    return ss.str();
}

// ---------------------------------------------------------------
// CSV writers
// ---------------------------------------------------------------

static void write_signals_csv(const fs::path&                   out,
                               const sa::PairInfo&               pair,
                               const std::vector<sa::SpreadRow>& rows) {
    std::ofstream f(out);
    if (!f.is_open())
        throw std::runtime_error("Cannot write: " + out.string());

    // Header
    f << "Date,"
         "PriceA,PriceB,"
         "Spread,RollingMean,RollingStd,"
         "ZScore,Signal,Position\n";

    for (const auto& r : rows) {
        f << r.date                    << ','
          << fmt(r.price_a)            << ','
          << fmt(r.price_b)            << ','
          << fmt(r.spread)             << ','
          << fmt(r.rolling_mean)       << ','
          << fmt(r.rolling_std)        << ','
          << fmt(r.z_score, 4)         << ','
          << sa::signal_to_string(r.signal) << ','
          << r.position                << '\n';
    }
}

static void write_summary_csv(const fs::path&                       out,
                               const std::vector<sa::SignalSummary>& summaries) {
    std::ofstream f(out);
    if (!f.is_open())
        throw std::runtime_error("Cannot write: " + out.string());

    f << "ticker_a,ticker_b,"
         "total_rows,buy_signals,sell_signals,hold_signals,"
         "mean_z_score,min_z_score,max_z_score\n";

    for (const auto& s : summaries) {
        f << s.ticker_a          << ','
          << s.ticker_b          << ','
          << s.total_rows        << ','
          << s.buy_signals       << ','
          << s.sell_signals      << ','
          << s.hold_signals      << ','
          << fmt(s.mean_z_score) << ','
          << fmt(s.min_z_score)  << ','
          << fmt(s.max_z_score)  << '\n';
    }
}

// ---------------------------------------------------------------
// CLI parser
// ---------------------------------------------------------------

static Config parse_args(int argc, char* argv[]) {
    Config cfg;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc)
                throw std::runtime_error("Missing value for option: " + a);
            return argv[++i];
        };

        if      (a == "--data-dir"  ) cfg.data_dir   = next();
        else if (a == "--pairs-file") cfg.pairs_file  = next();
        else if (a == "--output-dir") cfg.output_dir  = next();
        else if (a == "--window"    ) cfg.window      = std::stoi(next());
        else if (a == "--entry-z"   ) cfg.entry_z     = std::stod(next());
        else if (a == "--exit-z"    ) cfg.exit_z      = std::stod(next());
        else if (a == "--all-pairs" ) cfg.all_pairs   = true;
        else if (a == "--verbose"   ) cfg.verbose     = true;
        else if (a == "--help" || a == "-h") {
            std::cout <<
                "NIFTY 50 Statistical Arbitrage Signal Engine\n"
                "Usage: signal_engine [OPTIONS]\n\n"
                "Options:\n"
                "  --data-dir   <path>   Raw CSV directory         (default: data/raw)\n"
                "  --pairs-file <path>   Cointegration results CSV  (default: results/phase2/cointegration_results.csv)\n"
                "  --output-dir <path>   Output directory           (default: results/signals)\n"
                "  --window     <int>    Rolling window (days)       (default: 30)\n"
                "  --entry-z    <float>  Entry Z-score threshold     (default: 2.0)\n"
                "  --exit-z     <float>  Exit  Z-score threshold     (default: 0.5)\n"
                "  --all-pairs           Process all pairs (not just cointegrated ones)\n"
                "  --verbose             Print detailed per-row info\n"
                "  --help / -h           Show this message\n";
            std::exit(0);
        } else {
            std::cerr << "[WARN] Unknown option: " << a << "\n";
        }
    }
    return cfg;
}

// ---------------------------------------------------------------
// Banner
// ---------------------------------------------------------------

static void print_banner(const Config& cfg) {
    std::cout <<
        "=======================================================\n"
        "  NIFTY 50  Statistical Arbitrage Signal Engine\n"
        "  C++17  |  STL only\n"
        "=======================================================\n\n";
    std::cout << "  data_dir    : " << cfg.data_dir   << "\n"
              << "  pairs_file  : " << cfg.pairs_file << "\n"
              << "  output_dir  : " << cfg.output_dir << "\n"
              << "  window      : " << cfg.window     << " trading days\n"
              << "  entry_z     : ±" << cfg.entry_z   << "σ\n"
              << "  exit_z      : ±" << cfg.exit_z    << "σ\n"
              << "  mode        : " << (cfg.all_pairs ? "all pairs" : "cointegrated only") << "\n\n";
}

// ---------------------------------------------------------------
// main
// ---------------------------------------------------------------

int main(int argc, char* argv[]) {
    Config cfg;
    try {
        cfg = parse_args(argc, argv);
    } catch (const std::exception& e) {
        std::cerr << "[ERROR] " << e.what() << "\n";
        return 1;
    }

    print_banner(cfg);

    // Create output directory
    std::error_code ec;
    fs::create_directories(cfg.output_dir, ec);
    if (ec) {
        std::cerr << "[ERROR] Cannot create output dir: " << ec.message() << "\n";
        return 1;
    }

    // ---- Load pairs ------------------------------------------------
    std::vector<sa::PairInfo> all_pairs;
    try {
        all_pairs = sa::read_pairs_csv(cfg.pairs_file);
    } catch (const std::exception& e) {
        std::cerr << "[ERROR] " << e.what() << "\n";
        return 1;
    }
    std::cout << "Loaded " << all_pairs.size() << " pair(s) from "
              << cfg.pairs_file.filename() << "\n";

    // Filter
    std::vector<sa::PairInfo> pairs;
    for (auto& p : all_pairs)
        if (cfg.all_pairs || p.is_cointegrated) pairs.push_back(p);

    if (pairs.empty()) {
        std::cout << "\nNo pairs to process.\n"
                     "  Hint: use --all-pairs to include non-cointegrated pairs.\n";
        return 0;
    }
    std::cout << "Processing " << pairs.size() << " pair(s)…\n\n";

    // ---- Process each pair ----------------------------------------
    const sa::SignalParams params{cfg.entry_z, cfg.exit_z};
    std::vector<sa::SignalSummary> summaries;

    for (const auto& pair : pairs) {
        const std::string la = short_name(pair.ticker_a);
        const std::string lb = short_name(pair.ticker_b);

        std::cout << "+- Pair:  " << pair.ticker_a << " / " << pair.ticker_b << "\n"
                  << "|  rank=" << pair.rank
                  << "  p=" << std::fixed << std::setprecision(4) << pair.p_value
                  << "  hedge_ratio=" << std::setprecision(4) << pair.hedge_ratio
                  << "  cointegrated=" << (pair.is_cointegrated ? "YES" : "NO") << "\n";

        // Load price CSVs
        fs::path path_a = cfg.data_dir / (sanitise(pair.ticker_a) + ".csv");
        fs::path path_b = cfg.data_dir / (sanitise(pair.ticker_b) + ".csv");

        std::vector<sa::PriceRecord> rec_a, rec_b;
        try {
            rec_a = sa::read_price_csv(path_a);
            rec_b = sa::read_price_csv(path_b);
        } catch (const std::exception& e) {
            std::cout << "|  [SKIP] " << e.what() << "\n+\n\n";
            continue;
        }

        if (cfg.verbose) {
            std::cout << "|  rows_a=" << rec_a.size()
                      << "  rows_b=" << rec_b.size() << "\n";
        }

        // Align on common dates
        std::vector<std::string> dates;
        std::vector<double>      pa, pb;
        sa::align_price_series(rec_a, rec_b, dates, pa, pb);
        std::cout << "|  common_dates=" << dates.size() << "\n";

        if (static_cast<int>(dates.size()) < cfg.window + 5) {
            std::cout << "|  [SKIP] Not enough data for window=" << cfg.window << "|\n+\n\n";
            continue;
        }

        // ---- Compute spread & rolling stats ----
        auto spread  = sa::compute_spread(pa, pb, pair.hedge_ratio);
        auto rmean   = sa::rolling_mean(spread, cfg.window);
        auto rstd    = sa::rolling_std(spread, cfg.window);
        auto zscores = sa::compute_zscore(spread, rmean, rstd);

        // ---- Generate signals ----
        auto signals   = sa::generate_signals(zscores, params);
        auto positions = sa::generate_positions(zscores, params);

        // ---- Assemble output rows ----
        const std::size_t n = dates.size();
        std::vector<sa::SpreadRow> rows;
        rows.reserve(n);
        for (std::size_t i = 0; i < n; ++i) {
            rows.push_back({
                dates[i],
                pa[i], pb[i],
                spread[i],
                rmean[i],
                rstd[i],
                zscores[i],
                signals[i],
                positions[i]
            });
        }

        // ---- Summary ----
        auto summ = sa::compute_summary(pair.ticker_a, pair.ticker_b, rows);
        summaries.push_back(summ);

        std::cout << "|  BUY="  << summ.buy_signals
                  << "  SELL=" << summ.sell_signals
                  << "  HOLD=" << summ.hold_signals << "\n"
                  << "|  Z-score: mean=" << std::setprecision(3) << summ.mean_z_score
                  << "  min=" << summ.min_z_score
                  << "  max=" << summ.max_z_score << "\n";

        // Print last 10 signal rows when verbose
        if (cfg.verbose) {
            std::cout << "|\n|  Last 10 rows:\n"
                      << "|  " << std::setw(12) << "Date"
                      << std::setw(10) << "PriceA"
                      << std::setw(10) << "PriceB"
                      << std::setw(10) << "Spread"
                      << std::setw(10) << "ZScore"
                      << std::setw(7)  << "Signal" << "\n";
            const std::size_t start = (n > 10) ? n - 10 : 0;
            for (std::size_t i = start; i < n; ++i) {
                const auto& r = rows[i];
                std::cout << "|  "
                          << std::setw(12) << r.date
                          << std::setw(10) << std::setprecision(2) << r.price_a
                          << std::setw(10) << r.price_b
                          << std::setw(10) << std::setprecision(4) << r.spread
                          << std::setw(10) << (std::isnan(r.z_score) ? "  NaN" : fmt(r.z_score, 3))
                          << std::setw(7)  << sa::signal_to_string(r.signal) << "\n";
            }
        }

        // Write per-pair CSV
        std::string rank_str = "rank" +
            (pair.rank < 10 ? std::string("0") : "") + std::to_string(pair.rank);
        fs::path out_path = cfg.output_dir / (rank_str + "_" + la + "_" + lb + "_signals.csv");
        try {
            write_signals_csv(out_path, pair, rows);
            std::cout << "|  Saved -> " << out_path.filename() << "\n";
        } catch (const std::exception& e) {
            std::cerr << "|  [ERROR] " << e.what() << "\n";
        }

        std::cout << "+\n\n";
    }

    // Write summary
    if (!summaries.empty()) {
        fs::path summ_path = cfg.output_dir / "summary.csv";
        try {
            write_summary_csv(summ_path, summaries);
            std::cout << "Summary → " << summ_path << "\n";
        } catch (const std::exception& e) {
            std::cerr << "[ERROR] " << e.what() << "\n";
        }
    }

    std::cout << "\n=======================================================\n"
              << "  Done.  " << summaries.size() << " pair(s) processed.\n"
              << "  Output -> " << cfg.output_dir.string() << "\n"
              << "=======================================================\n";

    return 0;
}
