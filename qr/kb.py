"""Stand-in product docs for the docs search tool. Written for this build in plain words; they
describe how the stand-in platform computes things, not any vendor's actual documentation."""

DOCS = [
    {
        "id": "kb-twr",
        "title": "Time-weighted return",
        "body": "Time-weighted return (TWR) links daily returns so that money moving in or out does not "
        "change the result. Each day's return is the closing value divided by the prior close plus that "
        "day's external flows. External flows are contributions and withdrawals only. Advisory fees are "
        "not flows, so returns are net of fees. Capital calls and distributions move money between a cash "
        "account and a fund inside the same portfolio, so they are internal and do not change TWR by themselves.",
    },
    {
        "id": "kb-pf-valuation",
        "title": "How private funds are valued between GP reports",
        "body": "A private fund is carried at the general partner's last reported net asset value (NAV), "
        "shown with its valuation date. Until the next report arrives, the platform rolls that NAV forward: "
        "capital calls are added and distributions are subtracted at cost. No gain or loss is recorded until "
        "the GP reports. GPs usually report 90 to 120 days after quarter end, so at a quarter-end review the "
        "latest NAV is often one or two quarters old. A fund's quarter return is not meaningful until its "
        "valuation date reaches the quarter end; report the valuation date next to the value.",
    },
    {
        "id": "kb-unfunded",
        "title": "Commitments, unfunded commitments and capital calls",
        "body": "A commitment is the amount an investor agreed to invest in a private fund. Paid-in capital is "
        "what has been called so far. The unfunded commitment is commitment minus paid-in capital, floored at "
        "zero. It is an obligation the investor must be ready to fund when the GP calls it, not cash and not an "
        "asset. Cash available to meet a call is the cash balance in the funding accounts; compare it with calls "
        "due in the coming period.",
    },
    {
        "id": "kb-upcoming",
        "title": "Upcoming capital activity",
        "body": "Upcoming capital activity lists calls and distributions due after an as-of date, within a "
        "look-ahead window (90 days by default). Items the GP has already noticed are marked noticed; items "
        "the platform expects from the fund's schedule are marked projected. The as-of date defaults to the "
        "latest pricing date, so a review for an earlier quarter must pass that quarter's end date.",
    },
    {
        "id": "kb-ownership",
        "title": "Ownership, households and avoiding double counting",
        "body": "Entities own other entities and accounts in percentages. A household view counts each "
        "account once, at the household's share: if a trust owns 40% of an LLC, the trust view shows 40% of "
        "the LLC's accounts, and the household view counts only the share its members own. Adding up separate "
        "entity views (for example two trusts and the LLC they both own) counts the LLC more than once. "
        "For a family total, query the household.",
    },
    {
        "id": "kb-dates",
        "title": "Dates in portfolio queries",
        "body": "Every portfolio query takes a start date and an end date. If the end date is left out, the "
        "query runs to the latest pricing date, not to the last quarter end. If the start date is left out, "
        "returns and flows run from the first date the platform holds. Values are as of the end date's close. "
        "For a quarterly review, pass the quarter's first and last calendar days.",
    },
    {
        "id": "kb-permissions",
        "title": "Permissions and partial views",
        "body": "A user sees only the entities they have been granted. A household query by a user with "
        "partial access returns only the accounts that user may see, and totals are totals of that view, "
        "not of the whole household. The current user's access list says which entities are granted. A review "
        "prepared under partial access should say which entities it does not cover.",
    },
    {
        "id": "kb-allocation",
        "title": "Allocation and drift from target",
        "body": "Allocation percent is a group's value divided by the portfolio total at the end date. A "
        "household's target allocation is stored as an attribute on the household, as fractions by asset "
        "class. Drift is actual allocation minus target, in percentage points.",
    },
    {
        "id": "kb-benchmark",
        "title": "Benchmarks",
        "body": "Each household has a benchmark blend of index funds with fixed weights. The blend's return "
        "for a period is the weighted sum of each component's total return (price plus dividends) over the "
        "same dates as the portfolio. Excess return is portfolio TWR minus benchmark return.",
    },
    {
        "id": "kb-gain",
        "title": "Gain and contribution by holding",
        "body": "Gain is the dollar change in a holding's value over the period from price moves and income, "
        "excluding money moved in or out by trades. Contribution is gain divided by the portfolio's starting "
        "value. Fees show as a negative gain on cash. Private funds show no gain until the GP reports a new NAV.",
    },
]
