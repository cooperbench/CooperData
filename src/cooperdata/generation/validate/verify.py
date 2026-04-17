"""Deterministic verification of candidate features.

Two checks only:

1. **Tests pass** -- the candidate's own tests pass when its patch is applied.
2. **Conflicts exist** -- ``git merge --no-ff`` produces conflict markers
   against every existing feature in the task.

Usage::

    python -m cooperdata.generation.validate.verify \\
        --task pallets_click_task/task2068 \\
        --candidate-feature 3

    # From raw patch files
    python -m cooperdata.generation.validate.verify \\
        --task pallets_click_task/task2068 \\
        --feature-patch path/to/feature.patch \\
        --tests-patch path/to/tests.patch
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from cooperdata.generation.validate.validator import (
    _get_existing_feature_ids,
    check_conflicts_in_sandbox,
    run_tests_in_sandbox,
)
from cooperdata.utils import DEFAULT_DATASET_DIR

logger = logging.getLogger(__name__)


@dataclass
class VerificationResult:
    """Outcome of running verification checks on a candidate feature."""

    tests_ok: bool = False
    tests_output: str = ""
    tests_passed: int = 0
    tests_failed: int = 0

    conflicts: list[int] = field(default_factory=list)
    clean: list[int] = field(default_factory=list)

    overall_ok: bool = False
    failure_reason: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Check 1: Tests pass
# ---------------------------------------------------------------------------

def check_tests(
    repo_name: str,
    task_id: int,
    feature_patch: str,
    tests_patch: str,
    timeout: int = 600,
) -> dict:
    """Verify the candidate's tests pass with its feature patch applied."""
    return run_tests_in_sandbox(
        repo_name=repo_name,
        task_id=task_id,
        feature_patch=feature_patch,
        tests_patch=tests_patch,
        timeout=timeout,
    )


# ---------------------------------------------------------------------------
# Check 2: Conflicts exist
# ---------------------------------------------------------------------------

def check_conflicts(
    repo_name: str,
    task_id: int,
    feature_patch: str,
    existing_feature_ids: list[int] | None = None,
    timeout: int = 300,
) -> dict:
    """Return which existing features conflict with the candidate patch.

    A ``conflict`` means ``git merge --no-ff`` produced conflict markers.
    If *existing_feature_ids* is ``None``, all features found in the task
    directory are checked.
    """
    if existing_feature_ids is None:
        task_dir = Path(DEFAULT_DATASET_DIR) / repo_name / f"task{task_id}"
        existing_feature_ids = _get_existing_feature_ids(task_dir)

    if not existing_feature_ids:
        return {
            "conflicts": [],
            "clean": [],
            "errors": ["No existing features to check against"],
            "output": "",
        }

    return check_conflicts_in_sandbox(
        repo_name=repo_name,
        task_id=task_id,
        new_feature_patch=feature_patch,
        existing_feature_ids=existing_feature_ids,
        timeout=timeout,
    )


# ---------------------------------------------------------------------------
# Main entry: verify_candidate
# ---------------------------------------------------------------------------

def verify_candidate(
    repo_name: str,
    task_id: int,
    feature_patch: str,
    tests_patch: str,
    existing_feature_ids: list[int] | None = None,
    timeout: int = 600,
) -> VerificationResult:
    """Run both checks on a candidate feature.

    ``overall_ok`` is True iff tests pass AND the patch conflicts with every
    existing feature in *existing_feature_ids* (auto-discovered if None).
    """
    result = VerificationResult()

    logger.info("Check 1/2: running candidate tests …")
    t = check_tests(repo_name, task_id, feature_patch, tests_patch, timeout=timeout)
    result.tests_ok = t["passed"]
    result.tests_output = t.get("output", "")
    result.tests_passed = t.get("tests_passed", 0)
    result.tests_failed = t.get("tests_failed", 0)
    if t.get("error"):
        result.error = t["error"]
        result.failure_reason = "tests_error"
        return result
    if not result.tests_ok:
        result.failure_reason = "tests_failed"
        return result
    logger.info("  ✓ tests passed (%d passed, %d failed)",
                result.tests_passed, result.tests_failed)

    logger.info("Check 2/2: checking merge conflicts …")
    c = check_conflicts(
        repo_name, task_id, feature_patch,
        existing_feature_ids=existing_feature_ids, timeout=timeout,
    )
    result.conflicts = c.get("conflicts", [])
    result.clean = c.get("clean", [])
    if c.get("errors"):
        result.error = "; ".join(c["errors"])

    expected = set(existing_feature_ids) if existing_feature_ids is not None else set(
        _get_existing_feature_ids(Path(DEFAULT_DATASET_DIR) / repo_name / f"task{task_id}")
    )
    if set(result.conflicts) != expected:
        missing = sorted(expected - set(result.conflicts))
        result.failure_reason = "missing_conflicts"
        logger.info("  ✗ conflicts with %d/%d features (missing: %s)",
                    len(result.conflicts), len(expected), missing)
        return result

    logger.info("  ✓ conflicts with all %d existing features", len(expected))
    result.overall_ok = True
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify a candidate feature: tests pass + conflicts with every existing feature.",
    )
    parser.add_argument("--task", required=True,
                        help="Task identifier as repo_name/taskN (e.g. pallets_click_task/task2068)")

    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--candidate-feature", type=int, metavar="FID",
                     help="Existing feature ID to use as the candidate (reads patches from dataset)")
    src.add_argument("--feature-patch", type=Path, metavar="PATH",
                     help="Path to candidate feature.patch file")
    parser.add_argument("--tests-patch", type=Path, metavar="PATH",
                        help="Path to candidate tests.patch file (required with --feature-patch)")

    parser.add_argument("--against", type=int, nargs="+", metavar="FID",
                        help="Feature IDs to check against (default: all features in task)")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--verbose", "-v", action="store_true")

    args = parser.parse_args()

    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    for name in ("cooperdata", "__main__"):
        logging.getLogger(name).setLevel(level)

    parts = args.task.strip("/").split("/")
    if len(parts) != 2 or not parts[1].startswith("task"):
        parser.error("--task must be repo_name/taskN, e.g. pallets_click_task/task2068")
    repo_name = parts[0]
    task_id = int(parts[1].replace("task", ""))

    if args.candidate_feature is not None:
        fdir = Path(DEFAULT_DATASET_DIR) / repo_name / f"task{task_id}" / f"feature{args.candidate_feature}"
        fp = fdir / "feature.patch"
        tp = fdir / "tests.patch"
        if not fp.exists():
            parser.error(f"Feature patch not found: {fp}")
        if not tp.exists():
            parser.error(f"Tests patch not found: {tp}")
        feature_patch = fp.read_text()
        tests_patch = tp.read_text()
        against = args.against
        if against is None:
            task_dir = Path(DEFAULT_DATASET_DIR) / repo_name / f"task{task_id}"
            against = [fid for fid in _get_existing_feature_ids(task_dir)
                       if fid != args.candidate_feature]
    else:
        if args.tests_patch is None:
            parser.error("--tests-patch is required when using --feature-patch")
        if not args.feature_patch.exists():
            parser.error(f"Feature patch not found: {args.feature_patch}")
        if not args.tests_patch.exists():
            parser.error(f"Tests patch not found: {args.tests_patch}")
        feature_patch = args.feature_patch.read_text()
        tests_patch = args.tests_patch.read_text()
        against = args.against

    result = verify_candidate(
        repo_name=repo_name, task_id=task_id,
        feature_patch=feature_patch, tests_patch=tests_patch,
        existing_feature_ids=against, timeout=args.timeout,
    )

    out = result.to_dict()
    if len(out.get("tests_output", "")) > 2000:
        out["tests_output"] = out["tests_output"][-2000:]
    json.dump(out, sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")
    sys.exit(0 if result.overall_ok else 1)


if __name__ == "__main__":
    main()
