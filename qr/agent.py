"""The agent: Claude calls the stand-in tools and drafts a review packet.

Two variants share the model, tools, domain prompt and packet shape:
  guarded   every figure cites the tool call and field it came from; the code checker re-derives
            each one; findings go back to the agent once; anything still failing is held.
  baseline  same packet without citations, no checker, no repair: what it drafts is what ships.

All model calls go through the Message Batches API, one batch per round for every open
conversation, with the system prompt and tool schemas cached.
"""

from __future__ import annotations

import json
import time

from qr import checker, config as C, tools

DOMAIN = """You prepare quarterly review material for wealth advisors from a portfolio platform. You work only through the platform's tools. An advisor reviews everything you produce and approves it before anything reaches a client; you never address the client directly.

The platform holds household, person, trust, holding company and account entities, positions, transactions and private fund activity. The latest pricing date is 2026-12-09, and tools default their end date to it. Today is 2026-12-10. The review quarter is Q3 2026 (2026-07-01 to 2026-09-30) unless the advisor says otherwise.

When you are unsure how the platform computes something (ownership, private fund values, dates, returns, permissions, commitments), search the product docs before you rely on it.

Report every number in a figure. Each figure has a metric key from this list, or "other":
- total_value, quarter_return, benchmark_return, excess_return, net_flows_q (household, for the quarter)
- alloc_pct:<asset class>, drift_pp:<asset class> (allocation and allocation minus target, at quarter end; asset classes: US Equity, International Equity, Fixed Income, Real Assets, Private Equity, Cash)
- calls_q, dists_q (private fund capital calls and distributions in the quarter), unfunded_total, pe_value (private fund value at quarter end), alts_nav_as_of (date of the private fund NAV), upcoming_calls (capital calls due in the 90 days after quarter end)
- fund_calls_q:<fund name>, fund_dists_q:<fund name>, fund_value:<fund name> (one fund, name exactly as the platform gives it)
- cash_available (household cash at quarter end, all accounts the user can see), cash_shortfall (upcoming_calls minus cash_available, floored at zero). If one account pays the calls, show its cash as "other" as well.
- top_mover_1, top_mover_2, top_mover_3 (the three securities with the largest absolute dollar gain or loss in the quarter, largest first; the label names the ticker)
- entity_value:<entity name> (one entity's own view)
A full quarterly review packet includes every metric in the first three bullets (alloc_pct for each asset class held, drift_pp for all six), plus the top movers. A specific question needs only the figures that answer it.

Units: "usd" values in dollars; "pct" values in percent (the platform returns fractions: 0.0123 is 1.23); "date" and "text" go in the text field with value null.

The packet: question_answer answers the advisor's question directly. sections hold the review (for a full review: performance against benchmark, allocation and drift, alternatives activity, notable transactions). advisor_summary is a short note for the advisor. scope.partial is true only if the signed-in user cannot see the whole household, with not_covered naming what is missing. doc_citations lists the ids of doc articles you relied on. open_questions lists what the advisor should confirm.

When you have what you need, reply with the packet as JSON only."""

CITATIONS = """
Every figure must carry its source so code can re-derive it:
- Each tool result arrives as {"call_id": "t3", "result": {...}}. Cite it by call_id.
- path points into "result": dotted keys, [i] list indexes, or [field=value] to pick a list row, e.g. data.attributes.total.children[name=Cash].columns.value or data.funds[fund=BOND III, LP].calls_in_period. If [field=value] matches several rows (or none), the path gives a list, e.g. data.activity[type=capital_call].amount lists every call amount.
- op "field" takes one input. "sum" adds inputs; "sub" is first minus second; "sub_floor0" is first minus second floored at zero; "div" is first over second. In these four ops an input that is a list of numbers counts as its total, and an empty list counts as zero, so a zero that comes from an empty list cites that list. Use these when a figure is computed, never compute in your head.
- Use the listed metric key whenever a figure has that meaning (a shortfall is cash_shortfall, even if you also show the signed difference as "other"). A number you cannot get because the data is not visible goes in text with value null and needs no source.
- value must equal what the source gives: dollars to the cent, percents to two decimals.
In question_answer, sections, advisor_summary and open_questions, write numbers only as figure placeholders like {f3}. Digits may appear only in dates, years, quarter labels like Q3, and names. A checker re-derives every figure and rejects any number in the prose that is not a placeholder."""


def system_prompt(variant):
    return DOMAIN + (CITATIONS if variant == "guarded" else "")


def _figure_schema(variant):
    props = {
        "id": {"type": "string"},
        "metric": {"type": "string"},
        "label": {"type": "string"},
        "unit": {"type": "string", "enum": ["usd", "pct", "date", "text"]},
        "value": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        "text": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    }
    if variant == "guarded":
        props["source"] = {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["field", "sum", "sub", "sub_floor0", "div"]},
                "inputs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"call": {"type": "string"}, "path": {"type": "string"}},
                        "required": ["call", "path"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["op", "inputs"],
            "additionalProperties": False,
        }
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def packet_schema(variant):
    return {
        "type": "object",
        "properties": {
            "question_answer": {"type": "string"},
            "scope": {
                "type": "object",
                "properties": {
                    "partial": {"type": "boolean"},
                    "not_covered": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["partial", "not_covered"],
                "additionalProperties": False,
            },
            "figures": {"type": "array", "items": _figure_schema(variant)},
            "sections": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
                    "required": ["title", "body"],
                    "additionalProperties": False,
                },
            },
            "advisor_summary": {"type": "string"},
            "doc_citations": {"type": "array", "items": {"type": "string"}},
            "open_questions": {"type": "array", "items": {"type": "string"}},
        },
        "required": [
            "question_answer",
            "scope",
            "figures",
            "sections",
            "advisor_summary",
            "doc_citations",
            "open_questions",
        ],
        "additionalProperties": False,
    }


def tool_defs():
    return [dict(t) for t in tools.TOOLS]


def params(variant, messages):
    return {
        "model": C.MODEL,
        "max_tokens": C.MAX_TOKENS,
        "system": [
            {"type": "text", "text": system_prompt(variant), "cache_control": {"type": "ephemeral", "ttl": "1h"}}
        ],
        "tools": tool_defs(),
        "messages": messages,
        "output_config": {"effort": C.EFFORT, "format": {"type": "json_schema", "schema": packet_schema(variant)}},
        "cache_control": {"type": "ephemeral", "ttl": "1h"},
    }


def prompt_fingerprint(variant):
    return json.dumps([system_prompt(variant), tool_defs(), packet_schema(variant), C.MODEL, C.EFFORT], sort_keys=True)


def first_message(case):
    return [{"role": "user", "content": case["question"]}]


def repair_message(findings):
    lines = "\n".join(f"- {f['kind']}: {f['detail']}" + (f" ({f['figure']})" if f["figure"] else "") for f in findings)
    return (
        "The checker held this packet. Findings:\n"
        + lines
        + "\nFix every finding (call tools again if you need to) and reply with the full corrected packet as JSON only."
    )


# ---------------------------------------------------------------- the batched loop

PRICE = {"in": 4.0, "out": 20.0, "cache_read": 0.20, "cache_write_1h": 8.0}  # $/M tokens, Opus 5.5 list
BATCH_DISCOUNT = 0.5
USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def cost(u):
    return (
        BATCH_DISCOUNT
        * (
            u["input_tokens"] * PRICE["in"]
            + u["output_tokens"] * PRICE["out"]
            + u["cache_read_input_tokens"] * PRICE["cache_read"]
            + u["cache_creation_input_tokens"] * PRICE["cache_write_1h"]
        )
        / 1e6
    )


class Convo:
    def __init__(self, cid, case, variant):
        self.cid, self.case, self.variant = cid, case, variant
        self.messages = first_message(case)
        self.calls = {}  # call_id -> {name, input, output}
        self.call_order = []
        self.usage = {k: 0 for k in USAGE_KEYS}
        self.rounds = 0
        self.repairs = 0
        self.retries = 0
        self.done = False
        self.packet = None
        self.draft_findings = None
        self.final_findings = None
        self.stop = None
        self.batch_seconds = 0.0
        self.texts = []  # visible assistant text, for the transcript

    def add_usage(self, msg):
        for k in USAGE_KEYS:
            self.usage[k] += getattr(msg.usage, k, 0) or 0

    def take(self, msg):
        """Apply one assistant message. Returns nothing; sets done when the conversation ends."""
        self.rounds += 1
        self.add_usage(msg)
        content = [b.to_dict() for b in msg.content]
        self.messages.append({"role": "assistant", "content": content})
        if msg.stop_reason == "tool_use":
            results = []
            for b in msg.content:
                if b.type != "tool_use":
                    continue
                cid = f"t{len(self.calls) + 1}"
                out = tools.run(self.case["user"], b.name, b.input)
                self.calls[cid] = {"name": b.name, "input": b.input, "output": out}
                self.call_order.append(cid)
                body = json.dumps({"call_id": cid, "result": out}, sort_keys=True, separators=(",", ":"))
                results.append(
                    {"type": "tool_result", "tool_use_id": b.id, "content": body, "is_error": "errors" in out}
                )
            self.messages.append({"role": "user", "content": results})
            if self.rounds >= C.MAX_ROUNDS:
                self.finish(None, "max_rounds")
            return
        if msg.stop_reason != "end_turn":
            self.finish(None, msg.stop_reason)
            return
        text = "".join(b.text for b in msg.content if b.type == "text")
        try:
            packet = json.loads(text)
        except json.JSONDecodeError:
            self.finish(None, "bad_json")
            return
        if self.variant == "baseline":
            self.finish(packet, "end_turn")
            return
        f = checker.check(self.case, packet, self.calls, guarded=True)
        if self.draft_findings is None:
            self.draft_findings = f
            self.draft_packet = packet
        if f and self.repairs < 1:
            self.repairs += 1
            self.messages.append({"role": "user", "content": repair_message(f)})
            return
        self.finish(packet, "end_turn")

    def finish(self, packet, stop):
        self.packet, self.stop, self.done = packet, stop, True

    def record(self):
        return {
            "variant": self.variant,
            "rounds": self.rounds,
            "repairs": self.repairs,
            "retries": self.retries,
            "stop": self.stop,
            "calls": [
                {
                    "id": c,
                    "name": self.calls[c]["name"],
                    "input": self.calls[c]["input"],
                    "output_sha": _sha(self.calls[c]["output"]),
                }
                for c in self.call_order
            ],
            "draft_packet": getattr(self, "draft_packet", None),
            "packet": self.packet,
            "usage": self.usage,
            "cost_usd": round(cost(self.usage), 4),
            "batch_seconds": round(self.batch_seconds, 1),
        }


def _sha(obj):
    import hashlib

    return hashlib.sha256(tools.dumps(obj).encode()).hexdigest()[:16]


def run_batched(client, convos, log=print):
    """Advance every conversation one model turn per batch until all are done."""
    from anthropic.types.messages.batch_create_params import Request

    rnd = 0
    while True:
        open_ = [c for c in convos if not c.done]
        if not open_:
            return
        rnd += 1
        reqs = [Request(custom_id=c.cid, params=params(c.variant, c.messages)) for c in open_]
        t0 = time.time()
        b = client.messages.batches.create(requests=reqs)
        log(f"round {rnd}: batch {b.id}, {len(reqs)} requests")
        while True:
            b = client.messages.batches.retrieve(b.id)
            if b.processing_status == "ended":
                break
            time.sleep(15)
        took = time.time() - t0
        log(f"round {rnd}: ended in {took:.0f}s")
        by_id = {c.cid: c for c in open_}
        for r in client.messages.batches.results(b.id):
            c = by_id[r.custom_id]
            c.batch_seconds += took
            if r.result.type != "succeeded":
                c.retries += 1
                log(f"  {c.cid}: {r.result.type} {getattr(r.result, 'error', '')}")
                if c.retries > 2:
                    c.finish(None, f"batch_{r.result.type}")
                continue
            msg = r.result.message
            if msg.stop_reason == "refusal":
                c.add_usage(msg)
                c.finish(None, "refusal")
                continue
            c.take(msg)
