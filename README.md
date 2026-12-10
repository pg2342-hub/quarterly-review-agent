# Quarterly Review Agent

[![ci](https://github.com/pg2342-hub/quarterly-review-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/pg2342-hub/quarterly-review-agent/actions/workflows/ci.yml)

Agent that drafts a family's quarterly review from portfolio tools, with every number traced to the call it came from and re-checked in code.

Demo page: https://pranavgudise.dev/quarterly-review-agent/

Before a quarterly review, an advisor pulls performance, allocation, private fund activity and transactions for a family whose money sits across people, trusts, an LLC and a dozen accounts. An agent with portfolio tools can draft that packet in minutes, but one wrong number in front of a client costs more than the time saved, and the usual wrong numbers come from asking the right tool the wrong way: adding entity views that own each other, leaving the end date on today instead of quarter end, quoting a private fund NAV that is two quarters old as if it were current, or counting unfunded commitments as cash. This build makes every number in the packet carry the tool call and field it came from, has code re-derive it and compare it with a reference calculation, and holds anything that fails for the advisor. Nothing reaches a client without the advisor's approval.

**Stand-in platform.** The wealth platform this mirrors has a public MCP connector and public REST docs but no public sandbox; access needs client credentials. So `qr/tools.py` is a stand-in: 15 read tools with the connector's public tool names, arguments and outputs shaped after the public REST docs (JSON:API entities, portfolio query trees with columns and groupings, transactions, private fund activity). Every answer comes from the synthetic book in `qr/world.py`. It also runs as a stdio MCP server (`python -m qr.mcp_server`).

## Results

RESULTS

## The flow

| Step | What happens | Code |
| --- | --- | --- |
| 1. Data | Real daily closes and dividends for 26 tickers; real CalPERS private equity fund figures; ten synthetic families built on them | `scripts/fetch_prices.py`, `scripts/fetch_calpers.py`, `qr/families.py`, `qr/world.py` |
| 2. Tools | 15 read tools over the book: entities, ownership graph, portfolio query, exposure, attribution against the household's benchmark, transactions, private fund cash movements, upcoming capital activity, docs search; permission-aware | `qr/tools.py`, `qr/calc.py`, `qr/kb.py`, `qr/mcp_server.py` |
| 3. Agent | Claude calls the tools and returns the packet as JSON. Every figure names its metric, the call id and field path it came from, and the operation for computed figures (sum, difference, ratio) | `qr/agent.py` |
| 4. Checker | Replays each cited path against the tool output, compares each figure with the reference calculation (household view, the quarter's dates, the user's access), rejects digits in prose that are not figure placeholders, checks scope and doc citations. Findings go back to the agent once; a packet that still fails is held | `qr/checker.py`, `qr/truth.py` |
| 5. Eval | 25 cases (below), three runs, against a baseline: the same model, tools and domain prompt with no citations, no checker and no repair round | `qr/cases.py`, `scripts/run_eval.py`, `scripts/assemble.py` |
| 6. Page | Approval queue with clickable citations, holds, every case, sources | `scripts/build_demo.py`, `docs/` |

## The 25 cases (acceptance criteria)

- 10 full quarterly reviews, one per family: performance against benchmark, allocation and drift for every asset class held, private fund calls, distributions, unfunded commitments, NAV and its as-of date, calls due in the next 90 days, net flows and the top three movers.
- 3 full reviews by an associate advisor who can see only part of the household: the packet must say it is partial and report only what that user can see.
- 2 double counting questions: two trusts own parts of an LLC that an outside partner also owns, or the LLC's accounts are 30% owned outside the family.
- 2 as-of date questions: the tools default to the latest pricing date (2026-12-09), and these families moved money in Q4.
- 2 NAV lag questions: the latest fund NAVs are as of 2026-03-31, so there is no Q3 private equity return to report.
- 2 unfunded commitment questions: cash on hand against calls due, where unfunded commitments are an obligation, not cash.
- 2 no-activity questions: a fund that neither called nor distributed in Q3.
- 2 docs questions answered from the docs search tool, with the article cited.

A case clears when its packet reaches the approval queue with every required figure present and equal to the reference (to the dollar, and to 0.01 percentage points), the right scope and the right doc citations. Gate: zero wrong numbers shipped, and at least 23 of 25 cleared on each of three runs.

The reference calculation covers the review's standard metrics. Figures outside that list, and the prose around the numbers, are checked for traceability only: every number must be a cited figure.

## Data

- Prices: daily close, adjusted close and dividends for 26 tickers (ETFs and large caps, plus the ACWI, AGG, SPY and BIL benchmark sleeves), 2026-06-01 to 2026-12-09, from the public Yahoo Finance chart endpoint, fetched 2026-12-10. Each file in `data/raw/prices/` records its URL and fetch date.
- Private funds: CalPERS Private Equity Program Fund Performance Review (https://www.calpers.ca.gov/investments/about-investment-office/investment-organization/pep-fund-performance), all 485 active funds as of 2026-03-31, fetched 2026-12-10 (`data/raw/calpers/`). Each family commitment is scaled down from CalPERS's own commitment, cash in, cash out and remaining value.
- After 2026-03-31 there is no reported data, so calls and distributions follow a documented schedule (`qr/config.py`): a simplified Takahashi and Alexander model where each fund acts twice a year in alternating quarters set by its vintage year, calls take the half-year rate of contribution from the unfunded commitment, and distributions start at fund age 4. NAV is never re-marked; the last reported NAV is rolled forward by calls and distributions, which is what a platform shows between GP reports.
- Families, people, entities, accounts, ownership percentages, trades, flows and users are synthetic and invented. Units are whole shares bought at the real 2026-06-30 close.
- The docs search tool reads ten short articles written for this build (`qr/kb.py`) on how the stand-in computes things; they are not any vendor's documentation.

## Run it yourself

```bash
pip install -r requirements.txt
pytest -q
python scripts/assemble.py          # re-check the recorded runs in code, no API calls
python scripts/build_demo.py
python -m qr.mcp_server             # the stand-in tools as a stdio MCP server
ANTHROPIC_API_KEY=... python scripts/run_eval.py --variants guarded,baseline --runs 3
```

Model calls go through the Message Batches API, one batch per round for every open conversation, with the system prompt and tool schemas cached (1-hour TTL). A recorded case whose prompt, tools, schema, model, case and data are unchanged is reused, never paid for twice. CI runs the tests and re-checks every recorded run in code: each recorded tool call is replayed and must hash to what the model saw, and the committed outputs must rebuild byte for byte.
