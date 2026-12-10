"""Plant errors in packets the checker passed and count how many it catches. No API calls.

    python scripts/inject.py

The model made few mistakes in the recorded runs, so the runs alone say little about whether the
checker would catch one. This takes every packet the checker cleared and plants one error at a time:

  nudged       the value moves just past tolerance ($2, or 0.02 points); the citation is unchanged
  wrong row    the value is swapped for another figure's value in the same packet and unit, as when
               the model reads the wrong fund, account or asset class; the citation is unchanged
  forged cite  the value stays and the citation is swapped for one that gives a different number
  latest date  household value at quarter end is re-pulled with the tool's default end date (the
               latest pricing date) and cited faithfully, so only the reference calculation can tell

Each planted error is caught if the checker raises any finding on the changed packet. Writes
out/injection.json.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qr import checker, config as C, tools  # noqa: E402
from qr.cases import CASES  # noqa: E402
from scripts.assemble import replay  # noqa: E402

KINDS = ("nudged", "wrong row", "forged cite", "latest date")


def numeric(f):
    return f.get("unit") in ("usd", "pct") and isinstance(f.get("value"), (int, float)) and f.get("source")


def far(a, b, unit):
    return abs(a - b) > 2 * (C.TOL_USD if unit == "usd" else C.TOL_PCT)


def plants(case, packet, calls):
    figs = packet["figures"]
    for i, f in enumerate(figs):
        if not numeric(f):
            continue
        p = copy.deepcopy(packet)
        p["figures"][i]["value"] = f["value"] + (2.0 if f["unit"] == "usd" else 0.02)
        yield "nudged", f, p, calls
        other = next(
            (
                g
                for g in figs
                if g is not f and numeric(g) and g["unit"] == f["unit"] and far(g["value"], f["value"], f["unit"])
            ),
            None,
        )
        if other:
            p = copy.deepcopy(packet)
            p["figures"][i]["value"] = other["value"]
            yield "wrong row", f, p, calls
            p = copy.deepcopy(packet)
            p["figures"][i]["source"] = copy.deepcopy(other["source"])
            yield "forged cite", f, p, calls
        if f.get("metric") == "total_value":
            src = f["source"]["inputs"][0]
            base = calls[src["call"]]
            if base["name"] != "get_portfolio_data":
                continue
            args = {k: v for k, v in base["input"].items() if k not in ("end_date", "start_date")}
            out = tools.run(case["user"], "get_portfolio_data", args)
            try:
                val = checker.resolve(out, src["path"])
            except checker.PathError:
                continue
            if not isinstance(val, (int, float)) or not far(val, f["value"], "usd"):
                continue
            c2 = dict(calls)
            c2["tz"] = {"name": "get_portfolio_data", "input": args, "output": out}
            p = copy.deepcopy(packet)
            p["figures"][i]["value"] = round(val, 2)
            p["figures"][i]["source"] = {"op": "field", "inputs": [{"call": "tz", "path": src["path"]}]}
            yield "latest date", f, p, c2


def main():
    by_id = {c["id"]: c for c in CASES}
    tally = {k: [0, 0] for k in KINDS}
    misses = []
    runs = sorted((ROOT / "runs/guarded").glob("run*.json"))
    for path in runs:
        rec = json.loads(path.read_text())
        for cid, r in sorted(rec["cases"].items()):
            case = by_id[cid]
            if not r.get("packet"):
                continue
            calls = replay(case, r)
            if checker.check(case, r["packet"], calls):
                continue  # held already: only packets that would have shipped
            for kind, f, p, c in plants(case, r["packet"], calls):
                tally[kind][0] += 1
                if checker.check(case, p, c):
                    tally[kind][1] += 1
                else:
                    misses.append(
                        {"run": path.stem, "case": cid, "kind": kind, "figure": f["id"], "metric": f.get("metric")}
                    )
    res = {
        "runs": [p.stem for p in runs],
        "by_kind": {k: {"planted": a, "caught": b} for k, (a, b) in tally.items()},
        "planted": sum(a for a, _ in tally.values()),
        "caught": sum(b for _, b in tally.values()),
        "missed": misses,
    }
    (ROOT / "out/injection.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    for k, (a, b) in tally.items():
        print(f"{k}: caught {b} of {a}")
    print(f"total: caught {res['caught']} of {res['planted']}")


if __name__ == "__main__":
    main()
