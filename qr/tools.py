"""The stand-in tool layer: 15 read tools with the public connector's tool names, arguments and
outputs shaped after the platform's public REST docs (JSON:API entities, portfolio query trees,
transactions). There is no public sandbox, so every answer comes from the synthetic book in qr.world.

run(user, name, args) -> dict is the one entry point; the MCP server and the agent both use it.
"""

from __future__ import annotations

import json
import math

from qr import calc
from qr import config as C
from qr.config import SECURITIES
from qr.families import USERS
from qr.kb import DOCS
from qr.world import books, on_or_before, r2, r6

PORTFOLIO_ARGS = {
    "portfolio_type": {"type": "string", "enum": ["household", "entity"], "description": "household or entity"},
    "portfolio_id": {"type": "string", "description": "Household id or entity id"},
}
DATE = {"type": "string", "description": "YYYY-MM-DD"}

COLUMNS = {
    "value": ("Market value at the end date's close (ownership-adjusted).", "usd"),
    "allocation_percent": ("Row value divided by the portfolio total at the end date.", "fraction"),
    "time_weighted_return": (
        "Daily-linked time-weighted return over the period, net of fees. Portfolio total only.",
        "fraction",
    ),
    "net_external_flows": ("Contributions minus withdrawals over the period. Portfolio total only.", "usd"),
    "gain": ("Dollar gain over the period from price moves and income, excluding trades and flows.", "usd"),
    "unfunded_commitment": ("Commitment minus capital called to date for private funds, at the end date.", "usd"),
    "total_commitment": ("Total commitment to private funds.", "usd"),
    "valuation_date": ("Date of the last reported NAV for private funds.", "date"),
}
GROUPINGS = ("asset_class", "security", "account", "region")
TXN_ATTRS = {
    "trade_date": "Date the transaction settled on the platform.",
    "type": "buy, sell, dividend, fee, contribution, withdrawal, capital_call, distribution",
    "amount": "Signed cash amount in dollars, at the account (not ownership-adjusted).",
    "units": "Units bought or sold.",
    "price": "Price per unit for trades.",
    "security": "Ticker or fund name.",
    "account": "The account the transaction belongs to.",
}

TOOLS = [
    {
        "name": "get_current_user",
        "description": "The signed-in user: name, role and which entities they may see.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_all_entities",
        "description": "All entities the user may see (households, people, trusts, holding companies, accounts), "
        "with attributes. Optionally filter by model type.",
        "input_schema": {
            "type": "object",
            "properties": {
                "model_types": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["HOUSEHOLD", "PERSON_NODE", "TRUST", "HOLDING_COMPANY", "FINANCIAL_ACCOUNT"],
                    },
                }
            },
            "required": [],
        },
    },
    {
        "name": "search_entities",
        "description": "Find entities by name (case-insensitive substring).",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "get_ownership_graph",
        "description": "Ownership graph of the household containing an entity: nodes and ownership edges with percentages.",
        "input_schema": {
            "type": "object",
            "properties": {"entity_id": {"type": "string"}},
            "required": ["entity_id"],
        },
    },
    {
        "name": "get_portfolio_data",
        "description": "Portfolio query: columns of data for a household or entity, grouped and over a date range. "
        "Returns a tree with a total row and child rows per grouping. Use search_portfolio_query_attributes for "
        "available columns and groupings. end_date defaults to the latest pricing date; start_date defaults to "
        "the first date the platform holds.",
        "input_schema": {
            "type": "object",
            "properties": {
                **PORTFOLIO_ARGS,
                "columns": {"type": "array", "items": {"type": "string"}},
                "groupings": {"type": "array", "items": {"type": "string"}},
                "start_date": DATE,
                "end_date": DATE,
            },
            "required": ["portfolio_type", "portfolio_id", "columns"],
        },
    },
    {
        "name": "get_exposure",
        "description": "Exposure of a household or entity at a date by asset_class, region or security.",
        "input_schema": {
            "type": "object",
            "properties": {
                **PORTFOLIO_ARGS,
                "dimension": {"type": "string", "enum": ["asset_class", "region", "security"]},
                "date": DATE,
            },
            "required": ["portfolio_type", "portfolio_id", "dimension"],
        },
    },
    {
        "name": "get_performance_attribution",
        "description": "Portfolio return against the household's benchmark over a period, with gain and "
        "contribution by asset_class or security. Dates default as in get_portfolio_data.",
        "input_schema": {
            "type": "object",
            "properties": {
                **PORTFOLIO_ARGS,
                "level": {"type": "string", "enum": ["asset_class", "security"]},
                "start_date": DATE,
                "end_date": DATE,
            },
            "required": ["portfolio_type", "portfolio_id"],
        },
    },
    {
        "name": "get_portfolio_attribute_metadata",
        "description": "Metadata for one portfolio query column: description, output type, unit.",
        "input_schema": {
            "type": "object",
            "properties": {"attribute_key": {"type": "string"}},
            "required": ["attribute_key"],
        },
    },
    {
        "name": "search_portfolio_query_attributes",
        "description": "Search portfolio query columns and groupings by keyword.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "get_transactions",
        "description": "Transactions for a household or entity's accounts over a date range (amounts at the "
        "account, not ownership-adjusted). end_date defaults to the latest pricing date.",
        "input_schema": {
            "type": "object",
            "properties": {
                **PORTFOLIO_ARGS,
                "start_date": DATE,
                "end_date": DATE,
                "types": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["portfolio_type", "portfolio_id"],
        },
    },
    {
        "name": "get_transaction_attribute_metadata",
        "description": "Metadata for one transaction attribute.",
        "input_schema": {
            "type": "object",
            "properties": {"attribute_key": {"type": "string"}},
            "required": ["attribute_key"],
        },
    },
    {
        "name": "search_transaction_query_attributes",
        "description": "Search transaction attributes by keyword.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "get_private_fund_cash_movements",
        "description": "Private fund commitments for a household or entity, ownership-adjusted: commitment, "
        "unfunded commitment and NAV at the end date (with the NAV's valuation date), and capital calls and "
        "distributions in the period. Dates default as in get_portfolio_data.",
        "input_schema": {
            "type": "object",
            "properties": {**PORTFOLIO_ARGS, "start_date": DATE, "end_date": DATE},
            "required": ["portfolio_type", "portfolio_id"],
        },
    },
    {
        "name": "get_upcoming_private_fund_capital_activity",
        "description": "Capital calls and distributions due after as_of_date within days_ahead (default 90), "
        "ownership-adjusted. as_of_date defaults to the latest pricing date.",
        "input_schema": {
            "type": "object",
            "properties": {**PORTFOLIO_ARGS, "as_of_date": DATE, "days_ahead": {"type": "integer"}},
            "required": ["portfolio_type", "portfolio_id"],
        },
    },
    {
        "name": "search_addepar_product_docs",
        "description": "Search the product documentation. Returns the best matching articles with their ids.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
]
TOOL_NAMES = [t["name"] for t in TOOLS]


class ToolError(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status, self.detail = status, detail


def _err(status, detail):
    raise ToolError(status, detail)


def _visible_entities(user):
    out = []
    for b in books():
        vis = b.visible(user)
        out.append(("household", b, None))
        for eid, e in b.ent.items():
            if eid in vis:
                out.append(("entity", b, e))
    return out


def _entity_json(b, e):
    if e is None:
        return {
            "id": b.hid,
            "type": "entities",
            "attributes": {
                "original_name": b.name,
                "model_type": "HOUSEHOLD",
                "currency_factor": "USD",
                "target_allocation": dict(sorted(b.spec["targets"].items())),
                "benchmark": " / ".join(f"{round(w * 100)}% {t}" for t, w in sorted(b.spec["benchmark"].items())),
                "synthetic": True,
            },
        }
    attrs = {"original_name": e["name"], "model_type": e["model_type"], "currency_factor": "USD", "household_id": b.hid}
    if e["model_type"] == "FINANCIAL_ACCOUNT":
        attrs["account_kind"] = e["account_kind"]
    if e["id"] in b.outside:
        attrs["household_member"] = False
    return {"id": e["id"], "type": "entities", "attributes": attrs}


def _resolve(user, ptype, pid):
    pid = str(pid)
    for b in books():
        if ptype == "household" and pid == b.hid:
            return b, b.hid
        if ptype == "entity" and pid in b.ent:
            if pid not in b.visible(user):
                _err(403, f"You do not have permission to view entity {pid}.")
            if pid in b.outside:
                _err(403, f"Entity {pid} is outside the household; no data is shared.")
            return b, pid
    _err(404, f"No {ptype} with id {pid}.")


def _dates(args, end_key="end_date"):
    end = args.get(end_key) or C.TODAY
    start = args.get("start_date") or C.Q_START
    for d in (start, end):
        if not isinstance(d, str) or len(d) != 10:
            _err(400, f"Bad date {d!r}; use YYYY-MM-DD.")
    if end > C.TODAY:
        _err(400, f"end_date {end} is after the latest pricing date {C.TODAY}.")
    if start < C.Q_START:
        _err(400, f"start_date {start} is before the first date this platform holds ({C.Q_START}).")
    if start > end:
        _err(400, "start_date is after end_date.")
    return start, end


def get_current_user(user, args):
    u = USERS[user]
    if u["scope"] == "all":
        access = "ALL"
    else:
        access = []
        for b in books():
            vis = b.visible(user)
            if len(vis) < len(b.ent):
                access.append(
                    {
                        "household_id": b.hid,
                        "household": b.name,
                        "granted_entity_ids": sorted(vis),
                    }
                )
        access = {"default": "ALL households not listed", "restricted_households": access}
    first, last = u["name"].split(" ", 1)
    return {
        "data": {
            "id": user,
            "type": "users",
            "attributes": {"first_name": first, "last_name": last, "role": u["role"], "entity_access": access},
        }
    }


def get_all_entities(user, args):
    types = set(args.get("model_types") or [])
    rows = [_entity_json(b, e) for _, b, e in _visible_entities(user)]
    if types:
        rows = [r for r in rows if r["attributes"]["model_type"] in types]
    return {"data": rows, "meta": {"count": len(rows)}}


def search_entities(user, args):
    q = str(args.get("query", "")).lower().strip()
    rows = [_entity_json(b, e) for _, b, e in _visible_entities(user)]
    rows = [r for r in rows if q in r["attributes"]["original_name"].lower()]
    return {"data": rows, "meta": {"count": len(rows)}}


def get_ownership_graph(user, args):
    eid = str(args.get("entity_id", ""))
    for b in books():
        if eid == b.hid or eid in b.ent:
            vis = b.visible(user)
            nodes = [{"id": b.hid, "name": b.name, "model_type": "HOUSEHOLD", "access": "full"}]
            for e in b.ent.values():
                nodes.append(
                    {
                        "id": e["id"],
                        "name": e["name"],
                        "model_type": e["model_type"],
                        "household_member": e["id"] in b.members,
                        "access": "full" if e["id"] in vis and e["id"] not in b.outside else "none",
                    }
                )
            edges = [{"owner_id": b.hid, "owned_id": m, "ownership_percent": 1.0} for m in b.members]
            edges += [{"owner_id": o, "owned_id": t, "ownership_percent": p} for o, t, p in b.edges]
            return {"data": {"household_id": b.hid, "nodes": nodes, "edges": edges}}
    _err(404, f"No entity {eid}.")


def _group_key(it, g, b):
    if g == "asset_class":
        return it["asset_class"]
    if g == "security":
        return it["key"]
    if g == "account":
        return b.ent[it["account"]]["name"]
    return it["region"]


def get_portfolio_data(user, args):
    b, pid = _resolve(user, args.get("portfolio_type"), args.get("portfolio_id"))
    start, end = _dates(args)
    cols = list(args.get("columns") or ["value"])
    for c in cols:
        if c not in COLUMNS:
            _err(400, f"Unknown column {c!r}. Use search_portfolio_query_attributes.")
    groups = list(args.get("groupings") or [])
    if len(groups) > 2:
        _err(400, "At most two groupings.")
    for g in groups:
        if g not in GROUPINGS:
            _err(400, f"Unknown grouping {g!r}. Available: {', '.join(GROUPINGS)}.")
    w = calc.weights(b, pid, user)
    its = calc.items(b, w, start, end)
    total_value = math.fsum(i["value"] for i in its)
    funds = {f["fund"]: f for f in calc.fund_rows(b, w, start, end)}

    def colvals(sub, is_total):
        v = math.fsum(i["value"] for i in sub)
        fs = [funds[i["key"]] for i in sub if i["kind"] == "fund"]
        out = {}
        for c in cols:
            if c == "value":
                out[c] = r2(v)
            elif c == "allocation_percent":
                out[c] = r6(v / total_value) if total_value else None
            elif c == "time_weighted_return":
                out[c] = calc.twr(b, w, start, end) if is_total else None
            elif c == "net_external_flows":
                out[c] = r2(math.fsum(calc.ext_flows(b, w, start, end).values())) if is_total else None
            elif c == "gain":
                out[c] = r2(math.fsum(i["gain"] for i in sub))
            elif c == "unfunded_commitment":
                out[c] = r2(math.fsum(f["unfunded_commitment"] for f in fs))
            elif c == "total_commitment":
                out[c] = r2(math.fsum(f["commitment"] for f in fs))
            elif c == "valuation_date":
                ds = sorted({f["valuation_date"] for f in fs})
                out[c] = ds[0] if len(ds) == 1 else (ds or None)
        return out

    def tree(sub, level):
        if level >= len(groups):
            return []
        out = []
        for k in sorted({_group_key(i, groups[level], b) for i in sub}):
            part = [i for i in sub if _group_key(i, groups[level], b) == k]
            out.append(
                {
                    "name": k,
                    "grouping": groups[level],
                    "columns": colvals(part, False),
                    "children": tree(part, level + 1),
                }
            )
        return out

    return {
        "data": {
            "type": "portfolio_views",
            "attributes": {
                "portfolio_type": args.get("portfolio_type"),
                "portfolio_id": pid,
                "start_date": start,
                "end_date": on_or_before(end),
                "columns": cols,
                "groupings": groups,
                "total": {"name": "Total", "columns": colvals(its, True), "children": tree(its, 0)},
            },
        }
    }


def get_exposure(user, args):
    b, pid = _resolve(user, args.get("portfolio_type"), args.get("portfolio_id"))
    day = args.get("date") or C.TODAY
    _dates({"start_date": C.Q_START, "end_date": day})
    dim = args.get("dimension") or "asset_class"
    w = calc.weights(b, pid, user)
    rows = calc.holdings(b, w, day)
    tot = math.fsum(r[5] for r in rows)
    idx = {"asset_class": 3, "region": 4, "security": 2}.get(dim)
    if idx is None:
        _err(400, f"Unknown dimension {dim!r}.")
    agg = {}
    for r in rows:
        agg[r[idx]] = agg.get(r[idx], 0.0) + r[5]
    out = [{"name": k, "value": r2(v), "percent": r6(v / tot)} for k, v in sorted(agg.items())]
    return {"data": {"date": on_or_before(day), "dimension": dim, "total_value": r2(tot), "exposures": out}}


def get_performance_attribution(user, args):
    b, pid = _resolve(user, args.get("portfolio_type"), args.get("portfolio_id"))
    start, end = _dates(args)
    level = args.get("level") or "asset_class"
    if level not in ("asset_class", "security"):
        _err(400, f"Unknown level {level!r}.")
    w = calc.weights(b, pid, user)
    d0 = calc.prior_close(start)
    start_rows = calc.holdings(b, w, d0)
    v0 = math.fsum(r[5] for r in start_rows)
    its = calc.items(b, w, start, end)
    out = []
    if level == "security":
        for k in sorted({i["key"] for i in its if i["kind"] == "security"}):
            part = [i for i in its if i["key"] == k]
            g = math.fsum(i["gain"] for i in part)
            out.append(
                {
                    "security": k,
                    "name": SECURITIES[k][0],
                    "asset_class": SECURITIES[k][1],
                    "start_value": r2(math.fsum(r[5] for r in start_rows if r[2] == k)),
                    "end_value": r2(math.fsum(i["value"] for i in part)),
                    "gain": r2(g),
                    "contribution": r6(g / v0) if v0 else None,
                }
            )
    else:
        for k in C.ASSET_CLASSES:
            part = [i for i in its if i["asset_class"] == k]
            sv = math.fsum(r[5] for r in start_rows if r[3] == k)
            if not part and not sv:
                continue
            g = math.fsum(i["gain"] for i in part)
            out.append(
                {
                    "asset_class": k,
                    "start_value": r2(sv),
                    "end_value": r2(math.fsum(i["value"] for i in part)),
                    "gain": r2(g),
                    "contribution": r6(g / v0) if v0 else None,
                }
            )
    port = calc.twr(b, w, start, end)
    bench = calc.benchmark(b, start, end)
    return {
        "data": {
            "portfolio_id": pid,
            "start_date": start,
            "end_date": on_or_before(end),
            "portfolio_return": port,
            "benchmark": bench,
            "excess_return": r6(port - bench["return"]),
            "level": level,
            "rows": out,
        }
    }


def get_portfolio_attribute_metadata(user, args):
    k = args.get("attribute_key")
    if k in COLUMNS:
        desc, unit = COLUMNS[k]
        return {"data": {"key": k, "description": desc, "output_type": unit, "kind": "column"}}
    if k in GROUPINGS:
        return {"data": {"key": k, "description": f"Group rows by {k.replace('_', ' ')}.", "kind": "grouping"}}
    _err(404, f"No attribute {k!r}.")


def search_portfolio_query_attributes(user, args):
    q = str(args.get("query", "")).lower()
    words = [w for w in q.replace("_", " ").split() if w]
    out = []
    for k, (desc, unit) in COLUMNS.items():
        text = (k.replace("_", " ") + " " + desc).lower()
        if not words or any(w in text for w in words):
            out.append({"key": k, "kind": "column", "output_type": unit, "description": desc})
    for g in GROUPINGS:
        if not words or any(w in g.replace("_", " ") or w in "grouping group by" for w in words):
            out.append({"key": g, "kind": "grouping"})
    return {"data": out}


def get_transactions(user, args):
    b, pid = _resolve(user, args.get("portfolio_type"), args.get("portfolio_id"))
    start, end = _dates(args)
    types = set(args.get("types") or [])
    w = calc.weights(b, pid, user)
    rows = []
    for t in b.txns:
        if t["account"] not in w or not (start <= t["date"] <= end):
            continue
        if types and t["type"] not in types:
            continue
        rows.append(
            {
                "id": t["id"],
                "trade_date": t["date"],
                "type": t["type"],
                "account_id": t["account"],
                "account": b.ent[t["account"]]["name"],
                "security": t.get("ticker") or t.get("fund"),
                "units": t.get("units"),
                "price": t.get("price"),
                "amount": t["amount"],
                "memo": t.get("memo"),
            }
        )
    return {"data": rows, "meta": {"count": len(rows), "start_date": start, "end_date": end}}


def get_transaction_attribute_metadata(user, args):
    k = args.get("attribute_key")
    if k not in TXN_ATTRS:
        _err(404, f"No transaction attribute {k!r}.")
    return {"data": {"key": k, "description": TXN_ATTRS[k]}}


def search_transaction_query_attributes(user, args):
    q = str(args.get("query", "")).lower()
    out = [{"key": k, "description": d} for k, d in TXN_ATTRS.items() if not q or q in (k + " " + d).lower()]
    return {"data": out}


def get_private_fund_cash_movements(user, args):
    b, pid = _resolve(user, args.get("portfolio_type"), args.get("portfolio_id"))
    start, end = _dates(args)
    w = calc.weights(b, pid, user)
    rows = []
    for f in calc.fund_rows(b, w, start, end):
        mv = [
            {"date": d, "type": "capital_call", "gross_amount": a, "amount": r2(a * f["ownership_percent"])}
            for d, a in f["calls"]
        ]
        mv += [
            {"date": d, "type": "distribution", "gross_amount": a, "amount": r2(a * f["ownership_percent"])}
            for d, a in f["distributions"]
        ]
        rows.append(
            {
                "fund_id": f["fund_id"],
                "fund": f["fund"],
                "vintage": f["vintage"],
                "holding_account_id": f["account_id"],
                "ownership_percent": f["ownership_percent"],
                "commitment": f["commitment"],
                "unfunded_commitment": f["unfunded_commitment"],
                "nav": f["value"],
                "valuation_date": f["valuation_date"],
                "calls_in_period": f["calls_in_period"],
                "distributions_in_period": f["distributions_in_period"],
                "movements": sorted(mv, key=lambda m: (m["date"], m["type"])),
            }
        )
    return {"data": {"start_date": start, "end_date": on_or_before(end), "funds": rows}}


def get_upcoming_private_fund_capital_activity(user, args):
    b, pid = _resolve(user, args.get("portfolio_type"), args.get("portfolio_id"))
    as_of = args.get("as_of_date") or C.TODAY
    _dates({"start_date": C.Q_START, "end_date": as_of})
    days = int(args.get("days_ahead") or 90)
    w = calc.weights(b, pid, user)
    return {"data": {"as_of_date": as_of, "days_ahead": days, "activity": calc.upcoming(b, w, as_of, days)}}


def search_addepar_product_docs(user, args):
    q = str(args.get("query", "")).lower()
    words = {w.strip("?,.") for w in q.split() if len(w) > 2}
    scored = []
    for d in DOCS:
        text = (d["title"] + " " + d["body"]).lower()
        s = sum(text.count(w) for w in words)
        if s:
            scored.append((-s, d["id"], d))
    scored.sort()
    return {"data": [{"id": d["id"], "title": d["title"], "text": d["body"]} for _, _, d in scored[:3]]}


FUNCS = {name: globals()[name] for name in TOOL_NAMES}


def run(user, name, args):
    """Run one tool. Errors come back as JSON:API-style error objects, never exceptions."""
    if name not in FUNCS:
        return {"errors": [{"status": 404, "detail": f"Unknown tool {name}."}]}
    try:
        return FUNCS[name](user, dict(args or {}))
    except ToolError as e:
        return {"errors": [{"status": e.status, "detail": e.detail}]}


def dumps(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))
