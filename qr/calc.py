"""The stand-in platform's calculations. Tools call these; the reference metrics call the same code
with the parameters a correct review would use.
"""

from __future__ import annotations

import datetime as dt
import math

from qr import config as C
from qr.world import on_or_before, prices, r2, r6, trading_days


def prior_close(start_date):
    """Returns start from the close before start_date."""
    d = (dt.date.fromisoformat(start_date) - dt.timedelta(days=1)).isoformat()
    return on_or_before(max(d, C.PRIOR_END))


def weights(b, portfolio_id, user):
    """Account fractions seen from a household or entity, limited to what the user may see."""
    vis = b.visible(user)
    w = b.owned_by(portfolio_id)
    return {a: f for a, f in w.items() if a in vis and f}


def value(b, w, day):
    d = on_or_before(day)
    return r2(math.fsum(b.account_value[a][d] * f for a, f in w.items()))


def holdings(b, w, day):
    """Rows of (account, kind, key, asset_class, region, value) at a date, ownership-adjusted."""
    from qr.config import SECURITIES

    d = on_or_before(day)
    rows = []
    for a, f in sorted(w.items()):
        for t, v in sorted(b.sec_value[a][d].items()):
            _, cls, region = SECURITIES[t]
            rows.append((a, "security", t, cls, region, v * f))
        if b.cash[a][d]:
            rows.append((a, "cash", "USD Cash", "Cash", "US", b.cash[a][d] * f))
        for rec in b.funds:
            if rec["account"] == a:
                rows.append((a, "fund", rec["fund"], "Private Equity", "Global", b.fund_nav[rec["id"]][d] * f))
    return rows


def ext_flows(b, w, start_date, end_date):
    """Contributions and withdrawals by day (ownership-adjusted)."""
    out = {}
    for t in b.txns:
        if t["type"] in ("contribution", "withdrawal") and start_date <= t["date"] <= end_date and t["account"] in w:
            out[t["date"]] = out.get(t["date"], 0.0) + t["amount"] * w[t["account"]]
    return out


def twr(b, w, start_date, end_date):
    d0 = prior_close(start_date)
    d1 = on_or_before(end_date)
    days = [d for d in trading_days() if d0 <= d <= d1]
    flows = ext_flows(b, w, start_date, end_date)
    growth = 1.0
    prev = math.fsum(b.account_value[a][d0] * f for a, f in w.items())
    for d in days[1:]:
        v = math.fsum(b.account_value[a][d] * f for a, f in w.items())
        base = prev + flows.get(d, 0.0)
        growth *= v / base
        prev = v
    return r6(growth - 1)


def security_gains(b, w, start_date, end_date):
    """Dollar gain per (account, ticker) over the period: price change on units held plus dividends.
    Also fees per account (negative). Private funds have no gain until the GP re-marks."""
    P = prices()
    d0 = prior_close(start_date)
    d1 = on_or_before(end_date)
    days = [d for d in trading_days() if d0 <= d <= d1]
    gains = {}
    for a, f in w.items():
        for i in range(1, len(days)):
            p, d = days[i - 1], days[i]
            for t, u in b.units[a][p].items():
                g = u * (P[t]["close"][d] - P[t]["close"][p]) + u * P[t]["div"].get(d, 0.0)
                gains[(a, t)] = gains.get((a, t), 0.0) + g * f
    fees = {}
    for t in b.txns:
        if t["type"] == "fee" and t["account"] in w and start_date <= t["date"] <= end_date:
            fees[t["account"]] = fees.get(t["account"], 0.0) + t["amount"] * w[t["account"]]
    return gains, fees


def items(b, w, start_date, end_date):
    """Holdings at the end date plus period gain, one item per (account, holding)."""
    from qr.config import SECURITIES

    gains, fees = security_gains(b, w, start_date, end_date)
    out = []
    seen = set()
    for a, kind, key, cls, region, v in holdings(b, w, end_date):
        g = gains.get((a, key), 0.0) if kind == "security" else fees.get(a, 0.0) if kind == "cash" else 0.0
        out.append(
            {"account": a, "kind": kind, "key": key, "asset_class": cls, "region": region, "value": v, "gain": g}
        )
        seen.add((a, key))
    for (a, t), g in sorted(gains.items()):
        if (a, t) not in seen:
            _, cls, region = SECURITIES[t]
            out.append(
                {
                    "account": a,
                    "kind": "security",
                    "key": t,
                    "asset_class": cls,
                    "region": region,
                    "value": 0.0,
                    "gain": g,
                }
            )
    for a, g in sorted(fees.items()):
        if (a, "USD Cash") not in seen:
            out.append(
                {
                    "account": a,
                    "kind": "cash",
                    "key": "USD Cash",
                    "asset_class": "Cash",
                    "region": "US",
                    "value": 0.0,
                    "gain": g,
                }
            )
    return out


def benchmark(b, start_date, end_date):
    P = prices()
    d0 = prior_close(start_date)
    d1 = on_or_before(end_date)
    comps = []
    for t, wt in sorted(b.spec["benchmark"].items()):
        r = P[t]["adj"][d1] / P[t]["adj"][d0] - 1
        comps.append({"ticker": t, "weight": wt, "return": r6(r)})
    total = r6(math.fsum(c["weight"] * c["return"] for c in comps))
    name = " / ".join(f"{round(c['weight'] * 100)}% {c['ticker']}" for c in comps)
    return {"name": name, "components": comps, "return": total}


def fund_rows(b, w, start_date, end_date):
    """Per commitment, ownership-adjusted: commitment, unfunded and NAV at end_date, flows in the window."""
    d1 = on_or_before(end_date)
    out = []
    for rec in b.funds:
        f = w.get(rec["account"])
        if not f:
            continue
        st = rec["start"]
        called = math.fsum(e["amount"] for e in rec["events"] if e["kind"] == "capital_call" and e["date"] <= end_date)
        calls = [e for e in rec["events"] if e["kind"] == "capital_call" and start_date <= e["date"] <= end_date]
        dists = [e for e in rec["events"] if e["kind"] == "distribution" and start_date <= e["date"] <= end_date]
        out.append(
            {
                "fund_id": rec["id"],
                "fund": rec["fund"],
                "vintage": rec["vintage"],
                "account_id": rec["account"],
                "ownership_percent": r6(f),
                "commitment": r2(st["commitment"] * f),
                "unfunded_commitment": r2(max(0.0, st["unfunded"] - called) * f),
                "value": r2(b.fund_nav[rec["id"]][d1] * f),
                "valuation_date": st["valuation_date"],
                "calls": [(e["date"], e["amount"]) for e in calls],
                "distributions": [(e["date"], e["amount"]) for e in dists],
                "calls_in_period": r2(math.fsum(e["amount"] for e in calls) * f),
                "distributions_in_period": r2(math.fsum(e["amount"] for e in dists) * f),
            }
        )
    return out


def upcoming(b, w, as_of, days_ahead):
    end = (dt.date.fromisoformat(as_of) + dt.timedelta(days=days_ahead)).isoformat()
    rows = []
    for rec in b.funds:
        f = w.get(rec["account"])
        if not f:
            continue
        for e in rec["events"]:
            if as_of < e["date"] <= end:
                rows.append(
                    {
                        "fund_id": rec["id"],
                        "fund": rec["fund"],
                        "type": e["kind"],
                        "status": "noticed" if e["notice_date"] <= as_of else "projected",
                        "notice_date": e["notice_date"],
                        "due_date": e["date"],
                        "gross_amount": e["amount"],
                        "ownership_percent": r6(f),
                        "amount": r2(e["amount"] * f),
                    }
                )
    rows.sort(key=lambda r: (r["due_date"], r["fund"]))
    return rows
