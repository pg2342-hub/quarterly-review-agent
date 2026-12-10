"""Run the 25 cases through Claude (Message Batches) and record the runs in runs/<variant>/run<k>.json.

    python scripts/run_eval.py --variants guarded,baseline --runs 1     # fix loop: every case once
    python scripts/run_eval.py --variants guarded,baseline --runs 3     # final gate
    python scripts/run_eval.py --variants guarded --runs 3 --only std-cedar,dc-cedar

A recorded case is reused, never paid for twice, while its prompt, tools, schema, model, effort,
case and data are unchanged. Every open conversation advances one turn per batch.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qr import agent, config as C  # noqa: E402
from qr.cases import CASES  # noqa: E402


def data_fingerprint():
    h = hashlib.sha256()
    for p in sorted((ROOT / "data/raw").rglob("*")):
        if p.is_file():
            h.update(p.name.encode())
            h.update(p.read_bytes())
    for p in sorted((ROOT / "qr").glob("*.py")):
        if p.name not in ("agent.py", "checker.py"):
            h.update(p.read_bytes())
    return h.hexdigest()


def case_hash(variant, case, data_fp):
    s = agent.prompt_fingerprint(variant) + json.dumps(case, sort_keys=True) + data_fp
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default="guarded,baseline")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    variants = [v for v in args.variants.split(",") if v]
    keep = set(args.only.split(",")) - {""}
    cases = [c for c in CASES if not keep or c["id"] in keep]
    data_fp = data_fingerprint()
    files, todo = {}, []
    for v in variants:
        for k in range(1, args.runs + 1):
            path = ROOT / "runs" / v / f"run{k}.json"
            rec = json.loads(path.read_text()) if path.exists() else {"cases": {}}
            files[(v, k)] = (path, rec)
            for c in cases:
                h = case_hash(v, c, data_fp)
                old = rec["cases"].get(c["id"])
                if old and old.get("hash") == h and old.get("stop") not in (None, "batch_errored", "batch_expired"):
                    continue
                todo.append(agent.Convo(f"{v[0]}{k}-{c['id']}", c, v))
                todo[-1].run_key, todo[-1].hash = (v, k), h
    print(f"{len(todo)} conversations to run")
    if todo:
        import anthropic

        client = anthropic.Anthropic()
        agent.run_batched(client, todo)
    for c in todo:
        path, rec = files[c.run_key]
        rec["cases"][c.case["id"]] = {"hash": c.hash, **c.record()}
    spent = 0.0
    for (v, k), (path, rec) in files.items():
        rec["model"], rec["effort"] = C.MODEL, C.EFFORT
        rec["cases"] = dict(sorted(rec["cases"].items()))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
    for c in todo:
        spent += agent.cost(c.usage)
    ledger = ROOT / "runs/spend_log.jsonl"
    if todo:
        with open(ledger, "a") as f:
            f.write(
                json.dumps(
                    {
                        "conversations": len(todo),
                        "variants": variants,
                        "runs": args.runs,
                        "only": sorted(keep),
                        "cost_usd": round(spent, 4),
                    }
                )
                + "\n"
            )
    print(f"spent ${spent:.2f} on {len(todo)} conversations")


if __name__ == "__main__":
    main()
