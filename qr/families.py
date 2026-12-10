"""Ten synthetic families. Every name here is invented; holdings use real tickers and real CalPERS funds.

Each family is a household with people, trusts, sometimes an LLC that an outside party also owns,
and accounts. Liquid accounts get a style (a fixed mix of real tickers) and a dollar size at the
start of the quarter; units are whole shares bought at the real 2026-06-30 close. Commitments name a
real fund from the CalPERS table; the family's commitment is scaled down from CalPERS's own.
"""

STYLES = {
    "growth": {
        "SPY": 0.25,
        "QQQ": 0.15,
        "AAPL": 0.08,
        "MSFT": 0.08,
        "NVDA": 0.08,
        "AMZN": 0.06,
        "GOOGL": 0.06,
        "EFA": 0.10,
        "VWO": 0.06,
        "VNQ": 0.04,
        "AGG": 0.04,
    },
    "balanced": {
        "VTI": 0.30,
        "SPY": 0.10,
        "VEA": 0.12,
        "VWO": 0.04,
        "AGG": 0.20,
        "BND": 0.10,
        "LQD": 0.06,
        "GLD": 0.04,
        "VNQ": 0.04,
    },
    "income": {
        "AGG": 0.25,
        "BND": 0.15,
        "LQD": 0.12,
        "SHY": 0.10,
        "TLT": 0.08,
        "JNJ": 0.06,
        "XOM": 0.06,
        "JPM": 0.06,
        "VNQ": 0.06,
        "VEA": 0.06,
    },
    "muni": {"MUB": 0.55, "SHY": 0.15, "AGG": 0.10, "SPY": 0.20},
    "concentrated": {"NVDA": 0.35, "MSFT": 0.20, "BRK-B": 0.15, "IWM": 0.10, "SPY": 0.20},
    "core": {"VTI": 0.40, "VEA": 0.20, "VWO": 0.05, "BND": 0.25, "GLD": 0.05, "IWM": 0.05},
}

T_BAL = {
    "US Equity": 0.42,
    "International Equity": 0.15,
    "Fixed Income": 0.25,
    "Real Assets": 0.05,
    "Private Equity": 0.10,
    "Cash": 0.03,
}
T_GROWTH = {
    "US Equity": 0.50,
    "International Equity": 0.15,
    "Fixed Income": 0.12,
    "Real Assets": 0.05,
    "Private Equity": 0.15,
    "Cash": 0.03,
}
T_INCOME = {
    "US Equity": 0.30,
    "International Equity": 0.10,
    "Fixed Income": 0.42,
    "Real Assets": 0.05,
    "Private Equity": 0.08,
    "Cash": 0.05,
}
B_6040 = {"ACWI": 0.6, "AGG": 0.4}
B_7030 = {"ACWI": 0.7, "AGG": 0.3}
B_US = {"SPY": 0.5, "ACWI": 0.2, "AGG": 0.3}

# Account tuple: (key, name, [(owner key, fraction)], style or "pe", liquid dollars at 6/30, cash at 6/30)
# Commitment tuple: (CalPERS fund name, family commitment in dollars, pe account key, cash account key)
# Trade tuple: (date, account key, ticker, "buy" | "sell", dollars)
# Flow tuple: (date, account key, dollars (+ in, - out), memo)
FAMILIES = [
    {
        "key": "alder",
        "name": "Alder Family",
        "targets": T_BAL,
        "benchmark": B_6040,
        "entities": [("p1", "Margaret Alder", "PERSON_NODE"), ("p2", "Thomas Alder", "PERSON_NODE")]
        + [("rt", "Alder Revocable Trust", "TRUST")],
        "members": ["p1", "p2"],
        "owns": [("p1", "rt", 0.5), ("p2", "rt", 0.5)],
        "accounts": [
            ("jt", "Alder Joint Brokerage", [("p1", 0.5), ("p2", 0.5)], "balanced", 4_200_000, 260_000),
            ("ira1", "Margaret Alder IRA", [("p1", 1.0)], "growth", 1_850_000, 40_000),
            ("rta", "Alder Revocable Trust Brokerage", [("rt", 1.0)], "income", 3_100_000, 520_000),
            ("rtpe", "Alder Revocable Trust Private Investments", [("rt", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Advent International GPE X Limited Partnership", 1_500_000, "rtpe", "rta"),
            ("Advent International GPE IX Limited Partnership", 1_000_000, "rtpe", "rta"),
        ],
        "trades": [
            ("2026-08-04", "jt", "AGG", "buy", 150_000),
            ("2026-09-10", "ira1", "NVDA", "sell", 60_000),
            ("2026-10-21", "jt", "VTI", "sell", 200_000),
        ],
        "flows": [("2026-07-20", "jt", 100_000, "Contribution"), ("2026-11-05", "jt", -40_000, "Withdrawal")],
    },
    {
        "key": "birch",
        "name": "Birch Family",
        "targets": T_GROWTH,
        "benchmark": B_7030,
        "entities": [
            ("p1", "Daniel Birch", "PERSON_NODE"),
            ("p2", "Lena Birch", "PERSON_NODE"),
            ("k1", "Owen Birch", "PERSON_NODE"),
            ("rt", "Birch Revocable Trust", "TRUST"),
            ("dt", "Birch 2015 Dynasty Trust", "TRUST"),
        ],
        "members": ["p1", "p2", "k1"],
        "owns": [("p1", "rt", 0.5), ("p2", "rt", 0.5), ("k1", "dt", 1.0)],
        "accounts": [
            ("jt", "Birch Joint Brokerage", [("p1", 0.5), ("p2", 0.5)], "growth", 2_600_000, 90_000),
            ("rta", "Birch Revocable Trust Brokerage", [("rt", 1.0)], "balanced", 5_400_000, 310_000),
            ("dta", "Birch Dynasty Trust Brokerage", [("dt", 1.0)], "core", 6_800_000, 600_000),
            ("dtpe", "Birch Dynasty Trust Private Investments", [("dt", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("2SP I, L.P.", 2_000_000, "dtpe", "dta"),
            ("Stone Point Fund VII, L.P.", 1_200_000, "dtpe", "dta"),
        ],
        "trades": [("2026-07-28", "rta", "VEA", "buy", 250_000), ("2026-09-02", "dta", "BND", "sell", 180_000)],
        "flows": [("2026-08-17", "rta", 250_000, "Contribution")],
    },
    {
        "key": "cedar",
        "name": "Cedar Family",
        "targets": T_BAL,
        "benchmark": B_6040,
        "entities": [
            ("p1", "Ruth Cedar", "PERSON_NODE"),
            ("k1", "Samuel Cedar", "PERSON_NODE"),
            ("rt", "Cedar Revocable Trust", "TRUST"),
            ("dt", "Cedar Dynasty Trust", "TRUST"),
            ("llc", "Cedar Holdings LLC", "HOLDING_COMPANY"),
            ("ox", "Harbor Point Partners LP", "HOLDING_COMPANY"),
        ],
        "members": ["p1", "k1"],
        "outside": ["ox"],
        "owns": [("p1", "rt", 1.0), ("k1", "dt", 1.0), ("rt", "llc", 0.40), ("dt", "llc", 0.35), ("ox", "llc", 0.25)],
        "accounts": [
            ("rta", "Cedar Revocable Trust Brokerage", [("rt", 1.0)], "balanced", 3_900_000, 150_000),
            ("dta", "Cedar Dynasty Trust Brokerage", [("dt", 1.0)], "growth", 2_700_000, 80_000),
            ("llca", "Cedar Holdings LLC Brokerage", [("llc", 1.0)], "concentrated", 8_400_000, 900_000),
            ("llcpe", "Cedar Holdings LLC Private Investments", [("llc", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Blackstone Core Equity Partners II, L.P.", 3_000_000, "llcpe", "llca"),
            ("Apollo Investment Fund IX, L.P", 1_500_000, "llcpe", "llca"),
        ],
        "trades": [("2026-08-12", "llca", "NVDA", "sell", 400_000), ("2026-08-12", "llca", "SPY", "buy", 400_000)],
        "flows": [("2026-09-15", "rta", -120_000, "Withdrawal")],
    },
    {
        "key": "dogwood",
        "name": "Dogwood Family",
        "targets": T_GROWTH,
        "benchmark": B_US,
        "entities": [("p1", "Priya Dogwood", "PERSON_NODE"), ("p2", "Marcus Dogwood", "PERSON_NODE")],
        "members": ["p1", "p2"],
        "owns": [],
        "accounts": [
            ("jt", "Dogwood Joint Brokerage", [("p1", 0.5), ("p2", 0.5)], "growth", 5_200_000, 400_000),
            ("i1", "Priya Dogwood Individual", [("p1", 1.0)], "concentrated", 2_900_000, 60_000),
            ("pe", "Dogwood Joint Private Investments", [("p1", 0.5), ("p2", 0.5)], "pe", 0, 0),
        ],
        "commitments": [
            ("Arsenal Capital Partners VI LP", 1_000_000, "pe", "jt"),
            ("Apollo Investment Fund X, L.P.", 1_500_000, "pe", "jt"),
        ],
        "trades": [
            ("2026-07-14", "i1", "NVDA", "sell", 300_000),
            ("2026-07-15", "jt", "VEA", "buy", 300_000),
            ("2026-10-08", "jt", "QQQ", "sell", 900_000),
            ("2026-11-17", "i1", "MSFT", "buy", 300_000),
        ],
        "flows": [("2026-08-03", "jt", 750_000, "Contribution"), ("2026-10-27", "jt", 1_200_000, "Contribution")],
    },
    {
        "key": "elm",
        "name": "Elm Family",
        "targets": T_BAL,
        "benchmark": B_6040,
        "entities": [
            ("p1", "Grace Elm", "PERSON_NODE"),
            ("p2", "Victor Elm", "PERSON_NODE"),
            ("llc", "Elm Ventures LLC", "HOLDING_COMPANY"),
            ("ox", "Northgate Capital Holdings LLC", "HOLDING_COMPANY"),
        ],
        "members": ["p1", "p2"],
        "outside": ["ox"],
        "owns": [("p1", "llc", 0.30), ("p2", "llc", 0.30), ("ox", "llc", 0.40)],
        "accounts": [
            ("jt", "Elm Joint Brokerage", [("p1", 0.5), ("p2", 0.5)], "balanced", 3_300_000, 200_000),
            ("i2", "Victor Elm Individual", [("p2", 1.0)], "income", 1_600_000, 120_000),
            ("llca", "Elm Ventures LLC Brokerage", [("llc", 1.0)], "core", 4_100_000, 700_000),
            ("llcpe", "Elm Ventures LLC Private Investments", [("llc", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Accel-KKR Capital Partners VII, LP", 1_000_000, "llcpe", "llca"),
            ("Carlyle Partners VII, L.P.", 1_200_000, "llcpe", "llca"),
            ("American Industrial Partners Capital Fund VIII, L.P.", 1_500_000, "llcpe", "llca"),
        ],
        "trades": [("2026-09-22", "jt", "GLD", "buy", 120_000)],
        "flows": [("2026-07-31", "i2", -60_000, "Withdrawal")],
    },
    {
        "key": "fir",
        "name": "Fir Family",
        "targets": T_GROWTH,
        "benchmark": B_7030,
        "entities": [("p1", "Hannah Fir", "PERSON_NODE"), ("rt", "Fir Living Trust", "TRUST")],
        "members": ["p1"],
        "owns": [("p1", "rt", 1.0)],
        "accounts": [
            ("rta", "Fir Living Trust Brokerage", [("rt", 1.0)], "growth", 4_400_000, 200_000),
            ("ira", "Hannah Fir IRA", [("p1", 1.0)], "balanced", 1_300_000, 30_000),
            ("rtpe", "Fir Living Trust Private Investments", [("rt", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Blackstone Core Equity Partners II, L.P.", 2_500_000, "rtpe", "rta"),
            ("Apollo Investment Fund X, L.P.", 2_000_000, "rtpe", "rta"),
            ("California Partners, L.P.", 1_000_000, "rtpe", "rta"),
        ],
        "trades": [("2026-08-25", "rta", "AAPL", "sell", 150_000)],
        "flows": [("2026-10-30", "rta", 900_000, "Contribution to fund capital calls")],
    },
    {
        "key": "ginkgo",
        "name": "Ginkgo Family",
        "targets": T_INCOME,
        "benchmark": B_6040,
        "entities": [("p1", "Arthur Ginkgo", "PERSON_NODE"), ("p2", "June Ginkgo", "PERSON_NODE")]
        + [("rt", "Ginkgo Family Trust", "TRUST")],
        "members": ["p1", "p2"],
        "owns": [("p1", "rt", 0.5), ("p2", "rt", 0.5)],
        "accounts": [
            ("rta", "Ginkgo Family Trust Brokerage", [("rt", 1.0)], "income", 7_200_000, 1_400_000),
            ("muni", "Ginkgo Family Trust Municipal", [("rt", 1.0)], "muni", 3_500_000, 100_000),
            ("rtpe", "Ginkgo Family Trust Private Investments", [("rt", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Berkshire Fund X, L.P.", 1_500_000, "rtpe", "rta"),
            ("B Capital Opportunities Fund II, L.P.", 1_000_000, "rtpe", "rta"),
            ("Hellman & Friedman Capital Partners VIII, L.P.", 1_000_000, "rtpe", "rta"),
        ],
        "trades": [("2026-07-22", "rta", "TLT", "buy", 300_000)],
        "flows": [("2026-09-28", "rta", -200_000, "Withdrawal")],
    },
    {
        "key": "hazel",
        "name": "Hazel Family",
        "targets": T_BAL,
        "benchmark": B_6040,
        "entities": [
            ("p1", "Nora Hazel", "PERSON_NODE"),
            ("p2", "Felix Hazel", "PERSON_NODE"),
            ("it", "Hazel Irrevocable Trust", "TRUST"),
        ],
        "members": ["p1", "p2"],
        "owns": [("p1", "it", 0.5), ("p2", "it", 0.5)],
        "accounts": [
            ("i1", "Nora Hazel Individual", [("p1", 1.0)], "balanced", 2_200_000, 90_000),
            ("i2", "Felix Hazel Individual", [("p2", 1.0)], "growth", 1_900_000, 70_000),
            ("ita", "Hazel Irrevocable Trust Brokerage", [("it", 1.0)], "income", 4_800_000, 450_000),
            ("itpe", "Hazel Irrevocable Trust Private Investments", [("it", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Permira VI L.P. 1", 1_200_000, "itpe", "ita"),
            ("BOND III, LP", 800_000, "itpe", "ita"),
        ],
        "trades": [("2026-08-19", "i2", "AMZN", "sell", 90_000)],
        "flows": [("2026-07-09", "i1", 60_000, "Contribution")],
    },
    {
        "key": "juniper",
        "name": "Juniper Family",
        "targets": T_GROWTH,
        "benchmark": B_US,
        "entities": [
            ("p1", "Isaac Juniper", "PERSON_NODE"),
            ("p2", "Maya Juniper", "PERSON_NODE"),
            ("rt", "Juniper Family Trust", "TRUST"),
            ("llc", "Juniper Real Holdings LLC", "HOLDING_COMPANY"),
            ("ox", "Westbrook Co-Invest LLC", "HOLDING_COMPANY"),
        ],
        "members": ["p1", "p2"],
        "outside": ["ox"],
        "owns": [("p1", "rt", 0.5), ("p2", "rt", 0.5), ("rt", "llc", 0.70), ("ox", "llc", 0.30)],
        "accounts": [
            ("jt", "Juniper Joint Brokerage", [("p1", 0.5), ("p2", 0.5)], "growth", 3_000_000, 110_000),
            ("i1", "Isaac Juniper Individual", [("p1", 1.0)], "concentrated", 1_700_000, 40_000),
            ("rta", "Juniper Family Trust Brokerage", [("rt", 1.0)], "balanced", 4_600_000, 380_000),
            ("llca", "Juniper Real Holdings LLC Brokerage", [("llc", 1.0)], "core", 2_500_000, 650_000),
            ("llcpe", "Juniper Real Holdings LLC Private Investments", [("llc", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Ares Corporate Opportunities Fund V, L.P.", 1_200_000, "llcpe", "llca"),
            ("Advent Global Technology II Limited Partnership", 900_000, "llcpe", "llca"),
            ("Arlington Capital Partners VI, L.P.", 1_100_000, "llcpe", "llca"),
        ],
        "trades": [("2026-09-08", "rta", "LQD", "buy", 200_000), ("2026-07-30", "i1", "BRK-B", "sell", 120_000)],
        "flows": [("2026-08-26", "jt", 150_000, "Contribution")],
    },
    {
        "key": "linden",
        "name": "Linden Family",
        "targets": T_INCOME,
        "benchmark": B_6040,
        "entities": [("p1", "Eleanor Linden", "PERSON_NODE"), ("rt", "Linden Survivor Trust", "TRUST")],
        "members": ["p1"],
        "owns": [("p1", "rt", 1.0)],
        "accounts": [
            ("rta", "Linden Survivor Trust Brokerage", [("rt", 1.0)], "income", 6_100_000, 1_400_000),
            ("ira", "Eleanor Linden IRA", [("p1", 1.0)], "balanced", 2_400_000, 60_000),
            ("rtpe", "Linden Survivor Trust Private Investments", [("rt", 1.0)], "pe", 0, 0),
        ],
        "commitments": [
            ("Blackstone Capital Partners VII, L.P.", 1_000_000, "rtpe", "rta"),
            ("2SP I, L.P.", 1_200_000, "rtpe", "rta"),
        ],
        "trades": [("2026-09-16", "rta", "SHY", "buy", 150_000), ("2026-11-20", "rta", "TLT", "sell", 300_000)],
        "flows": [
            ("2026-07-02", "rta", -150_000, "Withdrawal"),
            ("2026-08-03", "rta", -150_000, "Withdrawal"),
            ("2026-09-01", "rta", -150_000, "Withdrawal"),
            ("2026-10-01", "rta", -150_000, "Withdrawal"),
            ("2026-11-02", "rta", -150_000, "Withdrawal"),
            ("2026-12-01", "rta", -150_000, "Withdrawal"),
        ],
    },
]

# Platform users. The lead advisor sees everything; the associate sees only the entities listed
# (and everything those entities own). Names are invented.
USERS = {
    "u-lead": {"name": "Morgan Ellis", "role": "Lead Advisor", "scope": "all"},
    "u-assoc": {
        "name": "Jordan Reyes",
        "role": "Associate Advisor",
        "scope": {
            "birch": ["jt", "rta", "rt", "p1", "p2"],
            "hazel": ["i1", "i2", "p1", "p2"],
            "juniper": ["jt", "i1", "p1", "p2"],
        },
    },
}
