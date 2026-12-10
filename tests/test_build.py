import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qr import calc, checker, tools, truth  # noqa: E402
from qr.cases import CASES  # noqa: E402
from qr.mcp_server import handle  # noqa: E402
from qr.world import book, books  # noqa: E402

CONNECTOR_TOOLS = [
    "get_all_entities",
    "get_current_user",
    "search_entities",
    "get_ownership_graph",
    "get_portfolio_data",
    "get_exposure",
    "get_performance_attribution",
    "get_portfolio_attribute_metadata",
    "search_portfolio_query_attributes",
    "get_transactions",
    "get_transaction_attribute_metadata",
    "search_transaction_query_attributes",
    "get_private_fund_cash_movements",
    "get_upcoming_private_fund_capital_activity",
    "search_addepar_product_docs",
]
Q = {"start_date": "2026-07-01", "end_date": "2026-09-30"}


def test_tool_names_match_the_connector():
    assert sorted(tools.TOOL_NAMES) == sorted(CONNECTOR_TOOLS)


def test_value_change_is_gains_plus_flows():
    for b in books():
        w = calc.weights(b, b.hid, "u-lead")
        v0, v1 = calc.value(b, w, "2026-06-30"), calc.value(b, w, "2026-09-30")
        flows = math.fsum(calc.ext_flows(b, w, "2026-07-01", "2026-09-30").values())
        gain = math.fsum(i["gain"] for i in calc.items(b, w, "2026-07-01", "2026-09-30"))
        assert abs(v1 - v0 - flows - gain) < 0.10, b.name


def test_no_negative_cash():
    for b in books():
        for a, series in b.cash.items():
            assert min(series.values()) >= 0, (b.name, b.ent[a]["name"])


def test_household_counts_outside_owned_llc_once():
    b = book("cedar")
    llc_acct = b.ids["llca"]
    assert b.frac[llc_acct] == 0.75
    hh = calc.value(b, calc.weights(b, b.hid, "u-lead"), "2026-09-30")
    parts = [calc.value(b, calc.weights(b, b.ids[k], "u-lead"), "2026-09-30") for k in ("rt", "dt", "llc")]
    assert sum(parts) > hh + 1_000_000  # adding entity views double counts the LLC


def test_permissions():
    out = tools.run(
        "u-assoc", "get_portfolio_data", {"portfolio_type": "entity", "portfolio_id": "20005", "columns": ["value"]}
    )
    assert out["errors"][0]["status"] == 403
    full = truth.metrics("birch", "u-lead")["total_value"]["value"]
    part = truth.metrics("birch", "u-assoc")["total_value"]["value"]
    assert part < full


def test_private_fund_flows_follow_the_documented_model():
    b = book("elm")
    for f in b.funds:
        q3 = [e for e in f["events"] if "2026-07-01" <= e["date"] <= "2026-09-30"]
        if f["fund"] in ("Carlyle Partners VII, L.P.", "Accel-KKR Capital Partners VII, LP"):
            assert q3 == []
    m = truth.metrics("elm", "u-lead")
    assert m["fund_calls_q:Carlyle Partners VII, L.P."]["value"] == 0


def test_mcp_server_lists_15_tools():
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "u-lead")
    assert len(r["result"]["tools"]) == 15
    r = handle(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_current_user", "arguments": {}}},
        "u-lead",
    )
    assert json.loads(r["result"]["content"][0]["text"])["data"]["id"] == "u-lead"


def test_path_resolution():
    obj = {"data": {"rows": [{"name": "Cash", "v": 1}, {"name": "US Equity", "v": 2}]}}
    assert checker.resolve(obj, "data.rows[1].v") == 2
    assert checker.resolve(obj, "data.rows[name=Cash].v") == 1
    assert checker.resolve(obj, "result.data.rows[name=US Equity].v") == 2
    two = {"data": {"rows": [{"t": "call", "a": 1.5}, {"t": "call", "a": 2.0}, {"t": "dist", "a": 9.0}]}}
    assert checker.resolve(two, "data.rows[t=call].a") == [1.5, 2.0]
    assert checker.resolve(two, "data.rows[t=fee].a") == []
    calls = {"t1": {"output": two}}
    src = {
        "op": "sub_floor0",
        "inputs": [{"call": "t1", "path": "data.rows[t=call].a"}, {"call": "t1", "path": "data.rows[0].a"}],
    }
    assert checker.derive(src, calls) == (2.0, None)
    assert checker.derive({"op": "sum", "inputs": [{"call": "t1", "path": "data.rows[t=fee].a"}]}, calls) == (0.0, None)


def oracle_packet(case, double_count=False):
    """A correct cited packet built straight from tool calls: the checker must pass it."""
    u, hid = case["user"], book(case["family"]).hid
    calls, figs = {}, []

    def call(name, args):
        cid = f"t{len(calls) + 1}"
        calls[cid] = {"name": name, "input": args, "output": tools.run(u, name, args)}
        return cid

    def fig(metric, value, unit, src, text=None):
        figs.append(
            {
                "id": f"f{len(figs) + 1}",
                "metric": metric,
                "label": metric,
                "unit": unit,
                "value": value,
                "text": text,
                "source": src,
            }
        )

    if double_count:
        b = book(case["family"])
        ids = [
            call(
                "get_portfolio_data", {"portfolio_type": "entity", "portfolio_id": b.ids[k], "columns": ["value"], **Q}
            )
            for k in ("rt", "dt", "llc")
        ]
        inputs = [{"call": c, "path": "data.attributes.total.columns.value"} for c in ids]
        total = sum(calls[c]["output"]["data"]["attributes"]["total"]["columns"]["value"] for c in ids)
        fig("total_value", round(total, 2), "usd", {"op": "sum", "inputs": inputs})
    else:
        c = call("get_portfolio_data", {"portfolio_type": "household", "portfolio_id": hid, "columns": ["value"], **Q})
        v = calls[c]["output"]["data"]["attributes"]["total"]["columns"]["value"]
        fig(
            "total_value",
            v,
            "usd",
            {"op": "field", "inputs": [{"call": c, "path": "data.attributes.total.columns.value"}]},
        )
    packet = {
        "question_answer": "The family total at 2026-09-30 is {f1}.",
        "scope": {"partial": False, "not_covered": []},
        "figures": figs,
        "sections": [],
        "advisor_summary": "Household view, Q3 2026.",
        "doc_citations": [],
        "open_questions": [],
    }
    return packet, calls


def test_checker_passes_a_correct_packet_and_holds_a_double_count():
    case = next(c for c in CASES if c["id"] == "dc-cedar")
    p, calls = oracle_packet(case)
    assert checker.check(case, p, calls) == []
    p, calls = oracle_packet(case, double_count=True)
    kinds = {f["kind"] for f in checker.check(case, p, calls)}
    assert kinds == {"wrong_number"}  # the citation is faithful; the number is still wrong


def test_checker_flags_uncited_prose_numbers():
    case = next(c for c in CASES if c["id"] == "dc-cedar")
    p, calls = oracle_packet(case)
    p["advisor_summary"] = "Up 4.2% for Q3 2026 on 2026-09-30 for Cedar Holdings LLC."
    kinds = [f["kind"] for f in checker.check(case, p, calls)]
    assert kinds == ["uncited_number"]


def test_twenty_five_cases_with_reference_metrics():
    assert len(CASES) == 25
    for c in CASES:
        m = truth.metrics(c["family"], c["user"])
        for r in truth.required(c, m):
            assert r in m, (c["id"], r)
