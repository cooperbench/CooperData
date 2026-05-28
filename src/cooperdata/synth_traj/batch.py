"""Run synthesize() on every pair under a coop run, in parallel."""
from __future__ import annotations
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .compress import synthesize


LOGS_RUN = Path(
    "/Users/arpan/Desktop/personal/CooperData/logs/qwen-coop-claude-code/coop"
)
SYNTH_OUT = Path(
    "/Users/arpan/Desktop/personal/CooperData/logs/synth_traj/qwen-coop-claude-code"
)


def find_pair_dirs(root: Path) -> list[Path]:
    return sorted(p.parent for p in root.glob("*/*/*/result.json"))


def already_synthesized(pair_dir: Path) -> bool:
    rel = pair_dir.relative_to(LOGS_RUN)
    return (SYNTH_OUT / "coop" / rel / "conversation.json").exists()


def run_one(pair_dir: Path) -> dict:
    t0 = time.time()
    try:
        out = synthesize(pair_dir)
        if "skipped" not in out:
            out["ok"] = True
    except Exception as e:
        out = {"ok": False, "error": str(e)}
    out["wall_seconds"] = round(time.time() - t0, 2)
    out["pair_dir"] = str(pair_dir)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=15)
    ap.add_argument("--limit", type=int, default=None,
                    help="cap on pairs (default: all)")
    ap.add_argument("--skip-existing", action="store_true")
    args = ap.parse_args()

    pair_dirs = find_pair_dirs(LOGS_RUN)
    if args.skip_existing:
        pair_dirs = [p for p in pair_dirs if not already_synthesized(p)]
    if args.limit:
        pair_dirs = pair_dirs[:args.limit]

    print(f"Processing {len(pair_dirs)} pairs with {args.workers} workers")

    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(run_one, d): d for d in pair_dirs}
        for fut in as_completed(futures):
            r = fut.result()
            results.append(r)
            tag = "SKIP" if r.get("skipped") else ("OK" if r.get("ok") else "FAIL")
            cost = r.get("meta", {}).get("cost_usd")
            cstr = f"${cost:.3f}" if cost else "----"
            agents = r.get("agents", {})
            try:
                step_str = "/".join(str(a["synth_steps"]) for a in agents.values()) or "?"
            except (TypeError, KeyError):
                step_str = "?"
            print(f"  [{tag}] {r['pair_dir'].split('coop/')[-1]:55s}  cost={cstr}  steps={step_str}  {r['wall_seconds']}s", flush=True)

    wall = time.time() - t0
    total_cost = sum(r.get("meta", {}).get("cost_usd") or 0 for r in results)
    ok = sum(1 for r in results if r.get("ok"))
    skipped = sum(1 for r in results if r.get("skipped"))
    failed = sum(1 for r in results if not r.get("ok") and not r.get("skipped"))
    print(f"\nDone in {wall:.1f}s. OK={ok}  SKIP={skipped}  FAIL={failed}  cost=${total_cost:.2f}")

    # write manifest
    manifest = SYNTH_OUT / "manifest.jsonl"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("a") as f:
        for r in results:
            f.write(json.dumps({
                "pair_dir": r["pair_dir"],
                "ok": r.get("ok", False),
                "skipped": r.get("skipped", False),
                "cost_usd": r.get("meta", {}).get("cost_usd"),
                "wall_seconds": r.get("wall_seconds"),
                "input_tokens": r.get("meta", {}).get("input_tokens"),
                "output_tokens": r.get("meta", {}).get("output_tokens"),
                "agents": {k: v.get("synth_steps") for k, v in r.get("agents", {}).items()},
                "conversation_events": r.get("conversation_events"),
            }) + "\n")


if __name__ == "__main__":
    main()
