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


def _format_verification(task_dir: Path) -> str:
    """Format combined.patch verification results (per-feature test breakdown)."""
    verif_path = task_dir / "combined_verification.json"
    if not verif_path.exists():
        return "_No combined_verification.json found._"
    try:
        v = json.loads(verif_path.read_text())
    except Exception as e:
        return f"_Could not read combined_verification.json: {e}_"

    lines: list[str] = []
    top = "**Verified**" if v.get("verified") else "**NOT verified**"
    lines.append(
        f"{top} — combined.patch applied cleanly in a fresh container and each "
        "feature's tests ran against it."
    )

    per = v.get("per_feature") or {}
    if per:
        lines.append("")
        lines.append("| Feature | Status | Expected tests | Parsed PASS / FAIL |")
        lines.append("|--------:|:------:|:---------------|:-------------------|")
        for fid, r in sorted(per.items(), key=lambda kv: int(kv[0])):
            status = "PASS" if r.get("passed") else "FAIL"
            expected = r.get("expected") or []
            exp_str = ", ".join(f"`{e}`" for e in expected[:5]) or "_(no added tests)_"
            if len(expected) > 5:
                exp_str += f" _(+{len(expected) - 5} more)_"
            parsed = r.get("parsed") or {}
            p_pass = parsed.get("passed_count", 0)
            p_fail = parsed.get("failed_count", 0)
            lines.append(f"| {fid} | {status} | {exp_str} | {p_pass} / {p_fail} |")

        failures = [fid for fid, r in per.items() if not r.get("passed")]
        if failures:
            lines.append("")
            lines.append("<details><summary>Failure output</summary>\n")
            for fid in failures:
                lines.append(f"\n**Feature {fid}** (exit={per[fid].get('exit_code')})")
                tail = (per[fid].get("output_tail") or "")[-1000:]
                lines.append("```")
                lines.append(tail)
                lines.append("```")
            lines.append("\n</details>")
    return "\n".join(lines)


def _build_pr_body(task_dir: Path, repo_name: str, task_id: int) -> str:
    """Build a PR body that tells a reviewer exactly what to look at."""
    task_label = f"{repo_name}/task{task_id}"
    sections: list[str] = [f"## {task_label}"]

    # Summary line from controller_log.json
    ctrl_log = task_dir / "controller_log.json"
    summary_bits: list[str] = []
    if ctrl_log.exists():
        try:
            d = json.loads(ctrl_log.read_text())
            n_features = d.get("final_feature_count", "?")
            n_conflict = d.get("conflict_pairs", "?")
            n_total = d.get("total_pairs", "?")
            cost = d.get("total_cost", 0)
            summary_bits.append(f"**{n_features} features**")
            summary_bits.append(f"**{n_conflict}/{n_total} pairs conflict**")
            summary_bits.append(f"generation cost ${cost:.2f}")
        except Exception:
            pass
    if summary_bits:
        sections.append(" · ".join(summary_bits))

    # Review checklist
    sections.append(
        "### What to look for\n"
        "1. **Features are meaningful.** Each `feature*/feature.md` should describe a \n"
        "   plausible, self-contained change. Reject cosmetic/rename-only features.\n"
        "2. **Tests exercise the feature.** `feature*/tests.patch` should add tests that \n"
        "   actually depend on the feature's code changes (noop run would fail).\n"
        "3. **Pairs really conflict.** Spot-check a couple of feature pairs with \n"
        "   `git merge --no-ff` — conflict markers must appear in a real source file, \n"
        "   not just in imports or whitespace.\n"
        "4. **`combined.patch` is a legit joint implementation.** It should preserve \n"
        "   both features' behaviour, not delete one to satisfy the other.\n"
        "5. **Verification below passed.** If any feature failed in the table, the \n"
        "   task should not be merged as-is.\n"
        "6. **No leaked secrets / large binaries.** The diff should be just patches + \n"
        "   JSON logs + Dockerfile + runner.sh."
    )

    sections.append("### Verification results\n" + _format_verification(task_dir))

    sections.append(
        "### Files in this PR\n"
        "- `feature*/feature.md` — human-readable spec\n"
        "- `feature*/feature.patch` — gold implementation\n"
        "- `feature*/tests.patch` — gold tests\n"
        "- `combined.patch` — single patch implementing all features\n"
        "- `combined_verification.json` — external test-run results per feature\n"
        "- `controller_log.json` — generation history and entanglement graph\n"
        "- `Dockerfile`, `runner.sh` — self-contained build + test recipe"
    )
    return "\n\n".join(sections)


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
    body = _build_pr_body(task_dir, repo_name, task_id)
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
