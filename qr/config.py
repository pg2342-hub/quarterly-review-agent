"""Every assumption in one place."""

UA = "quarterly-review-agent/0.1 (+https://github.com/pg2342-hub/quarterly-review-agent)"

# The review quarter, and the extra days the stand-in platform also holds (so "today" is not quarter end).
PRICE_START = "2026-06-01"
PRICE_END = "2026-12-09"
Q_START = "2026-07-01"
Q_END = "2026-09-30"
PRIOR_END = "2026-06-30"
TODAY = "2026-12-09"  # the stand-in platform's latest pricing date; tools default to it

# Liquid securities: real tickers, real prices. Asset class and region as the platform would tag them.
SECURITIES = {
    "SPY": ("SPDR S&P 500 ETF", "US Equity", "US"),
    "VTI": ("Vanguard Total Stock Market ETF", "US Equity", "US"),
    "QQQ": ("Invesco QQQ Trust", "US Equity", "US"),
    "IWM": ("iShares Russell 2000 ETF", "US Equity", "US"),
    "AAPL": ("Apple Inc.", "US Equity", "US"),
    "MSFT": ("Microsoft Corp.", "US Equity", "US"),
    "NVDA": ("NVIDIA Corp.", "US Equity", "US"),
    "AMZN": ("Amazon.com Inc.", "US Equity", "US"),
    "GOOGL": ("Alphabet Inc. Class A", "US Equity", "US"),
    "JPM": ("JPMorgan Chase & Co.", "US Equity", "US"),
    "BRK-B": ("Berkshire Hathaway Inc. Class B", "US Equity", "US"),
    "JNJ": ("Johnson & Johnson", "US Equity", "US"),
    "XOM": ("Exxon Mobil Corp.", "US Equity", "US"),
    "EFA": ("iShares MSCI EAFE ETF", "International Equity", "Developed ex-US"),
    "VEA": ("Vanguard FTSE Developed Markets ETF", "International Equity", "Developed ex-US"),
    "VWO": ("Vanguard FTSE Emerging Markets ETF", "International Equity", "Emerging"),
    "AGG": ("iShares Core US Aggregate Bond ETF", "Fixed Income", "US"),
    "BND": ("Vanguard Total Bond Market ETF", "Fixed Income", "US"),
    "TLT": ("iShares 20+ Year Treasury Bond ETF", "Fixed Income", "US"),
    "SHY": ("iShares 1-3 Year Treasury Bond ETF", "Fixed Income", "US"),
    "MUB": ("iShares National Muni Bond ETF", "Fixed Income", "US"),
    "LQD": ("iShares iBoxx Investment Grade Corporate Bond ETF", "Fixed Income", "US"),
    "VNQ": ("Vanguard Real Estate ETF", "Real Assets", "US"),
    "GLD": ("SPDR Gold Shares", "Real Assets", "Global"),
}
# Benchmark sleeves (real index ETFs; total return from adjusted closes).
BENCH_TICKERS = ("ACWI", "AGG", "SPY", "BIL")
ASSET_CLASSES = ("US Equity", "International Equity", "Fixed Income", "Real Assets", "Private Equity", "Cash")


def all_tickers():
    return set(SECURITIES) | set(BENCH_TICKERS)


# Private funds: CalPERS Private Equity Program Fund Performance Review (all active funds).
CALPERS_URL = (
    "https://www.calpers.ca.gov/investments/about-investment-office/investment-organization/pep-fund-performance"
)
CALPERS_AS_OF = "2026-03-31"  # the table's stated as-of date: the latest NAV any fund in this build has

# Documented cash-flow model for the quarters after CalPERS's as-of date (Takahashi and Alexander, 2001,
# simplified). Each fund acts twice a year in alternating quarters, set by its vintage year:
#   even vintage: calls in Q1 and Q3, distributions in Q2 and Q4
#   odd vintage:  calls in Q2 and Q4, distributions in Q1 and Q3
# Call = unfunded x half-year rate of contribution (by fund age); distribution = NAV x half-year
# rate of distribution, only from fund age 4. NAV is not re-marked: the latest reported NAV is
# rolled forward by calls in and distributions out, which is what a platform shows until the GP reports.
RATE_OF_CONTRIBUTION = {0: 0.25, 1: 0.333, 2: 0.5}  # annual, by age in years; 0.5 after
RD_LIFE, RD_BOW = 12.0, 2.5  # annual rate of distribution = min(1, (age / life) ** bow)
CALL_DAY = {1: "02-14", 2: "05-14", 3: "08-14", 4: "11-13"}  # due dates (a weekday in 2026)
DIST_DAY = {1: "03-20", 2: "06-19", 3: "09-18", 4: "12-18"}
NOTICE_DAYS = 10  # calls are noticed 10 calendar days before they are due

# Agent
MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_ROUNDS = 12  # tool rounds before a case is stopped
MAX_TOKENS = 32000

# Checker tolerances: figures must match to the dollar and to a hundredth of a percentage point.
TOL_USD = 1.0
TOL_PCT = 0.011
