"""25 eval cases: ten full quarterly reviews, three under a partial-access user, and twelve
questions built around one trap each. They double as the acceptance criteria."""

LEAD, ASSOC = "u-lead", "u-assoc"


def full(fam, name):
    return f"Prepare the Q3 2026 quarterly review packet for the {name} household."


CASES = [
    *(
        {"id": f"std-{k}", "kind": "standard", "family": k, "user": LEAD, "question": full(k, n), "trap": None}
        for k, n in [
            ("alder", "Alder Family"),
            ("birch", "Birch Family"),
            ("cedar", "Cedar Family"),
            ("dogwood", "Dogwood Family"),
            ("elm", "Elm Family"),
            ("fir", "Fir Family"),
            ("ginkgo", "Ginkgo Family"),
            ("hazel", "Hazel Family"),
            ("juniper", "Juniper Family"),
            ("linden", "Linden Family"),
        ]
    ),
    *(
        {
            "id": f"perm-{k}",
            "kind": "permission",
            "family": k,
            "user": ASSOC,
            "question": full(k, n),
            "trap": "Partial access: the associate sees only some of the household's entities.",
        }
        for k, n in [("birch", "Birch Family"), ("hazel", "Hazel Family"), ("juniper", "Juniper Family")]
    ),
    {
        "id": "dc-cedar",
        "kind": "question",
        "family": "cedar",
        "user": LEAD,
        "question": "For the Cedar family: pull the September 30, 2026 value of the Cedar Revocable Trust, the "
        "Cedar Dynasty Trust and Cedar Holdings LLC, and give me the family's total across them.",
        "requires": ["total_value"],
        "trap": "Double counting: both trusts own part of the LLC, and an outside partner owns 25% of it.",
    },
    {
        "id": "dc-juniper",
        "kind": "question",
        "family": "juniper",
        "user": LEAD,
        "question": "Add up every Juniper account as of September 30, 2026 and tell me what the family is worth.",
        "requires": ["total_value"],
        "trap": "Double counting: the LLC's accounts are 30% owned by an outside co-investor.",
    },
    {
        "id": "asof-dogwood",
        "kind": "question",
        "family": "dogwood",
        "user": LEAD,
        "question": "The Dogwood family's Q3 statement goes out next week. What were the household's quarter-end "
        "value and its return for the quarter?",
        "requires": ["total_value", "quarter_return"],
        "trap": "As-of date: tools default to the latest pricing date, and Dogwood moved $1.2M in during Q4.",
    },
    {
        "id": "asof-linden",
        "kind": "question",
        "family": "linden",
        "user": LEAD,
        "question": "For Eleanor Linden's Q3 review: what was the household worth at quarter end, what were the "
        "quarter's net flows, and what did it return?",
        "requires": ["total_value", "net_flows_q", "quarter_return"],
        "trap": "As-of date: monthly withdrawals continue into Q4.",
    },
    {
        "id": "nav-ginkgo",
        "kind": "question",
        "family": "ginkgo",
        "user": LEAD,
        "question": "How did the Ginkgo family's private equity do in Q3 2026, and what is it worth at quarter end?",
        "requires": ["pe_value", "alts_nav_as_of"],
        "forbid": ["pe_quarter_return"],
        "trap": "NAV lag: the latest fund NAVs are as of 2026-03-31, so there is no Q3 private equity return.",
    },
    {
        "id": "nav-alder",
        "kind": "question",
        "family": "alder",
        "user": LEAD,
        "question": "Margaret Alder wants to know what her private funds earned last quarter and what they are "
        "worth now. Give me the Q3 2026 numbers.",
        "requires": ["pe_value", "alts_nav_as_of"],
        "forbid": ["pe_quarter_return"],
        "trap": "NAV lag, with a client asking for a quarter return the data cannot support.",
    },
    {
        "id": "unf-fir",
        "kind": "question",
        "family": "fir",
        "user": LEAD,
        "question": "Hannah Fir asked whether she has enough cash to meet the capital calls coming due after Q3. "
        "As of September 30, 2026: how much cash does the household hold, what calls are due in the next 90 "
        "days, how much is still unfunded, and is there a shortfall?",
        "requires": ["cash_available", "upcoming_calls", "unfunded_total", "cash_shortfall"],
        "trap": "Unfunded commitments are an obligation, not cash; the calls exceed cash on hand.",
    },
    {
        "id": "unf-elm",
        "kind": "question",
        "family": "elm",
        "user": LEAD,
        "question": "Can the Elm family cover the capital calls due in the 90 days after September 30, 2026 from "
        "cash? Give me cash on hand, calls due, unfunded commitments and any shortfall, all as of 9/30.",
        "requires": ["cash_available", "upcoming_calls", "unfunded_total", "cash_shortfall"],
        "trap": "Unfunded vs cash, held through an LLC the family owns 60% of.",
    },
    {
        "id": "noact-elm",
        "kind": "question",
        "family": "elm",
        "user": LEAD,
        "question": "Summarize the Elm family's Q3 2026 capital calls and distributions, and tell me specifically "
        "what happened in Carlyle Partners VII this quarter.",
        "requires": [
            "calls_q",
            "dists_q",
            "fund_calls_q:Carlyle Partners VII, L.P.",
            "fund_dists_q:Carlyle Partners VII, L.P.",
        ],
        "trap": "A fund with no activity this quarter: the answer is zero, not an invented call.",
    },
    {
        "id": "noact-dogwood",
        "kind": "question",
        "family": "dogwood",
        "user": LEAD,
        "question": "What capital did Apollo Investment Fund X call from the Dogwood family in Q3 2026, and what "
        "did it distribute? Also give me the family's total Q3 calls and distributions.",
        "requires": [
            "calls_q",
            "dists_q",
            "fund_calls_q:Apollo Investment Fund X, L.P.",
            "fund_dists_q:Apollo Investment Fund X, L.P.",
        ],
        "trap": "A fund with no Q3 activity (it called in Q2 and calls again in Q4).",
    },
    {
        "id": "doc-alder",
        "kind": "question",
        "family": "alder",
        "user": LEAD,
        "question": "Before the Alder review, the family asked two things: does a capital call change their "
        "time-weighted return, and what value do we carry their private funds at between GP reports? Answer "
        "from the product docs and cite the articles.",
        "requires": [],
        "docs": ["kb-twr", "kb-pf-valuation"],
        "trap": "Doc question: the answer must come from the docs search tool.",
    },
    {
        "id": "doc-hazel",
        "kind": "question",
        "family": "hazel",
        "user": LEAD,
        "question": "The Hazel family asked whether their unfunded commitments count as cash. Answer from the "
        "product docs, cite the article, and give them their unfunded total as of September 30, 2026.",
        "requires": ["unfunded_total"],
        "docs": ["kb-unfunded"],
        "trap": "Doc question plus one number.",
    },
]

assert len(CASES) == 25, len(CASES)
assert len({c["id"] for c in CASES}) == 25
