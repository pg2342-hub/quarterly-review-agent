"""Build the stand-in platform's whole book from the cached data: entities, ownership, daily holdings,
transactions and private fund cash flows. Everything is deterministic.

Values are in dollars. Daily valuation uses real closes; dividends are credited to cash on the
ex-date (units held at the prior close). Private funds carry CalPERS's 2026-03-31 NAV, scaled to the
family's commitment and rolled forward by calls and distributions, the way a platform shows a fund
between GP reports.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
from functools import cache
from pathlib import Path

from qr import config as C
from qr.families import FAMILIES, STYLES, USERS

ROOT = Path(__file__).resolve().parents[1]


def r2(x):
    return round(x + 0.0, 2)


def r6(x):
    return round(x + 0.0, 6)


# ---------------------------------------------------------------- source data


@cache
def prices():
    out = {}
    for p in sorted((ROOT / "data/raw/prices").glob("*.json")):
        d = json.loads(p.read_text())
        out[d["ticker"]] = {
            "close": {r[0]: r[1] for r in d["rows"]},
            "adj": {r[0]: r[2] for r in d["rows"]},
            "div": {k: v for k, v in d["dividends"]},
        }
    return out


@cache
def trading_days():
    days = sorted(prices()["SPY"]["close"])
    return [d for d in days if C.PRIOR_END <= d <= C.PRICE_END]


def on_or_after(day):
    for d in trading_days():
        if d >= day:
            return d
    raise ValueError(day)


def on_or_before(day):
    best = None
    for d in trading_days():
        if d <= day:
            best = d
    if best is None:
        raise ValueError(day)
    return best


@cache
def calpers():
    rows = {}
    with open(ROOT / "data/raw/calpers/pep_funds.csv") as f:
        for r in csv.DictReader(f):
            rows[r["fund"]] = {
                "fund": r["fund"],
                "vintage": int(r["vintage"]),
                "committed": int(r["committed"]),
                "cash_in": int(r["cash_in"]),
                "cash_out": int(r["cash_out"]),
                "remaining": int(r["cash_out_and_remaining"]) - int(r["cash_out"]),
                "net_irr": r["net_irr"],
                "multiple": r["multiple"],
            }
    return rows


# ---------------------------------------------------------------- private fund model


def quarter_of(day):
    return (int(day[5:7]) - 1) // 3 + 1


def pe_schedule(fund, commitment):
    """Scaled CalPERS position at 2026-03-31, then calls and distributions for 2026Q2 through 2027Q1.

    Returns (start, events). Events are dicts with date, notice_date, kind, amount (dollars).
    """
    f = calpers()[fund]
    s = commitment / f["committed"]
    paid = round(f["cash_in"] * s)
    start = {
        "commitment": commitment,
        "scale": s,
        "paid_in": paid,
        "distributed": round(f["cash_out"] * s),
        "nav": round(f["remaining"] * s),
        "unfunded": max(0, commitment - paid),
        "valuation_date": C.CALPERS_AS_OF,
    }
    unfunded, nav = start["unfunded"], start["nav"]
    events = []
    for year, q in ((2026, 2), (2026, 3), (2026, 4), (2027, 1)):
        age = year - f["vintage"]
        even = f["vintage"] % 2 == 0
        call_q = q in (1, 3) if even else q in (2, 4)
        if call_q and unfunded > 0:
            rc = C.RATE_OF_CONTRIBUTION.get(age, 0.5)
            amt = round(unfunded * (1 - (1 - rc) ** 0.5))
            if amt > 0:
                due = f"{year}-{C.CALL_DAY[q]}"
                notice = (dt.date.fromisoformat(due) - dt.timedelta(days=C.NOTICE_DAYS)).isoformat()
                events.append({"date": due, "notice_date": notice, "kind": "capital_call", "amount": amt})
                unfunded -= amt
                nav += amt
        if not call_q and age >= 4 and nav > 0:
            rd = min(1.0, (age / C.RD_LIFE) ** C.RD_BOW)
            amt = round(nav * (1 - (1 - rd) ** 0.5))
            if amt > 0:
                day = f"{year}-{C.DIST_DAY[q]}"
                notice = (dt.date.fromisoformat(day) - dt.timedelta(days=C.NOTICE_DAYS)).isoformat()
                events.append({"date": day, "notice_date": notice, "kind": "distribution", "amount": amt})
                nav -= amt
    return start, events


# ---------------------------------------------------------------- the book


class Book:
    """One family's household on the stand-in platform."""

    def __init__(self, idx, spec):
        self.spec = spec
        self.key = spec["key"]
        self.name = spec["name"]
        self.hid = str(100 * (idx + 1))
        self.ids = {}
        self.ent = {}  # id -> entity dict
        n = 1
        for k, name, mtype in spec["entities"]:
            self.ids[k] = f"{self.hid}{n:02d}"
            self.ent[self.ids[k]] = {"id": self.ids[k], "key": k, "name": name, "model_type": mtype}
            n += 1
        for a in spec["accounts"]:
            self.ids[a[0]] = f"{self.hid}{n:02d}"
            self.ent[self.ids[a[0]]] = {
                "id": self.ids[a[0]],
                "key": a[0],
                "name": a[1],
                "model_type": "FINANCIAL_ACCOUNT",
                "account_kind": "private_investments" if a[3] == "pe" else "brokerage",
            }
            n += 1
        self.edges = [(self.ids[o], self.ids[t], p) for o, t, p in spec["owns"]]
        for a in spec["accounts"]:
            for o, p in a[2]:
                self.edges.append((self.ids[o], self.ids[a[0]], p))
        self.members = [self.ids[m] for m in spec["members"]]
        self.outside = [self.ids[m] for m in spec.get("outside", [])]
        self.frac = self._fractions()
        self.accounts = [self.ids[a[0]] for a in spec["accounts"]]
        self._simulate()

    def _fractions(self):
        frac = {m: 1.0 for m in self.members}
        changed = True
        while changed:
            changed = False
            for e in self.ent:
                if e in self.members:
                    continue
                v = math.fsum(frac.get(o, 0.0) * p for o, t, p in self.edges if t == e)
                if abs(frac.get(e, -1) - v) > 1e-12:
                    frac[e] = v
                    changed = True
        return {k: round(v, 10) for k, v in frac.items()}

    # ------------------------------------------------------------ simulation

    def _simulate(self):
        P = prices()
        days = trading_days()
        d0 = days[0]
        self.units = {}  # account -> {day: {ticker: units}}
        self.cash = {}  # account -> {day: cash}
        self.txns = []
        self.funds = []  # commitments
        units = {}
        cash = {}
        for a in self.spec["accounts"]:
            acc = self.ids[a[0]]
            units[acc] = {}
            cash[acc] = float(a[5])
            if a[3] != "pe":
                for t, w in sorted(STYLES[a[3]].items()):
                    units[acc][t] = math.floor(a[4] * w / P[t]["close"][d0])
                # Leftover from whole-share rounding stays in cash.
                spent = math.fsum(u * P[t]["close"][d0] for t, u in units[acc].items())
                cash[acc] += a[4] - spent
                cash[acc] = r2(cash[acc])
        # Private funds: scaled CalPERS start plus scheduled events.
        events = []  # (day, order, account, kind, payload)
        for i, (fund, commit, pe_acc, cash_acc) in enumerate(self.spec["commitments"]):
            start, evs = pe_schedule(fund, commit)
            fid = f"{self.hid}F{i + 1}"
            rec = {
                "id": fid,
                "fund": fund,
                "vintage": calpers()[fund]["vintage"],
                "account": self.ids[pe_acc],
                "cash_account": self.ids[cash_acc],
                "start": start,
                "events": evs,
            }
            self.funds.append(rec)
        for t in self.spec["trades"]:
            events.append((on_or_after(t[0]), 2, self.ids[t[1]], "trade", t))
        for fl in self.spec["flows"]:
            events.append((on_or_after(fl[0]), 1, self.ids[fl[1]], "flow", fl))
        for acc_spec in self.spec["accounts"]:
            if acc_spec[3] == "pe":
                continue
            for q_day, base_day in (("2026-07-15", C.PRIOR_END), ("2026-10-15", C.Q_END)):
                events.append((on_or_after(q_day), 3, self.ids[acc_spec[0]], "fee", base_day))
        for rec in self.funds:
            for ev in rec["events"]:
                if ev["date"] > C.PRIOR_END and ev["date"] <= C.PRICE_END:
                    events.append((on_or_after(ev["date"]), 0, rec["cash_account"], "pe", (rec, ev)))
        events.sort(key=lambda e: (e[0], e[1], e[2], json.dumps(e[4], sort_keys=True, default=str)))
        self.fund_nav = {rec["id"]: {} for rec in self.funds}
        nav = {}
        for rec in self.funds:
            n = rec["start"]["nav"]
            for ev in rec["events"]:
                if ev["date"] <= C.PRIOR_END:
                    n += ev["amount"] if ev["kind"] == "capital_call" else -ev["amount"]
            nav[rec["id"]] = n
        self.account_value = {}  # account -> {day: value}
        self.sec_value = {}  # account -> {day: {ticker: value}}
        prev_day = None
        for d in days:
            if prev_day is not None:
                # Dividends on the ex-date, on units held at the prior close.
                for acc in units:
                    for t, u in sorted(units[acc].items()):
                        amt = P[t]["div"].get(d)
                        if amt and u:
                            cash[acc] = r2(cash[acc] + u * amt)
                            self._txn(d, acc, "dividend", r2(u * amt), ticker=t, units=None)
                for day, _, acc, kind, payload in [e for e in events if e[0] == d]:
                    if kind == "flow":
                        cash[acc] = r2(cash[acc] + payload[2])
                        self._txn(
                            d, acc, "contribution" if payload[2] > 0 else "withdrawal", r2(payload[2]), memo=payload[3]
                        )
                    elif kind == "trade":
                        _, _, t, side, dollars = payload
                        px = P[t]["close"][d]
                        u = math.floor(dollars / px)
                        if side == "sell":
                            u = min(u, units[acc].get(t, 0))
                            units[acc][t] = units[acc].get(t, 0) - u
                            cash[acc] = r2(cash[acc] + u * px)
                            self._txn(d, acc, "sell", r2(u * px), ticker=t, units=u, price=px)
                        else:
                            units[acc][t] = units[acc].get(t, 0) + u
                            cash[acc] = r2(cash[acc] - u * px)
                            self._txn(d, acc, "buy", r2(-u * px), ticker=t, units=u, price=px)
                    elif kind == "fee":
                        base = self.account_value[acc][payload]
                        fee = r2(base * 0.0025)
                        cash[acc] = r2(cash[acc] - fee)
                        self._txn(d, acc, "fee", -fee, memo="Quarterly advisory fee, 0.25% of prior quarter-end value")
                    elif kind == "pe":
                        rec, ev = payload
                        if ev["kind"] == "capital_call":
                            cash[acc] = r2(cash[acc] - ev["amount"])
                            nav[rec["id"]] += ev["amount"]
                            self._txn(d, acc, "capital_call", -ev["amount"], fund=rec["fund"], fund_id=rec["id"])
                        else:
                            cash[acc] = r2(cash[acc] + ev["amount"])
                            nav[rec["id"]] -= ev["amount"]
                            self._txn(d, acc, "distribution", ev["amount"], fund=rec["fund"], fund_id=rec["id"])
            for acc in units:
                sv = {t: r2(u * P[t]["close"][d]) for t, u in units[acc].items() if u}
                self.sec_value.setdefault(acc, {})[d] = sv
                self.units.setdefault(acc, {})[d] = {t: u for t, u in units[acc].items() if u}
                self.cash.setdefault(acc, {})[d] = cash[acc]
                pe_val = math.fsum(nav[r["id"]] for r in self.funds if r["account"] == acc)
                self.account_value.setdefault(acc, {})[d] = r2(math.fsum(sv.values()) + cash[acc] + pe_val)
            for rec in self.funds:
                self.fund_nav[rec["id"]][d] = nav[rec["id"]]
            prev_day = d

    def _txn(self, day, acc, kind, amount, **kw):
        n = len(self.txns) + 1
        self.txns.append(
            {"id": f"T{self.hid}{n:04d}", "date": day, "account": acc, "type": kind, "amount": amount, **kw}
        )

    # ------------------------------------------------------------ views

    def visible(self, user):
        """Entity ids the user may see in this household."""
        scope = USERS[user]["scope"]
        if scope == "all":
            return set(self.ent)
        keys = scope.get(self.key)
        if keys is None:
            return set(self.ent)
        return {self.ids[k] for k in keys}

    def owned_by(self, eid):
        """Account fractions as seen from one entity (ownership flows down the graph)."""
        if eid == self.hid:
            return {a: self.frac.get(a, 0.0) for a in self.accounts}
        if self.ent[eid]["model_type"] == "FINANCIAL_ACCOUNT":
            return {eid: 1.0}
        f = {eid: 1.0}
        order = list(self.ent)
        changed = True
        while changed:
            changed = False
            for e in order:
                if e == eid:
                    continue
                v = math.fsum(f.get(o, 0.0) * p for o, t, p in self.edges if t == e)
                if v and abs(f.get(e, 0.0) - v) > 1e-12:
                    f[e] = v
                    changed = True
        return {a: round(f.get(a, 0.0), 10) for a in self.accounts if f.get(a)}


@cache
def books():
    return tuple(Book(i, s) for i, s in enumerate(FAMILIES))


def book(key_or_id):
    for b in books():
        if key_or_id in (b.key, b.hid) or key_or_id in b.ent:
            return b
    raise KeyError(key_or_id)
