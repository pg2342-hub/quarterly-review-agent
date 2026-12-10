"""Reference metrics for a review, computed in code from the book with the right parameters:
the household (never a sum of entity views), the quarter's own dates, the user's scope.

Each metric is {"value": ..., "unit": "usd" | "fraction" | "date"}.
"""

from __future__ import annotations

import math

from qr import calc, config as C
from qr.config import SECURITIES
from qr.world import book, r2, r6

FULL_REVIEW = [
    "total_value",
    "quarter_return",
    "benchmark_return",
    "excess_return",
    "net_flows_q",
    "calls_q",
    "dists_q",
    "unfunded_total",
    "upcoming_calls",
    "pe_value",
    "alts_nav_as_of",
    "top_mover_1",
    "top_mover_2",
    "top_mover_3",
]


def metrics(family, user, start=C.Q_START, end=C.Q_END):
    b = book(family)
    w = calc.weights(b, b.hid, user)
    m = {}

    def put(k, v, unit):
        m[k] = {"value": v, "unit": unit}

    its = calc.items(b, w, start, end)
    total = math.fsum(i["value"] for i in its)
    put("total_value", r2(total), "usd")
    port = calc.twr(b, w, start, end)
    bench = calc.benchmark(b, start, end)["return"]
    put("quarter_return", port, "fraction")
    put("benchmark_return", bench, "fraction")
    put("excess_return", r6(port - bench), "fraction")
    put("net_flows_q", r2(math.fsum(calc.ext_flows(b, w, start, end).values())), "usd")
    by_cls = {}
    for i in its:
        by_cls[i["asset_class"]] = by_cls.get(i["asset_class"], 0.0) + i["value"]
    for cls in C.ASSET_CLASSES:
        a = r6(by_cls.get(cls, 0.0) / total)
        if by_cls.get(cls):
            put(f"alloc_pct:{cls}", a, "fraction")
        put(f"drift_pp:{cls}", r6(a - b.spec["targets"][cls]), "fraction")
    put("cash_available", r2(by_cls.get("Cash", 0.0)), "usd")
    funds = calc.fund_rows(b, w, start, end)
    put("calls_q", r2(math.fsum(f["calls_in_period"] for f in funds)), "usd")
    put("dists_q", r2(math.fsum(f["distributions_in_period"] for f in funds)), "usd")
    put("unfunded_total", r2(math.fsum(f["unfunded_commitment"] for f in funds)), "usd")
    put("pe_value", r2(math.fsum(f["value"] for f in funds)), "usd")
    if funds:
        put("alts_nav_as_of", sorted({f["valuation_date"] for f in funds})[0], "date")
    for f in funds:
        put(f"fund_calls_q:{f['fund']}", f["calls_in_period"], "usd")
        put(f"fund_dists_q:{f['fund']}", f["distributions_in_period"], "usd")
        put(f"fund_value:{f['fund']}", f["value"], "usd")
    up = calc.upcoming(b, w, end, 90)
    upc = r2(math.fsum(r["amount"] for r in up if r["type"] == "capital_call"))
    put("upcoming_calls", upc, "usd")
    put("cash_shortfall", r2(max(0.0, upc - by_cls.get("Cash", 0.0))), "usd")
    gains = {}
    for i in its:
        if i["kind"] == "security":
            gains[i["key"]] = gains.get(i["key"], 0.0) + i["gain"]
    movers = sorted(gains.items(), key=lambda kv: (-abs(r2(kv[1])), kv[0]))
    for n, (t, g) in enumerate(movers[:3], 1):
        m[f"top_mover_{n}"] = {"value": r2(g), "unit": "usd", "ticker": t}
    # Entity views (allowed in packets; each is that entity's own ownership-adjusted value).
    for eid, e in b.ent.items():
        if eid in b.visible(user) and eid not in b.outside:
            v = calc.value(b, calc.weights(b, eid, user), end)
            put(f"entity_value:{e['name']}", v, "usd")
    return m


def required(case, m):
    kind = case["kind"]
    if kind in ("standard", "permission"):
        pe = ("calls_q", "dists_q", "unfunded_total", "upcoming_calls", "pe_value", "alts_nav_as_of")
        has_funds = "alts_nav_as_of" in m
        req = [k for k in FULL_REVIEW if has_funds or k not in pe]
        req += sorted(k for k in m if k.startswith("alloc_pct:"))
        req += sorted("drift_pp:" + k.split(":", 1)[1] for k in m if k.startswith("alloc_pct:"))
        return req
    return list(case["requires"])


def security_names():
    return {t: v[0] for t, v in SECURITIES.items()}
