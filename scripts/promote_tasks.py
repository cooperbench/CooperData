"""Promote viable tasks from ``dataset_unverified/`` to ``dataset/`` via PRs.

A task is **viable** only if it has a verified ``combined.patch``.  Tasks
without one are left in ``dataset_unverified/`` so they can be retried or
hand-patched later.

For every viable task:

1. Check whether a PR already exists (branch: ``task/<repo>-<id>``).
2. If not, create a new branch, copy the task dir into ``dataset/``,
   commit, push, and open a PR.

Once a reviewer merges the PR, the task lives in ``dataset/`` on ``main``.

Requirements:
  - ``gh`` CLI authenticated (``gh auth status``).
  - Current working tree clean.

Usage::

    # List what would be promoted without touching git
    uv run python scripts/promote_tasks.py --dry-run

    # Open PRs for every newly viable task
    uv run python scripts/promote_tasks.py

    # Only one repo
    uv run python scripts/promote_tasks.py --only flask_task
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger("promote_tasks")


def _run(cmd: list[str], check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=capture, text=True, check=check)


def _branch_name(repo_name: str, task_id: int) -> str:
    return f"task/{repo_name}-{task_id}"


def _pr_exists(branch: str) -> bool:
    """Return True if a PR already exists for *branch* (open or closed)."""
    r = _run(
        ["gh", "pr", "list", "--head", branch, "--state", "all", "--json", "number"],
        check=False,
    )
    if r.returncode != 0:
        logger.warning("gh pr list failed: %s", r.stderr[:200])
        return False
    try:
        return len(json.loads(r.stdout)) > 0
    except json.JSONDecodeError:
        return False


def _task_verified(task_dir: Path) -> bool:
    """True if the task has a combined.patch (success-path artifact)."""
    return (task_dir / "combined.patch").exists()


def _build_pr_body(task_dir: Path) -> str:
    parts: list[str] = []
    ctrl_log = task_dir / "controller_log.json"
    if ctrl_log.exists():
        try:
            d = json.loads(ctrl_log.read_text())
            n_features = d.get("final_feature_count", "?")
            n_conflict = d.get("conflict_pairs", "?")
            n_total = d.get("total_pairs", "?")
            cost = d.get("total_cost", 0)
            parts.append(
                f"**{n_features} features, {n_conflict}/{n_total} pairs conflict, "
                f"generation cost ${cost:.2f}**"
            )
        except Exception:
            pass

    verif = task_dir / "combined_verification.json"
    if verif.exists():
        try:
            v = json.loads(verif.read_text())
            if v.get("verified"):
                parts.append("combined.patch: **verified** against every feature's tests")
            else:
                parts.append("combined.patch: **NOT verified** (candidate only)")
        except Exception:
            pass

    parts.append(
        "\nArtifacts:\n"
        "- `feature*/feature.patch` — implementation\n"
        "- `feature*/tests.patch` — test suite\n"
        "- `combined.patch` — joint gold solution (if present)\n"
        "- `controller_log.json` — generation history\n"
    )
    return "\n\n".join(parts)


def promote_task(
    task_dir: Path,
    repo_name: str,
    task_id: int,
    *,
    promote_dir: Path,
    dry_run: bool = False,
) -> str:
    """Create a PR promoting a single task.  Returns a status string."""
    branch = _branch_name(repo_name, task_id)
    if _pr_exists(branch):
        return "pr_exists"

    if dry_run:
        return "would_promote"

    dest = promote_dir / repo_name / f"task{task_id}"
    if dest.exists():
        return "already_in_dataset"

    # New branch from main
    _run(["git", "checkout", "main"])
    _run(["git", "pull", "--ff-only"], check=False)
    _run(["git", "checkout", "-b", branch])

    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(task_dir, dest)

    _run(["git", "add", str(dest)])
    title = f"Task: {repo_name}/task{task_id}"
    body = _build_pr_body(task_dir)
    _run(["git", "commit", "-m", title, "-m", body])
    _run(["git", "push", "--set-upstream", "origin", branch])

    _run(["gh", "pr", "create", "--title", title, "--body", body])
    return "promoted"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--unverified-dir", type=Path, default=Path("dataset_unverified"))
    parser.add_argument("--dataset-dir", type=Path, default=Path("dataset"))
    parser.add_argument("--only", help="Only process this repo_name (e.g. flask_task)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    if not args.unverified_dir.exists():
        raise SystemExit(f"No such dir: {args.unverified_dir}")

    tasks: list[tuple[Path, str, int]] = []
    for repo_dir in sorted(args.unverified_dir.iterdir()):
        if not repo_dir.is_dir():
            continue
        if args.only and repo_dir.name != args.only:
            continue
        for task_dir in sorted(repo_dir.glob("task*")):
            if not task_dir.is_dir():
                continue
            try:
                task_id = int(task_dir.name.removeprefix("task"))
            except ValueError:
                continue
            if not _task_verified(task_dir):
                logger.info("skip %s/task%d (no verified combined.patch — not a viable task yet)",
                            repo_dir.name, task_id)
                continue
            tasks.append((task_dir, repo_dir.name, task_id))

    logger.info("Found %d candidate task(s) in %s", len(tasks), args.unverified_dir)

    counts: dict[str, int] = {}
    for task_dir, repo_name, task_id in tasks:
        status = promote_task(
            task_dir, repo_name, task_id,
            promote_dir=args.dataset_dir,
            dry_run=args.dry_run,
        )
        counts[status] = counts.get(status, 0) + 1
        logger.info("%s/task%d -> %s", repo_name, task_id, status)

    logger.info("=" * 50)
    for k, v in sorted(counts.items()):
        logger.info("  %s: %d", k, v)


if __name__ == "__main__":
    main()
