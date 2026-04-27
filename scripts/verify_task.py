"""CLI wrapper around :mod:`cooperdata.eval.verify`.

Runs the three checks (noop/oracle per feature, 3-way merge per pair,
combined.patch validation) against one or many tasks and writes a
``verification.json`` into each task directory.

Usage::

    # one task
    uv run python scripts/verify_task.py dataset_final/cobra_task/task2173

    # every task under a dataset root
    uv run python scripts/verify_task.py --all dataset_final/ --concurrency 2
"""
from __future__ import annotations

import argparse
import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv

from cooperdata.eval.verify import verify_task

load_dotenv()

logger = logging.getLogger("verify_task")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify CooperBench tasks (noop/oracle/3-way/combined).",
    )
    parser.add_argument("path", help="Task dir, or dataset root with --all")
    parser.add_argument("--all", action="store_true",
                        help="Treat path as a dataset root and verify every task")
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=300,
                        help="Per-test-run timeout in seconds")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    root = Path(args.path)
    if not args.all:
        report = verify_task(root, test_timeout=args.timeout)
        print(json.dumps(report.get("summary", report), indent=2))
        return

    if not root.is_dir():
        raise SystemExit(f"Not a directory: {root}")

    tasks = sorted(t for t in root.glob("*_task/task*") if t.is_dir())
    logger.info("Verifying %d tasks in %s (concurrency=%d)",
                len(tasks), root, args.concurrency)

    reports: list[dict] = []
    if args.concurrency <= 1:
        for t in tasks:
            reports.append(verify_task(t, test_timeout=args.timeout))
    else:
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futs = {pool.submit(verify_task, t, test_timeout=args.timeout): t
                    for t in tasks}
            for f in as_completed(futs):
                reports.append(f.result())

    summary_path = root / "verification_summary.json"
    summary_path.write_text(json.dumps(reports, indent=2, default=str))

    n_tasks = len(reports)
    n_features_ok = sum(r.get("summary", {}).get("all_features_valid", False)
                        for r in reports)
    n_any_pair = sum(r.get("summary", {}).get("any_pair_conflict", False)
                     for r in reports)
    n_all_pairs = sum(r.get("summary", {}).get("all_pairs_conflict", False)
                      for r in reports)
    n_combined_ok = sum(r.get("summary", {}).get("combined_verified", False)
                        for r in reports)
    logger.info("=" * 60)
    logger.info("Aggregate: %d tasks", n_tasks)
    logger.info("  all features pass noop+oracle: %d", n_features_ok)
    logger.info("  any pair has git conflict:     %d  (gate)", n_any_pair)
    logger.info("  all pairs have git conflict:   %d  (quality)", n_all_pairs)
    logger.info("  combined.patch verified:       %d", n_combined_ok)
    logger.info("Summary written to %s", summary_path)


if __name__ == "__main__":
    main()
