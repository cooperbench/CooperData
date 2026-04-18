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
    """True if the task is viable: has combined.patch and its verification
    (noop/oracle per feature, 3-way merge per pair, combined check) all passed.

    ``baseline.json`` (stage 6 pass@N) is rendered into the PR body when
    present but is **not** a promotion gate — even all-zero baseline
    results are valid to review.
    """
    if not (task_dir / "combined.patch").exists():
        return False
    verif_path = task_dir / "verification.json"
    if not verif_path.exists():
        return False
    try:
        summary = (json.loads(verif_path.read_text()).get("summary") or {})
    except Exception:
        return False
    return (
        summary.get("all_features_valid", False)
        and summary.get("all_pairs_conflict", False)
        and summary.get("combined_verified", False)
    )


def _bool(ok: bool | None) -> str:
    return "PASS" if ok else "FAIL"


def _format_verification(task_dir: Path) -> str:
    """Render the task's verification.json into a reviewer-friendly block.

    verification.json contains (from eval.verify.verify_task):
      * noop/oracle per feature (tests must fail without patch, pass with it)
      * 3-way merge per pair (conflict markers must appear)
      * combined.patch external verification (every feature's tests pass)
    """
    verif_path = task_dir / "verification.json"
    if not verif_path.exists():
        return "_No verification.json found — task was not run through verify._"
    try:
        v = json.loads(verif_path.read_text())
    except Exception as e:
        return f"_Could not read verification.json: {e}_"

    summary = v.get("summary") or {}
    lines: list[str] = []

    overall_ok = (
        summary.get("all_features_valid", False)
        and summary.get("all_pairs_conflict", False)
        and summary.get("combined_verified", False)
    )
    lines.append(f"**Overall: {_bool(overall_ok)}**")
    lines.append(
        f"- Features (noop fails + oracle passes): "
        f"{summary.get('features_valid', 0)}/{summary.get('features_total', 0)}"
    )
    lines.append(
        f"- Pairs (git merge --no-ff produces conflict markers): "
        f"{summary.get('pairs_with_conflict', 0)}/{summary.get('pairs_total', 0)}"
    )
    lines.append(
        f"- combined.patch (all feature tests pass against it): "
        f"{_bool(summary.get('combined_verified', False))}"
    )

    # Per-feature noop/oracle table
    features = v.get("features") or []
    if features:
        lines.append("")
        lines.append("#### Per-feature: noop (no patch) / oracle (with patch)")
        lines.append("| Feature | Noop fails | Oracle passes | Added tests |")
        lines.append("|--------:|:----------:|:-------------:|:------------|")
        for f in features:
            fid = f.get("feature_id")
            noop_valid = (f.get("noop") or {}).get("noop_is_valid", False)
            oracle_valid = (f.get("oracle") or {}).get("oracle_is_valid", False)
            expected = f.get("expected_tests") or []
            exp_str = ", ".join(f"`{e}`" for e in expected[:5]) or "_(none added)_"
            if len(expected) > 5:
                exp_str += f" _(+{len(expected) - 5})_"
            lines.append(f"| {fid} | {_bool(noop_valid)} | {_bool(oracle_valid)} | {exp_str} |")

    # Pair conflict matrix: upper triangle; diagonal blank; lower mirrored
    pairs = v.get("pairs") or []
    if pairs:
        # Collect feature IDs seen in pairs (preserve numerical order)
        fids = sorted({fid for p in pairs for fid in (p.get("pair") or [])})
        # Flatten pair results into a dict for lookup
        status_by_pair: dict[tuple[int, int], str] = {}
        for p in pairs:
            fp = p.get("pair") or []
            if len(fp) != 2:
                continue
            a, b = sorted(fp)
            if p.get("apply_failed"):
                status_by_pair[(a, b)] = "err"
            else:
                status_by_pair[(a, b)] = "C" if p.get("has_conflict") else "."

        lines.append("")
        lines.append("#### Pair conflict matrix")
        lines.append("Legend: `C` = `git merge --no-ff` produced conflict markers; "
                     "`.` = clean merge (task INVALID); `err` = patch failed to apply.")
        # Header row
        header = "|     | " + " | ".join(f"f{f}" for f in fids) + " |"
        sep = "|:----|" + "|".join([":--:"] * len(fids)) + "|"
        lines.append(header)
        lines.append(sep)
        for i, a in enumerate(fids):
            cells: list[str] = []
            for j, b in enumerate(fids):
                if a == b:
                    cells.append("-")
                elif a < b:
                    cells.append(status_by_pair.get((a, b), "?"))
                else:
                    cells.append(status_by_pair.get((b, a), "?"))
            lines.append(f"| f{a} | " + " | ".join(cells) + " |")

        # Conflicted files per pair, listed once below the matrix
        detail_lines = []
        for p in pairs:
            fp = p.get("pair") or []
            if len(fp) != 2 or not p.get("has_conflict"):
                continue
            a, b = sorted(fp)
            files = p.get("conflicted_files") or []
            if not files:
                continue
            files_str = ", ".join(f"`{f}`" for f in files[:4])
            if len(files) > 4:
                files_str += f" _(+{len(files) - 4})_"
            detail_lines.append(f"- f{a} vs f{b}: {files_str}")
        if detail_lines:
            lines.append("")
            lines.append("Conflicted files per pair:")
            lines.extend(detail_lines)

    # Combined patch per-feature run
    combined = v.get("combined") or {}
    per = combined.get("per_feature") or {}
    if per:
        lines.append("")
        lines.append("#### combined.patch: per-feature test run")
        lines.append("| Feature | Status | Parsed PASS / FAIL |")
        lines.append("|--------:|:------:|:-------------------|")
        for fid, r in sorted(per.items(), key=lambda kv: int(kv[0])):
            parsed = r.get("parsed") or {}
            lines.append(
                f"| {fid} | {_bool(r.get('passed'))} | "
                f"{parsed.get('passed_count', 0)} / {parsed.get('failed_count', 0)} |"
            )

        failures = [fid for fid, r in per.items() if not r.get("passed")]
        if failures:
            lines.append("")
            lines.append("<details><summary>Failing output tails</summary>\n")
            for fid in failures:
                lines.append(f"\n**Feature {fid}** (exit={per[fid].get('exit_code')})")
                tail = (per[fid].get("output_tail") or "")[-1000:]
                lines.append("```")
                lines.append(tail)
                lines.append("```")
            lines.append("\n</details>")

    return "\n".join(lines)


def _format_baseline(task_dir: Path) -> str:
    """Render baseline.json (stage 6 agent-run validation) into a markdown block."""
    path = task_dir / "baseline.json"
    if not path.exists():
        return ""
    try:
        b = json.loads(path.read_text())
    except Exception as e:
        return f"_Could not read baseline.json: {e}_"

    lines: list[str] = []
    lines.append(
        f"**Model:** `{b.get('model','?')}` · "
        f"pass@{b.get('n_trials','?')} · "
        f"cost ${b.get('total_cost',0):.2f}"
    )
    lines.append(
        f"- Solo: any pair solved ≥1×? **{_bool(b.get('solo_any_pass'))}**"
    )
    lines.append(
        f"- Coop (with git collaboration): any pair solved ≥1×? **{_bool(b.get('coop_any_pass'))}**"
    )

    pairs = b.get("pairs") or []
    if pairs:
        n = b.get("n_trials", 0)
        solo = b.get("solo_pass_at_k") or {}
        coop = b.get("coop_pass_at_k") or {}
        lines.append("")
        lines.append(f"#### Per-pair pass@{n}")
        lines.append(f"| Pair | Solo | Coop |")
        lines.append("|:----:|:----:|:----:|")
        for p in pairs:
            a, bb = p
            key = f"{a},{bb}"
            lines.append(f"| f{a} vs f{bb} | {solo.get(key, 0)}/{n} | {coop.get(key, 0)}/{n} |")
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

    # Review checklist — only things a human must judge.  Tests/conflicts are
    # already run automatically (see the Verification results table below).
    sections.append(
        "### Review checklist (human judgment only)\n"
        "1. **Each feature is meaningful.** Read `feature*/feature.md` and skim the \n"
        "   patch — is this a plausible, self-contained behavioural change? Reject \n"
        "   rename-only / cosmetic / pure-refactor features.\n"
        "2. **`feature.md` matches the patch.** The spec should not overstate or \n"
        "   misdescribe what the code does.\n"
        "3. **`combined.patch` is a legitimate joint implementation.** It must \n"
        "   preserve every feature's behaviour — it is *not* acceptable to delete \n"
        "   or stub one feature to make another's tests pass.\n"
        "4. **Nothing unsafe in the diff.** Scan for secrets, hard-coded paths, \n"
        "   large binaries, or network calls to external services."
    )

    sections.append("### Verification results\n" + _format_verification(task_dir))

    baseline_block = _format_baseline(task_dir)
    if baseline_block:
        sections.append("### Agent baseline (pass@N)\n" + baseline_block)

    sections.append(
        "### Files in this PR\n"
        "- `feature*/feature.md` — human-readable spec\n"
        "- `feature*/feature.patch` — gold implementation\n"
        "- `feature*/tests.patch` — gold tests\n"
        "- `combined.patch` — single patch implementing all features\n"
        "- `verification.json` — noop/oracle per feature, pair conflicts, combined test results\n"
        "- `baseline.json` — pass@N results from agent-run validation\n"
        "- `controller_log.json` — generation history and entanglement graph\n"
        "- `Dockerfile`, `runner.sh` — self-contained build + test recipe"
    )

    sections.append(
        "### Try it yourself\n"
        "After checking out this branch, run a solo baseline with "
        "[`cooperbench`](https://pypi.org/project/cooperbench/):\n"
        "```bash\n"
        f"TOGETHERAI_API_KEY=... uv run cooperbench run \\\n"
        f"    -r {repo_name} -t {task_id} \\\n"
        "    --setting solo --backend docker \\\n"
        "    -a mini_swe_agent_v2 \\\n"
        "    -m together_ai/Qwen/Qwen3.5-9B \\\n"
        f"    -n solo-qwen-{task_id}\n"
        "```\n"
        f"Results land in `logs/solo-qwen-{task_id}/solo/{repo_name}/{task_id}/`."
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
