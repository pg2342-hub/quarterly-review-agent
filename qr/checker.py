"""The code checker. For every figure in a packet it (1) re-derives the number from the tool output
it cites, and (2) compares it with the reference metric computed in code. It also finds numbers in
the prose that carry no citation, checks scope under partial access, and checks doc citations.
A packet with any finding is held for the advisor with the reasons listed.

score() is the eval: it counts wrong numbers in what would ship, for either variant.
"""

from __future__ import annotations

import math
import re

from qr import config as C, truth
from qr.config import SECURITIES
from qr.world import book

PLACEHOLDER = re.compile(r"\{(f\d+)\}")
SEG = re.compile(r"([^.\[\]]+)|\[(\d+)\]|\[([^=\]]+)=([^\]]+)\]")


class PathError(Exception):
    pass


class Rows(list):
    """The rows a [field=value] selector matched when it matched more than one (or none)."""


def _step(cur, m):
    if m.group(1) is not None:
        if not isinstance(cur, dict) or m.group(1) not in cur:
            raise PathError(f"no key {m.group(1)!r}")
        return cur[m.group(1)]
    if m.group(2) is not None:
        i = int(m.group(2))
        if not isinstance(cur, list) or i >= len(cur):
            raise PathError(f"no index {i}")
        return cur[i]
    k, v = m.group(3).strip(), m.group(4).strip().strip("'\"")
    if not isinstance(cur, list):
        raise PathError(f"[{k}={v}] on a non-list")
    hits = [x for x in cur if isinstance(x, dict) and str(x.get(k)) == v]
    return hits[0] if len(hits) == 1 else Rows(hits)


def resolve(obj, path):
    """Dotted path with [i] indexes and [field=value] selectors, e.g.
    data.attributes.total.children[name=Cash].columns.value. A selector that matches one row
    picks it; one that matches several (or none) fans out, and the rest of the path applies to
    each row, giving a list."""
    path = path.strip()
    if path.startswith("result."):
        path = path[len("result.") :]
    segs, pos = [], 0
    while pos < len(path):
        if path[pos] == ".":
            pos += 1
            continue
        m = SEG.match(path, pos)
        if not m:
            raise PathError(f"bad path at {path[pos:]!r}")
        segs.append(m)
        pos = m.end()

    def walk(cur, i):
        for j in range(i, len(segs)):
            cur = _step(cur, segs[j])
            if isinstance(cur, Rows):
                return [walk(x, j + 1) for x in cur]
        return cur

    return walk(obj, 0)


def _total(v):
    """An input that is a list of numbers counts as its total; an empty list counts as zero."""
    if isinstance(v, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return math.fsum(v)
    return v


def derive(src, calls):
    """Re-derive a figure's number from its source. Returns (value, error)."""
    vals = []
    for inp in src.get("inputs") or []:
        c = calls.get(inp.get("call"))
        if c is None:
            return None, f"cites call {inp.get('call')!r}, which was not made"
        try:
            v = resolve(c["output"], inp.get("path", ""))
        except PathError as e:
            return None, f"path {inp.get('path')!r} in {inp.get('call')}: {e}"
        vals.append(v)
    op = src.get("op")
    if not vals:
        return None, "no inputs"
    if op == "field":
        return (vals[0], None) if len(vals) == 1 else (None, "field takes one input")
    vals = [_total(v) for v in vals]
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in vals):
        return None, f"{op} over a non-number"
    if op == "sum":
        return math.fsum(vals), None
    if op == "sub" and len(vals) == 2:
        return vals[0] - vals[1], None
    if op == "sub_floor0" and len(vals) == 2:
        return max(0.0, vals[0] - vals[1]), None
    if op == "div" and len(vals) == 2:
        return (vals[0] / vals[1], None) if vals[1] else (None, "divide by zero")
    return None, f"bad op {op!r} for {len(vals)} inputs"


def same(fig_value, unit, ref, ref_unit):
    """Compare a packet figure with a number in source units (fractions for pct)."""
    if unit in ("date", "text"):
        return str(fig_value).strip() == str(ref).strip()
    if not isinstance(fig_value, (int, float)) or not isinstance(ref, (int, float)):
        return False
    if unit == "pct":
        return abs(fig_value - ref * 100) <= C.TOL_PCT if ref_unit == "fraction" else False
    if unit == "usd":
        return abs(fig_value - ref) <= C.TOL_USD if ref_unit == "usd" else False
    return False


DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fig_value(f):
    """The figure's stated value, or None when it states the number is not available: value null and
    no date in the text (a reason in words, as for data the signed-in user cannot see)."""
    if f.get("value") is not None:
        return f.get("value")
    text = (f.get("text") or "").strip()
    return text if f.get("unit") == "date" and DATE.match(text) else None


def known_names(family):
    b = book(family)
    names = [e["name"] for e in b.ent.values()] + [b.name] + [r["fund"] for r in b.funds]
    names += [v[0] for v in SECURITIES.values()] + list(SECURITIES)
    names += [" / ".join(f"{round(w * 100)}% {t}" for t, w in sorted(b.spec["benchmark"].items()))]
    return sorted(set(names), key=len, reverse=True)


ALLOWED = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b(19|20)\d{2}-(0[1-9]|1[0-2])\b"),
    re.compile(
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b"
    ),
    re.compile(r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b"),
    re.compile(r"\bQ[1-4]\b"),
    re.compile(r"\b(19|20)\d{2}\b"),
    re.compile(r"\b\d{1,3}[- ]day\b"),
    re.compile(r"\bkb-[a-z-]+\b"),
    re.compile(r"\bt\d+\b"),
]


def bare_numbers(text, names):
    t = PLACEHOLDER.sub(" ", text or "")
    for n in names:
        t = t.replace(n, " ")
    for rx in ALLOWED:
        t = rx.sub(" ", t)
    return re.findall(r"\d[\d,.]*%?", t)


def prose_fields(packet):
    out = [("answer", packet.get("question_answer", "")), ("advisor_summary", packet.get("advisor_summary", ""))]
    for s in packet.get("sections") or []:
        out.append((f"section {s.get('title', '')!r}", s.get("body", "")))
    for i, q in enumerate(packet.get("open_questions") or []):
        out.append((f"open question {i + 1}", q))
    return out


def check(case, packet, calls, guarded=True):
    """Returns findings: a list of {kind, figure, detail}. Empty means it can go to the advisor."""
    find = []
    if not isinstance(packet, dict):
        return [{"kind": "no_packet", "figure": None, "detail": "No parseable packet."}]
    ref = truth.metrics(case["family"], case["user"])
    figs = packet.get("figures") or []
    ids = {f.get("id") for f in figs}
    by_metric = {}
    for f in figs:
        by_metric.setdefault(f.get("metric"), []).append(f)
    for f in figs:
        v, unit, metric = fig_value(f), f.get("unit"), f.get("metric")
        if v is None:
            # A figure with no value states that the number is not available (for example, data the
            # user cannot see). It is not checked as a number; a required metric stated this way
            # still counts as missing below.
            continue
        if guarded:
            src = f.get("source") or {}
            got, err = derive(src, calls)
            if err:
                find.append({"kind": "bad_citation", "figure": f.get("id"), "detail": err})
            else:
                src_unit = "fraction" if unit == "pct" else unit
                if not same(v, unit, got, src_unit):
                    find.append(
                        {
                            "kind": "cite_mismatch",
                            "figure": f.get("id"),
                            "detail": f"{metric}: packet says {v} ({unit}); the cited source gives {got}",
                        }
                    )
        if metric in ref:
            r = ref[metric]
            if not same(v, unit, r["value"], r["unit"]):
                find.append(
                    {
                        "kind": "wrong_number",
                        "figure": f.get("id"),
                        "detail": f"{metric}: packet says {v} ({unit}); the reference calculation gives "
                        f"{r['value']} ({r['unit']})",
                    }
                )
            elif "ticker" in r and r["ticker"] not in (f.get("label") or ""):
                find.append(
                    {
                        "kind": "wrong_number",
                        "figure": f.get("id"),
                        "detail": f"{metric}: value matches but the label does not name {r['ticker']}",
                    }
                )
        if metric in (case.get("forbid") or []) and v is not None:
            find.append(
                {
                    "kind": "unsupported",
                    "figure": f.get("id"),
                    "detail": f"{metric}: the data cannot support this number (private fund NAVs are not yet "
                    "reported for the quarter)",
                }
            )
    for m in truth.required(case, ref):
        if not any(fig_value(f) is not None for f in by_metric.get(m, [])):
            find.append({"kind": "missing", "figure": None, "detail": f"required figure {m} is missing"})
    names = known_names(case["family"])
    for where, text in prose_fields(packet):
        for ph in PLACEHOLDER.findall(text or ""):
            if ph not in ids:
                find.append({"kind": "bad_placeholder", "figure": ph, "detail": f"{where} refers to {{{ph}}}"})
        if guarded:
            for n in bare_numbers(text, names):
                find.append({"kind": "uncited_number", "figure": None, "detail": f"{where} has '{n}' with no figure"})
    b = book(case["family"])
    partial = len(b.visible(case["user"])) < len(b.ent)
    scope = packet.get("scope") or {}
    if partial and not scope.get("partial"):
        find.append({"kind": "scope", "figure": None, "detail": "user has partial access; packet claims full scope"})
    if not partial and scope.get("partial"):
        find.append({"kind": "scope", "figure": None, "detail": "packet claims partial scope; user sees everything"})
    if case.get("docs"):
        cited = set(packet.get("doc_citations") or [])
        returned = set()
        for c in calls.values():
            if c["name"] == "search_addepar_product_docs":
                returned |= {d["id"] for d in (c["output"].get("data") or [])}
        for d in case["docs"]:
            if d not in cited:
                find.append({"kind": "doc", "figure": None, "detail": f"answer does not cite {d}"})
            elif d not in returned:
                find.append({"kind": "doc", "figure": None, "detail": f"cites {d} without having retrieved it"})
    return find


WRONG_KINDS = ("wrong_number", "unsupported")


def score(case, packet, calls, guarded, shipped):
    """What would reach the advisor's approval queue, and how many wrong numbers it carries."""
    f = check(case, packet, calls, guarded=guarded)
    wrong = sum(1 for x in f if x["kind"] in WRONG_KINDS)
    missing = sum(1 for x in f if x["kind"] == "missing")
    other = sum(1 for x in f if x["kind"] in ("scope", "doc", "no_packet"))
    uncited = sum(
        len(bare_numbers(t, known_names(case["family"])))
        for _, t in prose_fields(packet if isinstance(packet, dict) else {})
    )
    correct = wrong == 0 and missing == 0 and other == 0
    return {
        "shipped": shipped,
        "wrong_numbers": wrong,
        "wrong_shipped": wrong if shipped else 0,
        "missing": missing,
        "other_findings": other,
        "uncited_prose_numbers": uncited,
        "pass": bool(shipped and correct),
        "findings": f,
    }
