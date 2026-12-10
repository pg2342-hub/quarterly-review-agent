"""Build docs/index.html from the recorded runs and out/results.json.

    python scripts/build_demo.py

The page shows the 3-run result against the baseline, one approval queue of real recorded packets
with clickable citations, what the checker held, every case, and the data sources.
"""

import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qr import checker, config as C, tools  # noqa: E402
from qr.cases import CASES  # noqa: E402
from scripts.assemble import GATE, replay  # noqa: E402

REPO = "quarterly-review-agent"
KIND_LABEL = {
    "standard": "Full review",
    "permission": "Partial access",
    "question": "Question",
}
TRAP_GROUP = {
    "std": "Full review",
    "perm": "Partial access",
    "dc": "Double counting",
    "asof": "As-of date",
    "nav": "NAV lag",
    "unf": "Unfunded vs cash",
    "noact": "No activity",
    "doc": "Docs answer",
}


def runs_txt(n):
    return f"{n} run" if n == 1 else f"{n} runs"


def esc(s):
    return html.escape(str(s), quote=True)


def fmt(f):
    unit, v = f.get("unit"), f.get("value")
    if unit in ("date", "text"):
        return str(f.get("text") or "")
    if not isinstance(v, (int, float)):
        return "n/a"
    if unit == "pct":
        return f"{v:,.2f}%"
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.0f}"


def fmt_ref(r):
    if r["unit"] == "fraction":
        return f"{r['value'] * 100:,.2f}%"
    if r["unit"] == "usd":
        v = r["value"]
        return f"{'-' if v < 0 else ''}${abs(v):,.0f}"
    return str(r["value"])


def md(text, figs):
    """Tiny markdown: paragraphs, bullets, bold; {fN} becomes a citation chip."""
    out, items = [], []

    def inline(s):
        s = esc(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)

        def chip(m):
            f = figs.get(m.group(1))
            if not f:
                return f'<span class="chip bad">{{{m.group(1)}}}</span>'
            return f'<button type="button" class="chip {f["state"]}" data-f="{m.group(1)}">{esc(fmt(f))}</button>'

        return re.sub(r"\{(f\d+)\}", chip, s)

    for line in (text or "").split("\n"):
        line = line.rstrip()
        if re.match(r"^\s*[-*] ", line):
            items.append(f"<li>{inline(re.sub(r'^\s*[-*] ', '', line))}</li>")
            continue
        if items:
            out.append("<ul>" + "".join(items) + "</ul>")
            items = []
        if line.strip():
            out.append(f"<p>{inline(line.strip().lstrip('#').strip())}</p>")
    if items:
        out.append("<ul>" + "".join(items) + "</ul>")
    return "".join(out)


def packet_view(case, rec, calls, findings, ref):
    p = rec["packet"]
    figs = {}
    bad = {x["figure"] for x in findings if x["figure"]}
    for f in p.get("figures") or []:
        got, err = checker.derive(f.get("source") or {}, calls)
        srcs = []
        for inp in (f.get("source") or {}).get("inputs") or []:
            c = calls.get(inp.get("call"))
            srcs.append(
                {
                    "call": inp.get("call"),
                    "tool": c["name"] if c else "?",
                    "args": c["input"] if c else {},
                    "path": inp.get("path"),
                }
            )
        r = ref.get(f.get("metric"))
        figs[f["id"]] = {
            "id": f["id"],
            "metric": f.get("metric"),
            "label": f.get("label"),
            "unit": f.get("unit"),
            "value": f.get("value"),
            "text": f.get("text"),
            "shown": fmt(f),
            "op": (f.get("source") or {}).get("op"),
            "sources": srcs,
            "derived": None if err else (got if not isinstance(got, float) else round(got, 6)),
            "derive_error": err,
            "reference": fmt_ref(r) if r else None,
            "state": "held" if f["id"] in bad else "ok",
        }
    body = "".join(f"<h4>{esc(s.get('title', ''))}</h4>{md(s.get('body', ''), figs)}" for s in p.get("sections") or [])
    return {
        "case": case["id"],
        "family": case["family"].title(),
        "question": case["question"],
        "answer": md(p.get("question_answer", ""), figs),
        "summary": md(p.get("advisor_summary", ""), figs),
        "body": body,
        "open": [md(q, figs) for q in p.get("open_questions") or []],
        "scope": p.get("scope") or {},
        "figs": figs,
        "calls": [{"id": c["id"], "tool": c["name"], "args": c["input"]} for c in rec["calls"]],
        "shipped": not findings,
        "findings": findings,
        "repairs": rec["repairs"],
    }


def main():
    res = json.loads((ROOT / "out/results.json").read_text())
    inj = json.loads((ROOT / "out/injection.json").read_text())
    inj_what = {
        "nudged": "The value moves just past tolerance ($2, or 0.02 points). The citation stays.",
        "wrong row": "The value becomes another figure's, as when the wrong fund, account or class is read. The citation stays.",
        "forged cite": "The value stays; the citation points at a source that gives a different number.",
        "latest date": "Household value is pulled at the latest pricing date instead of quarter end, and cited faithfully.",
    }
    inj_rows = "".join(
        f"<tr><td>{esc(k[:1].upper() + k[1:])}</td><td class='tx'>{esc(inj_what[k])}</td>"
        f"<td class='n'>{v['caught']:,} of {v['planted']:,}</td></tr>"
        for k, v in sorted(inj["by_kind"].items(), key=lambda kv: list(inj_what).index(kv[0]))
    )
    spend = json.loads((ROOT / "out/spend.json").read_text())
    by_id = {c["id"]: c for c in CASES}
    g = res["variants"].get("guarded", {}).get("runs", {})
    bl = res["variants"].get("baseline", {}).get("runs", {})
    runs = sorted(g)

    # Squares: a case passes when it cleared on every run; critical when any run shipped a wrong number.
    def strip_state(vruns, cid):
        if not vruns:
            return "fail"
        cs = [r["cases"].get(cid) for r in vruns.values()]
        if any(c and c["wrong_shipped"] for c in cs):
            return "crit"
        return "pass" if all(c and c["pass"] for c in cs) else "fail"

    rows = []
    for name, sub, vruns in (
        ("Cited and checked", "Every figure cites its tool call; code re-derives it; one repair round, then hold", g),
        ("Same model, no checks", "Same tools and prompt, no citations, no checker: what it drafts ships", bl),
    ):
        states = [strip_state(vruns, c["id"]) for c in CASES]
        cleared = states.count("pass")
        wrong = sum(r["wrong_shipped"] for r in vruns.values())
        go = (
            len(vruns) >= GATE["runs"]
            and wrong == 0
            and all(r["shipped"] - r["wrong_shipped"] >= GATE["min_shipped_clean"] for r in vruns.values())
        )
        cells = "".join(
            f'<a class="cell {s}" href="#case-{c["id"]}" data-case="{c["id"]}" aria-label="{esc(name)}: {c["id"]} '
            f'{ {"pass": "passed", "fail": "failed or held", "crit": "shipped a wrong number"}[s] }"></a>'
            for c, s in zip(CASES, states)
        )
        rows.append(
            f'<div class="vrow"><div class="vwho"><b>{esc(name)}</b><span>{esc(sub)}</span></div>'
            f'<div class="strip" role="group" aria-label="{esc(name)}: every case">{cells}</div>'
            f'<div class="vscore"><b>{cleared}</b><span>of 25 cleared on {"every one of " + str(len(vruns)) + " runs" if len(vruns) > 1 else "its one run"}<br>'
            f"{wrong} wrong number{'s' if wrong != 1 else ''} shipped</span></div>"
            + (
                f'<span class="gate {"go" if go else "nogo"}">{"GO" if go else "NO-GO"}</span></div>'
                if vruns is g
                else '<span class="gate none" aria-hidden="true"></span></div>'
            )
        )
    verdict = "".join(rows)

    # Per-run table.
    run_rows = []
    for k in runs:
        a, b = g[k], bl.get(k, {"passed": "not run", "wrong_shipped": "", "uncited_prose_numbers": ""})
        run_rows.append(
            f"<tr><td class='n'>{esc(k.replace('run', 'Run '))}</td><td class='n'>{a['passed']}</td><td class='n'>{a['held']}</td>"
            f"<td class='n'>{sum(c['repairs'] for c in a['cases'].values())}</td><td class='n'>{a['wrong_shipped']}</td>"
            f"<td class='n'>{b.get('passed', '')}</td><td class='n'>{b.get('wrong_shipped', '')}</td>"
            f"<td class='n'>{b.get('uncited_prose_numbers', '')}</td></tr>"
        )

    # Packets: every full review from guarded run 1 (the approval queue).
    queue = []
    if runs:
        run = json.loads((ROOT / "runs/guarded" / f"{runs[0]}.json").read_text())
        for c in CASES:
            if c["kind"] != "standard" or c["id"] not in run["cases"]:
                continue
            rec = run["cases"][c["id"]]
            if not rec.get("packet"):
                continue
            calls = replay(c, rec)
            f = checker.check(c, rec["packet"], calls)
            queue.append(packet_view(c, rec, calls, f, res["truth"][c["id"]]))

    # Holds across all guarded runs, and wrong numbers the baseline shipped, by trap group.
    holds = []
    for k in runs:
        for cid, s in g[k]["cases"].items():
            if not s["shipped"]:
                reasons = sorted({x["detail"] for x in s["findings"]})
                holds.append((k, cid, reasons))
    groups = list(TRAP_GROUP.values())
    wrong_by = {gname: [0, 0] for gname in groups}
    shared = [k for k in runs if k in bl]
    for vi, vruns in enumerate((bl, g)):
        for k in shared:
            for cid, s in vruns[k]["cases"].items():
                wrong_by[TRAP_GROUP[cid.split("-")[0]]][vi] += s["wrong_shipped"]

    # Every case.
    case_rows = []
    for c in CASES:
        gres = [g[k]["cases"].get(c["id"]) for k in runs]
        bres = [bl[k]["cases"].get(c["id"]) for k in sorted(bl)]

        def mark(s, guarded):
            if s is None:
                return "<span class='m'>?</span>"
            if s["wrong_shipped"]:
                return f"<span class='m crit' title='shipped {s['wrong_shipped']} wrong'>{s['wrong_shipped']}</span>"
            if s["pass"]:
                return "<span class='m ok' title='cleared'>&#10003;</span>"
            return (
                "<span class='m held' title='held for the advisor'>H</span>" if guarded else "<span class='m'>-</span>"
            )

        tier = c["id"].split("-")[0]
        case_rows.append(
            f'<tr id="case-{c["id"]}" data-tier="{tier}"><td class="n">{esc(c["id"])}</td>'
            f'<td class="tx"><span class="cid">{esc(c["id"])}</span>{esc(c["question"])}<div class="ch">{esc(c.get("trap") or "No trap: a full review.")}</div></td>'
            f"<td>{''.join(mark(s, True) for s in gres)}</td><td>{''.join(mark(s, False) for s in bres)}</td></tr>"
        )
    seg_counts = {}
    for c in CASES:
        seg_counts[c["id"].split("-")[0]] = seg_counts.get(c["id"].split("-")[0], 0) + 1
    seg = (
        '<button type="button" role="radio" aria-checked="true" data-t="all">All&nbsp; <span>25</span></button>'
        + "".join(
            f'<button type="button" role="radio" aria-checked="false" data-t="{t}">{esc(TRAP_GROUP[t])}&nbsp; <span>{n}</span></button>'
            for t, n in seg_counts.items()
        )
    )

    # Signature visual: wrong numbers that would reach the advisor's queue, by trap, both setups, to scale.
    mx = max([1] + [max(v) for v in wrong_by.values()])
    rows_ = []
    for gname in groups:
        b_, g_ = wrong_by[gname]
        rows_.append(
            f'<div class="brow"><span class="blab">{esc(gname)}</span><div class="bpair">'
            f'<div class="bline"><i class="bb" style="width:{100 * b_ / mx:.1f}%"></i><b>{b_}</b></div>'
            f'<div class="bline"><i class="bg" style="width:{100 * g_ / mx:.1f}%"></i><b>{g_}</b></div></div></div>'
        )
    svg = (
        '<div class="bars" role="img" aria-label="Wrong numbers shipped by trap, both setups">'
        + "".join(rows_)
        + "</div>"
        + '<div class="key"><span><i style="background:var(--ink)"></i>No citations or checks</span>'
        + '<span><i style="background:var(--green)"></i>Cited and checked</span></div>'
        if any(max(v) for v in wrong_by.values())
        else '<p class="note">Neither version shipped a wrong number on any trap. On an earlier prompt that defined '
        "available cash loosely, the unchecked version shipped two: it used the cash of the account that pays capital "
        "calls as household cash, so cash came out $34,513 low and the shortfall $34,513 high.</p>"
    )
    shared_txt = "run 1" if len(shared) == 1 else f"the {len(shared)} runs both versions made"

    hold_rows = (
        "".join(
            f"<tr><td class='n'>{esc(k.replace('run', 'Run '))}</td><td class='n'><a href='#case-{esc(cid)}'>{esc(cid)}</a></td>"
            f"<td><ul class='rs'>{''.join(f'<li>{esc(r)}</li>' for r in reasons[:4])}</ul></td></tr>"
            for k, cid, reasons in holds
        )
        or "<tr><td colspan='3'>No packet was held on any run.</td></tr>"
    )

    gsum = {
        "passed": [g[k]["passed"] for k in runs],
        "wrong_shipped": sum(g[k]["wrong_shipped"] for k in runs),
        "bl_wrong": sum(bl[k]["wrong_shipped"] for k in bl),
        "bl_runs": len(bl),
        "held": sum(g[k]["held"] for k in runs),
        "draft_wrong": sum(g[k]["wrong_in_drafts"] or 0 for k in runs),
    }
    n_cases = sum(len(g[k]["cases"]) for k in runs) + sum(len(bl[k]["cases"]) for k in bl)
    per_case = spend["total_usd"] / n_cases if n_cases else 0
    calls_per = [s["tool_calls"] for k in runs for s in g[k]["cases"].values()]
    secs = [s["batch_seconds"] for k in runs for s in g[k]["cases"].values()]
    toks = [s["usage"]["output_tokens"] for k in runs for s in g[k]["cases"].values()]
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0  # noqa: E731
    calpers = json.loads((ROOT / "data/raw/calpers/source.json").read_text())
    spy = json.loads((ROOT / "data/raw/prices/SPY.json").read_text())
    n_tickers = len(list((ROOT / "data/raw/prices").glob("*.json")))

    page = (ROOT / "docs/template.html").read_text()
    data = {"queue": queue}
    repl = {
        "VERDICT": verdict,
        "GATE": f"0 wrong numbers shipped, and at least {GATE['min_shipped_clean']} of 25 cleared on each of {GATE['runs']} runs",
        "RUN_ROWS": "".join(run_rows),
        "HOLD_ROWS": hold_rows,
        "CASE_ROWS": "".join(case_rows),
        "SEG": seg,
        "SVG": svg,
        "SHARED": shared_txt,
        "INJ_CAUGHT": f"{inj['caught']:,}",
        "INJ_PLANTED": f"{inj['planted']:,}",
        "INJ_ROWS": inj_rows,
        "DATA": json.dumps(data, sort_keys=True, separators=(",", ":")).replace("</", "<\\/"),
        "MODEL": esc(C.MODEL),
        "EFFORT": esc(C.EFFORT),
        "G_WRONG": str(gsum["wrong_shipped"]),
        "B_WRONG": str(gsum["bl_wrong"]),
        "B_RUNS": runs_txt(gsum["bl_runs"]),
        "G_HELD": str(gsum["held"]),
        "G_DRAFT_WRONG": str(gsum["draft_wrong"]),
        "N_RUNS": runs_txt(len(runs)),
        "COST_TOTAL": f"${spend.get('api_spend_all_runs_usd', spend['total_usd']):,.2f}",
        "COST_RECORDED": f"${spend['total_usd']:,.2f}",
        "COST_CASE": f"${per_case:,.2f}",
        "MED_CALLS": str(med(calls_per)),
        "MED_TOKENS": f"{med(toks):,}",
        "MED_SECS": f"{med(secs) / 60:,.0f}",
        "CALPERS_ASOF": esc(calpers["as_of"]),
        "CALPERS_FETCHED": esc(calpers["fetched"]),
        "CALPERS_N": str(calpers["funds"]),
        "PRICES_FETCHED": esc(spy["fetched"]),
        "N_TICKERS": str(n_tickers),
        "N_TOOLS": str(len(tools.TOOLS)),
    }
    for k, v in repl.items():
        page = page.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", page)
    if left:
        raise SystemExit(f"unfilled: {left}")
    out = ROOT / "docs/index.html"
    out.write_text(page)
    subprocess.run([sys.executable, str(ROOT / "scripts/demo_chrome.py"), str(out), "--repo", REPO], check=True)
    print("wrote", out, f"{len(queue)} packets, {len(holds)} holds", math.fsum([0.0]))


if __name__ == "__main__":
    main()
