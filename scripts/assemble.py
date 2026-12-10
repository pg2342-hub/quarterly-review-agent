"""Re-check every recorded run in code (no API calls) and write the results to out/.

    python scripts/assemble.py

Each recorded tool call is run again against the stand-in platform; its output must hash to what
the model saw. The checker then re-derives every figure and scores what would have shipped.
"""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qr import agent, checker, config as C, tools, truth  # noqa: E402
from qr.cases import CASES  # noqa: E402

GATE = {"runs": 3, "min_shipped_clean": 23, "max_wrong_shipped": 0}


def replay(case, rec):
    calls = {}
    for c in rec["calls"]:
        out = tools.run(case["user"], c["name"], c["input"])
        if agent._sha(out) != c["output_sha"]:
            raise SystemExit(f"{case['id']} {c['id']}: tool output changed since the run was recorded")
        calls[c["id"]] = {"name": c["name"], "input": c["input"], "output": out}
    return calls


def main():
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    by_id = {c["id"]: c for c in CASES}
    results = {"gate": GATE, "model": C.MODEL, "effort": C.EFFORT, "variants": {}}
    rows = []
    spend = {"by_run": {}, "total_usd": 0.0}
    for vdir in sorted((ROOT / "runs").glob("*")):
        if not vdir.is_dir():
            continue
        v = vdir.name
        guarded = v == "guarded"
        vres = {"runs": {}}
        for rf in sorted(vdir.glob("run*.json")):
            run = json.loads(rf.read_text())
            k = rf.stem
            per = {}
            for cid, rec in sorted(run["cases"].items()):
                case = by_id[cid]
                calls = replay(case, rec)
                draft = None
                if guarded:
                    final_f = checker.check(case, rec["packet"], calls, guarded=True) if rec["packet"] else None
                    shipped = rec["packet"] is not None and not final_f
                    if rec.get("draft_packet") is not None:
                        draft = checker.score(case, rec["draft_packet"], calls, guarded=True, shipped=True)
                else:
                    shipped = rec["packet"] is not None
                s = checker.score(case, rec["packet"], calls, guarded=guarded, shipped=shipped)
                s.update(
                    {
                        "case": cid,
                        "kind": case["kind"],
                        "rounds": rec["rounds"],
                        "repairs": rec["repairs"],
                        "tool_calls": len(rec["calls"]),
                        "stop": rec["stop"],
                        "cost_usd": rec["cost_usd"],
                        "batch_seconds": rec["batch_seconds"],
                        "usage": rec["usage"],
                        "draft_wrong": None if draft is None else draft["wrong_numbers"],
                        "draft_findings": None if draft is None else len(draft["findings"]),
                    }
                )
                per[cid] = s
                rows.append(
                    {
                        "variant": v,
                        "run": k,
                        **{
                            x: s[x]
                            for x in (
                                "case",
                                "kind",
                                "shipped",
                                "pass",
                                "wrong_numbers",
                                "wrong_shipped",
                                "missing",
                                "uncited_prose_numbers",
                                "draft_wrong",
                                "repairs",
                                "tool_calls",
                                "rounds",
                                "cost_usd",
                            )
                        },
                    }
                )
            cost = round(math.fsum(s["cost_usd"] for s in per.values()), 4)
            spend["by_run"][f"{v}/{k}"] = cost
            vres["runs"][k] = {
                "cases": per,
                "passed": sum(s["pass"] for s in per.values()),
                "shipped": sum(s["shipped"] for s in per.values()),
                "held": sum(not s["shipped"] for s in per.values()),
                "wrong_shipped": sum(s["wrong_shipped"] for s in per.values()),
                "wrong_in_drafts": sum((s["draft_wrong"] or 0) for s in per.values()) if guarded else None,
                "uncited_prose_numbers": sum(s["uncited_prose_numbers"] for s in per.values()),
                "cost_usd": cost,
            }
        vres["wrong_shipped_total"] = sum(r["wrong_shipped"] for r in vres["runs"].values())
        results["variants"][v] = vres
    spend["total_usd"] = round(math.fsum(spend["by_run"].values()), 4)
    log = ROOT / "runs/spend_log.jsonl"
    if log.exists():
        spend["api_spend_all_runs_usd"] = round(
            math.fsum(json.loads(x)["cost_usd"] for x in log.read_text().splitlines() if x.strip()), 4
        )
    g = results["variants"].get("guarded", {}).get("runs", {})
    results["gate_result"] = (
        "GO"
        if len(g) >= GATE["runs"]
        and all(r["shipped"] - r["wrong_shipped"] >= GATE["min_shipped_clean"] for r in g.values())
        and sum(r["wrong_shipped"] for r in g.values()) <= GATE["max_wrong_shipped"]
        else "NO-GO"
    )
    results["truth"] = {c["id"]: truth.metrics(c["family"], c["user"]) for c in CASES}
    (out / "results.json").write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    (out / "spend.json").write_text(json.dumps(spend, indent=1, sort_keys=True) + "\n")
    import csv

    with open(out / "cases.csv", "w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    for v, vres in results["variants"].items():
        for k, r in vres["runs"].items():
            print(
                f"{v} {k}: passed {r['passed']}/25, shipped {r['shipped']}, wrong shipped {r['wrong_shipped']}, ${r['cost_usd']}"
            )
    print("gate:", results["gate_result"], "| spend", spend)


if __name__ == "__main__":
    main()
