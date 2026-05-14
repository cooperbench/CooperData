"""End-to-end pipeline for CooperBench data generation.

Runs the full pipeline in stages, saving outputs to a timestamped run
directory under ``logs/pipeline_runs/``.  Each stage can be run on its own;
when starting mid-pipeline, outputs from earlier stages are forked from a
previous run directory.

Stages:
  1. collect  – Fetch merged PRs from GitHub and build SWE-bench instances.
  2. filter   – Drop PRs without usable test patches / oversize diffs.
  3. seed     – For each candidate: create ``dataset_unverified/<repo>_task/
                task<N>/feature1/`` with the PR's gold patches, build the
                per-task Docker image, and run feature1's tests.
  4. generate – LLM controller adds features 2..N to each task, each
                verified to conflict with every existing feature.
  5. combine  – Generate a single ``combined.patch`` implementing every
                feature, then independently verify (noop / oracle / pair
                merge / combined) and write ``verification.json``.

Usage::

    # Full pipeline — everything after --repo is auto-derived from the
    # SWE-smith profile (repo_name, repo_url, install_cmd, swesmith_image).
    python -m cooperdata.generation.pipeline --repo pallets/flask

    # Re-run one stage on the same repo; earlier stages' artifacts are
    # picked up from the stable run dir automatically.
    python -m cooperdata.generation.pipeline --repo pallets/flask --stage generate

    # Wipe and start fresh.
    python -m cooperdata.generation.pipeline --repo pallets/flask --fresh
"""

from __future__ import annotations

import argparse
import json
import logging
from typing import Any
import shutil
import time
from pathlib import Path

from dotenv import load_dotenv

from cooperdata.utils import DEFAULT_DATASET_DIR

load_dotenv()

logger = logging.getLogger(__name__)

STAGES = ["collect", "filter", "seed", "generate", "combine", "validate"]


def _run_dir(repo_name: str) -> Path:
    """One stable dir per repo: ``logs/pipeline_runs/<repo_name>/``.

    Re-invoking the pipeline on the same repo reuses this directory so that
    each stage's built-in idempotency kicks in (collect skips if prs.jsonl
    exists, build_instances resumes from `seen`, seed skips tasks whose
    image already exists, etc.).  Use ``--fresh`` or remove the dir to
    start over from scratch.
    """
    return Path("logs") / "pipeline_runs" / repo_name


def _save_config(run_dir: Path, config: dict) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "pipeline_config.json").write_text(
        json.dumps(config, indent=2, default=str)
    )




# ---------------------------------------------------------------------------
# Stage 1: Collect
# ---------------------------------------------------------------------------

def stage_collect(run_dir: Path, config: dict) -> dict:
    """Collect PRs from GitHub. Instance building is deferred to stage_filter."""
    from cooperdata.generation.ingest.collect import collect_prs

    stage_dir = run_dir / "stage1_collect"
    stage_dir.mkdir(parents=True, exist_ok=True)

    repo = config["repo"]
    max_pulls = config.get("max_pulls", 200)

    logger.info("=== Stage 1: COLLECT PRs from %s (max=%d) ===", repo, max_pulls)

    prs_path = collect_prs(repo, stage_dir, max_pulls=max_pulls)
    prs_copy = stage_dir / "prs.jsonl"
    if prs_path != prs_copy and prs_path.exists():
        shutil.copy2(prs_path, prs_copy)

    n_prs = sum(1 for _ in open(prs_path)) if prs_path.exists() else 0

    result = {
        "prs_path": str(prs_path),
        "total_prs": n_prs,
    }
    (stage_dir / "result.json").write_text(json.dumps(result, indent=2))
    logger.info("Collect done: %d PRs fetched (instances will be built per batch)", n_prs)
    return result


# ---------------------------------------------------------------------------
# Stage 2: Filter
# ---------------------------------------------------------------------------

def stage_filter(run_dir: Path, config: dict, batch: int = 0) -> dict:
    """Build instances for this batch of PRs, then filter for seed quality.

    ``batch`` windows into the raw PRs list: batch 0 processes PRs 0–(batch_size-1),
    batch 1 processes PRs batch_size–(2*batch_size-1), etc.  Instances are built
    on demand via the GitHub API for only that PR window.  If the window is empty,
    returns ``{"total_candidates": 0}`` so the caller can detect exhaustion.
    """
    from cooperdata.generation.ingest.collect import build_instances, filter_instances

    stage_dir = run_dir / "stage2_filter"
    stage_dir.mkdir(parents=True, exist_ok=True)

    collect_dir = run_dir / "stage1_collect"
    repo_slug = config["repo"].replace("/", "-")
    prs_path = collect_dir / "prs" / f"{repo_slug}-prs.jsonl"
    if not prs_path.exists():
        prs_files = list(collect_dir.glob("**/*-prs.jsonl"))
        if prs_files:
            prs_path = prs_files[0]
        else:
            raise FileNotFoundError(f"No PRs JSONL in {collect_dir}")

    batch_size = config.get("batch_size", 200)
    batch_start = batch * batch_size
    sleep_interval = config.get("sleep_interval", 2)

    with open(prs_path) as f:
        total_prs = sum(1 for line in f if line.strip())

    logger.info(
        "=== Stage 2: FILTER — building instances for PR batch %d "
        "(PRs %d–%d of %d) ===",
        batch, batch_start, min(batch_start + batch_size, total_prs) - 1, total_prs,
    )

    if batch_start >= total_prs:
        result = {
            "prs_path": str(prs_path),
            "batch": batch,
            "batch_start": batch_start,
            "total_prs": total_prs,
            "total_candidates": 0,
            "candidates_with_images": 0,
            "candidate_pull_numbers": [],
            "matched_pull_numbers": [],
        }
        suffix = f"_batch{batch}"
        (stage_dir / f"result{suffix}.json").write_text(json.dumps(result, indent=2))
        (stage_dir / "candidates.jsonl").write_text("")
        logger.info("Filter done: PR window exhausted after %d batch(es)", batch)
        return result

    # Build instances for only this batch's PR window into a per-batch file
    batch_insts_path = stage_dir / f"batch{batch}_insts.jsonl"
    build_instances(
        prs_path,
        batch_insts_path,
        sleep_interval=sleep_interval,
        pr_offset=batch_start,
        pr_limit=batch_size,
    )

    candidates = filter_instances(
        batch_insts_path,
        min_test_lines=config.get("min_test_lines", 5),
        max_patch_lines=config.get("max_patch_lines", 500),
        max_patch_files=config.get("max_patch_files", 10),
    ) if batch_insts_path.exists() else []

    n_insts = sum(1 for line in open(batch_insts_path) if line.strip()) \
        if batch_insts_path.exists() else 0

    # Save candidates for this batch; also update the stable path for stage_seed
    suffix = f"_batch{batch}"
    cand_path = stage_dir / f"candidates{suffix}.jsonl"
    with open(cand_path, "w") as f:
        for c in candidates:
            f.write(json.dumps(c, default=str) + "\n")
    with open(stage_dir / "candidates.jsonl", "w") as f:
        for c in candidates:
            f.write(json.dumps(c, default=str) + "\n")

    # If we have image constraints, note which task IDs have images
    available_images = config.get("available_images", [])
    if available_images:
        matched = [c for c in candidates
                   if c.get("pull_number") in available_images]
        unmatched = [c for c in candidates
                     if c.get("pull_number") not in available_images]
        with open(stage_dir / f"candidates_with_images{suffix}.jsonl", "w") as f:
            for c in matched:
                f.write(json.dumps(c, default=str) + "\n")
        logger.info(
            "Filter: %d candidates, %d have Docker images, %d do not",
            len(candidates), len(matched), len(unmatched),
        )
    else:
        matched = candidates

    result = {
        "prs_path": str(prs_path),
        "batch": batch,
        "batch_start": batch_start,
        "batch_end": batch_start + batch_size,
        "total_prs": total_prs,
        "total_instances_built": n_insts,
        "total_candidates": len(candidates),
        "candidates_with_images": len(matched),
        "candidate_pull_numbers": [c.get("pull_number") for c in candidates],
        "matched_pull_numbers": [c.get("pull_number") for c in matched],
    }
    (stage_dir / f"result{suffix}.json").write_text(json.dumps(result, indent=2))
    logger.info(
        "Filter done: %d instances built → %d candidates [batch %d, PRs %d–%d of %d]",
        n_insts, len(candidates), batch, batch_start,
        min(batch_start + batch_size, total_prs) - 1, total_prs,
    )
    return result


# ---------------------------------------------------------------------------
# Stage 3: Seed
# ---------------------------------------------------------------------------

def _check_image_exists(image_name: str) -> bool:
    """Return True if a Docker image exists locally."""
    import subprocess
    r = subprocess.run(
        ["docker", "image", "inspect", image_name],
        capture_output=True, timeout=15,
    )
    return r.returncode == 0


def stage_seed(run_dir: Path, config: dict, batch: int = 0) -> dict:
    """Convert filtered PRs to task directories backed by SWE-smith images.

    For each candidate PR: create ``dataset_unverified/<repo>_task/task<N>/
    feature1/`` with the PR's gold patches, call ``convert_swesmith.convert_task``
    to build the per-task Docker image from the repo's SWE-smith base, and
    validate feature1's tests pass.  Stops after *max_tasks* validated tasks.
    """
    from cooperdata.generation.ingest.onboard import (
        convert_pr_to_task,
        validate_task,
    )
    from cooperdata.utils import get_base_image_name, get_image_name

    stage_dir = run_dir / "stage3_seed"
    stage_dir.mkdir(parents=True, exist_ok=True)

    filter_dir = run_dir / "stage2_filter"
    skip_validate = config.get("skip_validate", False)
    max_tasks = config.get("max_tasks", 0)  # 0 = unlimited
    repo_name = config["repo_name"]
    repo_url = config["repo_url"]
    model = config.get("model", "gemini/gemini-3-flash-preview")
    dataset_dir = Path(config.get("dataset_dir", DEFAULT_DATASET_DIR))

    base_img = get_base_image_name(repo_name)
    if not _check_image_exists(base_img):
        raise RuntimeError(
            f"SWE-smith base image not found: {base_img}\n"
            f"Run 'python -m cooperdata.generation.ingest.convert_swesmith "
            f"base --repo {config['repo']}' first."
        )

    cand_path = filter_dir / "candidates.jsonl"
    if not cand_path.exists():
        raise FileNotFoundError(f"No candidates JSONL in {filter_dir}")

    candidates = []
    with open(cand_path) as f:
        for line in f:
            line = line.strip()
            if line:
                candidates.append(json.loads(line))

    # Process candidates whose per-task image already exists first
    def _has_image(c: dict) -> bool:
        img = get_image_name(repo_name, c.get("pull_number", 0))
        return _check_image_exists(img)

    with_img = [c for c in candidates if _has_image(c)]
    without_img = [c for c in candidates if c not in with_img]
    ordered = with_img + without_img

    logger.info(
        "=== Stage 3: SEED %d candidates as %s "
        "(%d have existing per-task images, max_tasks=%s) ===",
        len(candidates), repo_name, len(with_img),
        max_tasks or "unlimited",
    )

    repo_dir = dataset_dir / repo_name
    if config.get("clear_dataset") and repo_dir.exists():
        logger.info("Clearing existing dataset dir: %s", repo_dir)
        shutil.rmtree(repo_dir)

    results: list[dict] = []
    n_validated = 0

    for i, inst in enumerate(ordered):
        if max_tasks and n_validated >= max_tasks:
            logger.info("Reached max_tasks=%d, stopping seed stage", max_tasks)
            break

        pull_num = inst.get("pull_number", 0)
        has_existing_image = inst in with_img
        logger.info(
            "--- Seeding PR #%d (%d/%d) [image=%s] ---",
            pull_num, i + 1, len(ordered),
            "cached" if has_existing_image else "will build",
        )

        try:
            task_dir = convert_pr_to_task(
                inst, repo_name, repo_url,
                dataset_dir=dataset_dir,
                model_name=model,
                install_cmd=config.get("install_cmd", ""),
                swesmith_image=config.get("swesmith_image"),
            )
        except Exception as e:
            logger.error("Seed failed for PR #%d: %s", pull_num, e)
            results.append({"pull_number": pull_num, "status": "convert_failed",
                            "error": str(e)})
            continue

        entry = {"pull_number": pull_num, "task_dir": str(task_dir),
                 "had_existing_image": has_existing_image}

        if not skip_validate:
            val = validate_task(repo_name, pull_num, dataset_dir,
                                auto_build=False)
            entry["validation"] = val
            if val.get("passed"):
                entry["status"] = "validated"
                n_validated += 1
                logger.info("PR #%d: VALIDATED (%d/%s)",
                            pull_num, n_validated, max_tasks or "∞")
            else:
                entry["status"] = "validation_failed"
                logger.warning("PR #%d: validation failed: %s",
                               pull_num, val.get("error", val.get("output", "")[:200]))
                # Remove task dir — failed tasks have no place in dataset/
                if task_dir.exists():
                    shutil.rmtree(task_dir)
                    logger.info("Removed failed task dir: %s", task_dir)
        else:
            entry["status"] = "onboarded"
            n_validated += 1

        results.append(entry)

    validated = [r for r in results if r["status"] in ("validated", "onboarded")]
    failed = [r for r in results if r["status"] not in ("validated", "onboarded")]

    result = {
        "total_candidates": len(candidates),
        "processed": len(results),
        "validated": len(validated),
        "failed": len(failed),
        "tasks": results,
        "validated_task_ids": [r["pull_number"] for r in validated],
    }
    suffix = f"_batch{batch}"
    (stage_dir / f"result{suffix}.json").write_text(json.dumps(result, indent=2, default=str))
    logger.info("Onboard done: %d validated, %d failed out of %d processed",
                len(validated), len(failed), len(results))
    return result


# ---------------------------------------------------------------------------
# Stage 4: Generate
# ---------------------------------------------------------------------------

def _run_single_task(
    tid: int,
    repo_name: str,
    dataset_dir: Path,
    ctrl_config,
    stage_dir: Path,
) -> dict:
    """Run controller on a single task (designed for parallel execution)."""
    from cooperdata.generation.generate.controller import run_controller

    task_dir = dataset_dir / repo_name / f"task{tid}"
    if not task_dir.exists():
        logger.warning("Task dir not found: %s", task_dir)
        entry = {"task_id": tid, "status": "missing"}
        (stage_dir / f"task{tid}_result.json").write_text(
            json.dumps(entry, indent=2, default=str)
        )
        return entry

    logger.info("--- Controller for task%d STARTING ---", tid)

    try:
        state = run_controller(task_dir, ctrl_config)
        conflict_pairs = sum(1 for e in state.entanglement if e.has_conflict)
        total_pairs = len(state.entanglement)
        entry = {
            "task_id": tid,
            "status": "completed",
            "features": len(state.features),
            "conflict_pairs": conflict_pairs,
            "total_pairs": total_pairs,
            "all_pairs_conflict": (total_pairs > 0 and conflict_pairs == total_pairs),
            "any_pair_conflict": conflict_pairs >= 1,
            "total_cost": state.total_cost,
            "actions": len(state.history),
        }
    except Exception as e:
        logger.error("Controller failed for task%d: %s", tid, e, exc_info=True)
        entry = {"task_id": tid, "status": "failed", "error": str(e)}

    (stage_dir / f"task{tid}_result.json").write_text(
        json.dumps(entry, indent=2, default=str)
    )
    logger.info("--- Controller for task%d DONE: %s ---", tid, entry.get("status"))
    return entry


def stage_generate(run_dir: Path, config: dict, batch: int = 0) -> dict:
    """Run the controller agent on each validated task.

    Tasks are processed in parallel up to *concurrency* workers.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from cooperdata.generation.generate.controller import ControllerConfig

    stage_dir = run_dir / "stage4_generate"
    stage_dir.mkdir(parents=True, exist_ok=True)
    batch_dir = stage_dir / f"batch{batch}"
    batch_dir.mkdir(parents=True, exist_ok=True)

    seed_dir = run_dir / "stage3_seed"
    seed_result_path = seed_dir / f"result_batch{batch}.json"
    if not seed_result_path.exists():
        raise FileNotFoundError(f"No seed result for batch {batch} in {seed_dir}")

    seed_result = json.loads(seed_result_path.read_text())
    task_ids = seed_result.get("validated_task_ids", [])

    repo_name = config["repo_name"]
    dataset_dir = Path(config.get("dataset_dir", DEFAULT_DATASET_DIR))
    model = config.get("model", "gemini/gemini-3-flash-preview")
    concurrency = config.get("concurrency", 1)

    logger.info("=== Stage 4: GENERATE on %d tasks in %s (concurrency=%d) ===",
                len(task_ids), repo_name, concurrency)

    ctrl_config = ControllerConfig(
        model_name=model,
        target_features=config.get("target_features", 8),
        max_features=config.get("max_features", 12),
        max_cost=config.get("max_cost", 3.0),
        max_consecutive_failures=config.get("max_failures", 3),
        expand_cost_limit=config.get("expand_cost_limit", 0.50),
        decompose_cost_limit=config.get("decompose_cost_limit", 0.50),
        resolve_cost_limit=config.get("resolve_cost_limit", 0.50),
        timeout=config.get("timeout", 600),
    )

    results = []
    if concurrency <= 1:
        for i, tid in enumerate(task_ids):
            logger.info("--- Task %d/%d ---", i + 1, len(task_ids))
            entry = _run_single_task(tid, repo_name, dataset_dir, ctrl_config, batch_dir)
            results.append(entry)
    else:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {
                pool.submit(
                    _run_single_task, tid, repo_name, dataset_dir, ctrl_config, batch_dir,
                ): tid
                for tid in task_ids
            }
            for future in as_completed(futures):
                tid = futures[future]
                try:
                    entry = future.result()
                except Exception as e:
                    logger.error("Controller thread for task%d crashed: %s", tid, e)
                    entry = {"task_id": tid, "status": "failed", "error": str(e)}
                results.append(entry)

    # Remove tasks that are not useful benchmark data:
    # - fewer than 2 features, OR
    # - no pair conflicts at all (the task fails to exhibit any coordination
    #   between features)
    # Tasks where SOME pairs conflict and others merge cleanly are kept --
    # we try for full pairwise conflicts but do not require it.
    #
    # When the controller raises (e.g. transient Gemini API reset), `r` lacks
    # a `features` key. Don't conflate that with "0 features" — features
    # accepted earlier are already on disk; count them so we don't rmtree
    # accepted work just because the final controller call exploded.
    pruned = 0
    for r in results:
        task_dir = dataset_dir / repo_name / f"task{r['task_id']}"
        feature_count = r.get("features")
        if feature_count is None and task_dir.exists():
            feature_count = sum(
                1 for p in task_dir.iterdir()
                if p.is_dir() and p.name.startswith("feature")
            )
        if (feature_count or 0) < 2:
            reason = "single-feature"
        elif r.get("conflict_pairs", 0) < 1:
            reason = "no-pair-conflicts"
        else:
            continue
        if task_dir.exists():
            shutil.rmtree(task_dir)
            logger.info("Pruned task%d (%s): %s", r['task_id'], reason, task_dir)
            pruned += 1

    total_features = sum(r.get("features", 0) for r in results)
    total_conflict_pairs = sum(r.get("conflict_pairs", 0) for r in results)
    total_cost = sum(r.get("total_cost", 0) for r in results)

    result = {
        "tasks": results,
        "summary": {
            "total_tasks": len(task_ids),
            "completed": sum(1 for r in results if r["status"] == "completed"),
            "failed": sum(1 for r in results if r["status"] == "failed"),
            "total_features": total_features,
            "total_conflict_pairs": total_conflict_pairs,
            "total_cost": total_cost,
            "pruned": pruned,
        },
    }
    suffix = f"_batch{batch}"
    (stage_dir / f"result{suffix}.json").write_text(json.dumps(result, indent=2, default=str))
    logger.info(
        "Controller done: %d tasks, %d features, %d conflict pairs, $%.2f (%d pruned)",
        len(task_ids), total_features, total_conflict_pairs, total_cost, pruned,
    )
    return result


# ---------------------------------------------------------------------------
# Stage 5: Combine
# ---------------------------------------------------------------------------

def _task_id(td: Path) -> int:
    """Return the integer task ID from a task directory path, or -1 on parse failure."""
    try:
        return int(td.name.removeprefix("task"))
    except ValueError:
        return -1


def stage_combine(run_dir: Path, config: dict, batch: int = 0) -> dict:
    """Generate and externally verify combined.patch for each surviving task.

    When called with a ``batch`` number, only processes tasks whose IDs appear
    in that batch's seed result (``stage3_seed/result_batch{N}.json``), so
    stale task dirs from earlier batches are not re-processed.
    """
    from cooperdata.generation.generate.combined import generate_combined_patch

    stage_dir = run_dir / "stage5_combine"
    stage_dir.mkdir(parents=True, exist_ok=True)

    repo_name = config["repo_name"]
    dataset_dir = Path(config.get("dataset_dir", DEFAULT_DATASET_DIR))
    repo_dir = dataset_dir / repo_name

    model = config.get("model", "gemini/gemini-3-flash-preview")
    # Default strong-model is genuinely stronger than the default flash model
    # so the retry branch below actually fires. Pre-v1.3 the default was
    # equal to `model`, leaving the retry dormant — see typeguard cons #3.
    # Note: must be a valid Gemini model id on the v1alpha API; the bare
    # name `gemini-3-pro` 404s — use `gemini-3-pro-preview` (the pro pair
    # to gemini-3-flash-preview).
    strong_model = config.get("strong_model", "gemini/gemini-3-pro-preview")
    cost_limit = config.get("combined_cost_limit",
                            config.get("resolve_cost_limit", 1.00))
    step_limit = config.get("combined_step_limit", 80)
    timeout = config.get("timeout", 600)
    check_full_suite = config.get("check_full_suite", True)

    if not repo_dir.exists():
        logger.warning("No repo dir %s, skipping combined stage", repo_dir)
        return {"summary": {"tasks": 0, "verified": 0, "failed": 0}}

    # Restrict to current batch's tasks so stale dirs from earlier batches
    # are not re-processed when running in the retry loop.
    seed_result_path = run_dir / "stage3_seed" / f"result_batch{batch}.json"
    if seed_result_path.exists():
        batch_task_ids = set(
            json.loads(seed_result_path.read_text()).get("validated_task_ids", [])
        )
    else:
        batch_task_ids = None  # non-batch / standalone invocation: process all

    task_dirs = sorted(
        td for td in repo_dir.glob("task*")
        if td.is_dir()
        and (batch_task_ids is None
             or _task_id(td) in batch_task_ids)
        and sum(1 for p in td.iterdir() if p.is_dir() and p.name.startswith("feature")) >= 2
    )
    concurrency = config.get("concurrency", 1)
    logger.info(
        "=== Stage 5: COMBINE — combined.patch for %d tasks in %s "
        "(model=%s, concurrency=%d) ===",
        len(task_dirs), repo_name, model, concurrency,
    )

    def _run_one(td: Path) -> dict:
        task_id = _task_id(td)
        if task_id == -1:
            return {"task_id": -1, "verified": False,
                    "failure_reason": "bad_task_dir", "task_dir": str(td)}
        try:
            traj_dir = stage_dir / f"task{task_id}" / "agent_artifacts"
            r = generate_combined_patch(
                td, repo_name, task_id,
                model_name=model,
                cost_limit=cost_limit,
                step_limit=step_limit,
                timeout=timeout,
                traj_dir=traj_dir,
                check_full_suite=check_full_suite,
            )
            # Strong-model retry — only on failures a smarter model can plausibly
            # fix. Collection errors (import / compile failures in combined.patch)
            # and "some_feature_invalid" (an individual feature is broken) are
            # not model-quality bugs and would just burn 3× cost. See v1.3
            # typeguard cons #3.
            RETRYABLE_REASONS = {
                "combined_test_failure",
                "combined_regressed_parametrization",
                # Pre-v1.3 generic reason; treat as test failure for retry purposes.
                "verification_failed",
            }
            if (
                not r.verified
                and strong_model
                and strong_model != model
                and r.failure_reason in RETRYABLE_REASONS
            ):
                candidate = td / "combined.candidate.patch"
                if candidate.exists():
                    # Save first attempt for audit before overwriting
                    candidate.rename(td / "combined.candidate.first_attempt.patch")
                logger.info(
                    "task%d: %s failed (reason=%s), retrying with %s (cost=%sx) …",
                    task_id, model, r.failure_reason, strong_model,
                    int(cost_limit * 3 / cost_limit) if cost_limit else "n/a",
                )
                first_cost = r.agent_cost
                r = generate_combined_patch(
                    td, repo_name, task_id,
                    model_name=strong_model,
                    cost_limit=cost_limit * 3,
                    step_limit=step_limit,
                    timeout=timeout,
                    traj_dir=traj_dir / "strong_model_retry",
                    check_full_suite=check_full_suite,
                )
                # Surface that we retried + cumulative cost for the per-task entry.
                r.agent_cost += first_cost
                r.failure_reason = (
                    None if r.verified
                    else f"{r.failure_reason}_after_strong_retry"
                )
            entry = {
                "task_id": task_id,
                "verified": r.verified,
                "bytes": r.bytes,
                "agent_cost": r.agent_cost,
                "failure_reason": r.failure_reason,
                "failing_features": r.failing_features,
            }
        except Exception as e:
            logger.exception("Combined stage failed for task %d", task_id)
            entry = {"task_id": task_id, "verified": False,
                     "failure_reason": "exception", "error": str(e)}
        (stage_dir / f"task{task_id}_result.json").write_text(
            json.dumps(entry, indent=2, default=str)
        )
        return entry

    if concurrency <= 1:
        results: list[dict] = [_run_one(td) for td in task_dirs]
    else:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        results = []
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {pool.submit(_run_one, td): td for td in task_dirs}
            for f in as_completed(futures):
                try:
                    results.append(f.result())
                except Exception as e:
                    logger.error("Combined worker for %s crashed: %s",
                                 futures[f], e)

    n_verified = sum(1 for r in results if r.get("verified"))
    total_cost = sum(r.get("agent_cost", 0.0) for r in results)
    summary = {
        "tasks": len(task_dirs),
        "verified": n_verified,
        "failed": len(task_dirs) - n_verified,
        "total_cost": total_cost,
    }
    suffix = f"_batch{batch}"
    (stage_dir / f"result{suffix}.json").write_text(
        json.dumps({"tasks": results, "summary": summary}, indent=2, default=str)
    )
    logger.info("Combined done: %d/%d tasks verified", n_verified, len(task_dirs))
    return {"tasks": results, "summary": summary}


# ---------------------------------------------------------------------------
# Stage 6: Agent-run validation (pass@N solo + coop)
# ---------------------------------------------------------------------------

def stage_validate(run_dir: Path, config: dict, batch: int = 0) -> dict:
    """Run pass@N solo + coop against the baseline endpoint per viable task.

    Only tasks that passed the combine stage (have a verified ``combined.patch``
    and ``all_features_valid`` / ``any_pair_conflict`` in their
    ``verification.json``) are validated.  When called with a ``batch`` number,
    restricts to that batch's tasks so stale dirs from earlier batches are skipped.
    """
    from cooperdata.generation.validate import validate_task

    stage_dir = run_dir / "stage6_validate"
    stage_dir.mkdir(parents=True, exist_ok=True)
    trajectories_dir = Path("logs/validate")

    repo_name = config["repo_name"]
    dataset_dir = Path(config.get("dataset_dir", DEFAULT_DATASET_DIR))
    repo_dir = dataset_dir / repo_name
    n_trials = config.get("baseline_trials", 3)
    timeout = config.get("baseline_timeout", 1800)
    concurrency = config.get("baseline_concurrency", 6)

    if not repo_dir.exists():
        logger.warning("No repo dir %s, skipping validate stage", repo_dir)
        return {"summary": {"tasks": 0, "solo_any": 0, "coop_any": 0}}

    seed_result_path = run_dir / "stage3_seed" / f"result_batch{batch}.json"
    if seed_result_path.exists():
        batch_task_ids: set[int] | None = set(
            json.loads(seed_result_path.read_text()).get("validated_task_ids", [])
        )
    else:
        batch_task_ids = None

    def _viable(td: Path) -> bool:
        v = td / "verification.json"
        if not (td / "combined.patch").exists() or not v.exists():
            return False
        try:
            s = json.loads(v.read_text()).get("summary") or {}
        except Exception:
            return False
        return bool(
            s.get("all_features_valid")
            and s.get("any_pair_conflict")
            and s.get("combined_verified")
        )

    task_dirs = sorted(
        td for td in repo_dir.glob("task*")
        if td.is_dir()
        and (batch_task_ids is None or _task_id(td) in batch_task_ids)
        and _viable(td)
    )
    logger.info(
        "=== Stage 6: VALIDATE — pass@%d solo+coop for %d tasks in %s ===",
        n_trials, len(task_dirs), repo_name,
    )

    results: list[dict] = []
    for td in task_dirs:
        try:
            task_id = int(td.name.removeprefix("task"))
        except ValueError:
            continue
        try:
            baseline = validate_task(
                td, repo_name, task_id,
                n_trials=n_trials,
                timeout=timeout,
                stage_dir=trajectories_dir,
                concurrency=concurrency,
            )
            results.append({
                "task_id": task_id,
                "solo_any_pass": baseline.any_pass("solo"),
                "coop_any_pass": baseline.any_pass("coop"),
                "total_cost": baseline.total_cost,
                "n_trials": baseline.n_trials,
            })
        except Exception as e:
            logger.exception("Validate failed for task %d", task_id)
            results.append({"task_id": task_id, "error": str(e)})

    summary = {
        "tasks": len(results),
        "solo_any": sum(1 for r in results if r.get("solo_any_pass")),
        "coop_any": sum(1 for r in results if r.get("coop_any_pass")),
        "total_cost": sum(r.get("total_cost", 0.0) or 0.0 for r in results),
    }
    suffix = f"_batch{batch}"
    (stage_dir / f"result{suffix}.json").write_text(
        json.dumps({"tasks": results, "summary": summary}, indent=2, default=str)
    )
    logger.info(
        "Validate done: %d tasks, solo_any=%d coop_any=%d cost=$%.2f",
        summary["tasks"], summary["solo_any"], summary["coop_any"],
        summary["total_cost"],
    )
    return {"tasks": results, "summary": summary}


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

STAGE_FUNCS: dict[str, Any] = {
    "collect": stage_collect,
    "filter": stage_filter,
    "seed": stage_seed,
    "generate": stage_generate,
    "combine": stage_combine,
    "validate": stage_validate,
}


def run_pipeline(
    config: dict,
    stages: list[str] | None = None,
    fresh: bool = False,
) -> Path:
    """Run the pipeline (or a subset of stages).

    Uses one stable run dir per repo (``logs/pipeline_runs/<repo_name>/``).
    Stages re-run are idempotent: collect skips if ``prs.jsonl`` exists,
    build_instances resumes from `seen`, seed skips tasks whose image is
    already built.  Pass ``fresh=True`` to wipe the dir and start over.

    Batch-retry loop
    ~~~~~~~~~~~~~~~~
    When the full pipeline is run (or stages including filter→generate) and
    the last loop stage produces no successful tasks, the orchestrator
    automatically advances to the next batch of ``config["batch_size"]``
    (default 200) candidate instances and re-runs the loop stages.  This
    repeats until success or all candidate instances are exhausted.  Each
    batch writes its own ``result_batch<N>.json`` so nothing is overwritten.

    Structure:
      - Stages before ``filter`` (i.e. ``collect``) run once.
      - ``filter``, ``seed``, ``generate``, ``combine``, ``validate`` loop
        with advancing batch offset.  If generate produces 0 tasks,
        combine/validate are skipped and the next batch starts immediately.
      - The loop exits when the last loop stage reports success (≥1 verified
        task for combine; ≥1 solo or coop pass for validate; ≥1 surviving
        task dir for generate-only runs).
      - Stages not in the retryable set run once after the loop.
    """
    stages = stages or STAGES
    repo_name = config["repo_name"]
    run_dir = _run_dir(repo_name)

    if fresh and run_dir.exists():
        logger.info("--fresh: removing existing %s", run_dir)
        shutil.rmtree(run_dir)

    run_dir.mkdir(parents=True, exist_ok=True)
    _save_config(run_dir, config)

    logger.info("Pipeline run dir: %s", run_dir)
    logger.info("Stages to run: %s", stages)

    # Split stages into three groups:
    #   pre_loop  — run once before the batch loop (e.g. collect)
    #   loop      — retried per batch (filter, seed, generate, combine, validate)
    #   post_loop — currently empty; reserved for future post-loop-only stages
    #
    # combine and validate are included in the loop so that a batch where tasks
    # survive generate but all fail combine/validate also triggers a retry.
    # The loop only exits when the last loop stage reports success.
    retry_stages = {"filter", "seed", "generate", "combine", "validate"}
    # Only stages that are actually requested AND retryable participate in the loop
    loop_stage_set = {s for s in stages if s in retry_stages}
    first_retry = next((i for i, s in enumerate(stages) if s in loop_stage_set), None)

    if first_retry is None:
        # No retryable stages — just run everything sequentially as before
        for stage_name in stages:
            logger.info("=" * 60)
            logger.info("Starting stage: %s", stage_name)
            logger.info("=" * 60)
            t0 = time.time()
            STAGE_FUNCS[stage_name](run_dir, config)
            logger.info("Stage %s completed in %.1fs", stage_name, time.time() - t0)
        logger.info("Pipeline complete. Run dir: %s", run_dir)
        return run_dir

    last_retry = max(i for i, s in enumerate(stages) if s in loop_stage_set)
    pre_loop_stages = stages[:first_retry]
    loop_stages = [s for s in stages[first_retry:last_retry + 1] if s in loop_stage_set]
    post_loop_stages = stages[last_retry + 1:]

    # Determine which stage's result governs the success check.
    # Prefer the latest of validate / combine / generate that is in loop_stages.
    if "validate" in loop_stages:
        success_stage = "validate"
    elif "combine" in loop_stages:
        success_stage = "combine"
    else:
        success_stage = "generate"

    # Run pre-loop stages once
    for stage_name in pre_loop_stages:
        logger.info("=" * 60)
        logger.info("Starting stage: %s", stage_name)
        logger.info("=" * 60)
        t0 = time.time()
        STAGE_FUNCS[stage_name](run_dir, config)
        logger.info("Stage %s completed in %.1fs", stage_name, time.time() - t0)

    # Batch-retry loop over filter → seed → generate [→ combine → validate]
    dataset_dir = Path(config.get("dataset_dir", DEFAULT_DATASET_DIR))
    repo_dir = dataset_dir / repo_name
    batch = 0

    while True:
        logger.info("--- Batch %d: running %s ---", batch, loop_stages)

        stage_result: dict = {}
        skip_to_next_batch = False
        for stage_name in loop_stages:
            logger.info("=" * 60)
            logger.info("Starting stage: %s (batch=%d)", stage_name, batch)
            logger.info("=" * 60)
            t0 = time.time()
            stage_result = STAGE_FUNCS[stage_name](run_dir, config, batch=batch)
            logger.info("Stage %s completed in %.1fs", stage_name, time.time() - t0)

            # After filter: check if the PR window is exhausted
            if stage_name == "filter":
                if stage_result.get("total_candidates", 0) == 0:
                    logger.info(
                        "Batch %d: PR window exhausted — "
                        "all PRs processed after %d batch(es). "
                        "No tasks could be generated.",
                        batch, batch,
                    )
                    logger.info("Pipeline complete. Run dir: %s", run_dir)
                    return run_dir

            # After generate: check whether any tasks survived pruning.
            # If none did, skip the remaining loop stages (combine/validate)
            # and advance to the next batch immediately.
            if stage_name == "generate":
                seed_result_json = json.loads(
                    (run_dir / "stage3_seed" / f"result_batch{batch}.json").read_text()
                )
                batch_task_ids = seed_result_json.get("validated_task_ids", [])
                surviving_on_disk = sum(
                    1 for tid in batch_task_ids
                    if (repo_dir / f"task{tid}").is_dir()
                )
                if surviving_on_disk == 0:
                    logger.info(
                        "Batch %d: 0 tasks survived generate pruning — "
                        "skipping combine/validate, advancing to next batch.",
                        batch,
                    )
                    skip_to_next_batch = True
                    break

        if skip_to_next_batch:
            batch += 1
            batch_size = config.get("batch_size", 200)
            logger.info(
                "Retrying with next batch (rows %d–%d).",
                batch * batch_size, (batch + 1) * batch_size - 1,
            )
            continue

        # Check success based on the last loop stage
        if success_stage == "validate":
            summary = stage_result.get("summary", {})
            succeeded = (summary.get("solo_any", 0) + summary.get("coop_any", 0)) > 0
        elif success_stage == "combine":
            summary = stage_result.get("summary", {})
            succeeded = summary.get("verified", 0) > 0
        else:  # generate
            seed_result_json = json.loads(
                (run_dir / "stage3_seed" / f"result_batch{batch}.json").read_text()
            )
            batch_task_ids = seed_result_json.get("validated_task_ids", [])
            succeeded = any(
                (repo_dir / f"task{tid}").is_dir() for tid in batch_task_ids
            )

        if succeeded:
            logger.info(
                "Batch %d: success from stage '%s' — exiting retry loop.",
                batch, success_stage,
            )
            break

        batch += 1
        batch_size = config.get("batch_size", 200)
        logger.info(
            "Batch %d produced no successful tasks (stage '%s'). "
            "Retrying with next batch (rows %d–%d).",
            batch - 1, success_stage,
            batch * batch_size, (batch + 1) * batch_size - 1,
        )

    # Run post-loop stages once (combine, validate)
    for stage_name in post_loop_stages:
        logger.info("=" * 60)
        logger.info("Starting stage: %s", stage_name)
        logger.info("=" * 60)
        t0 = time.time()
        STAGE_FUNCS[stage_name](run_dir, config)
        logger.info("Stage %s completed in %.1fs", stage_name, time.time() - t0)

    logger.info("Pipeline complete. Run dir: %s", run_dir)
    return run_dir


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="End-to-end CooperBench data generation pipeline.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--repo", required=True,
                        help="GitHub owner/repo (e.g. pallets/flask)")
    parser.add_argument("--repo-name",
                        help="Dataset dir name; default derived from --repo "
                             "(e.g. pallets/flask -> flask_task)")
    parser.add_argument("--repo-url",
                        help="Git clone URL; default derived from --repo "
                             "(https://github.com/<repo>.git)")

    parser.add_argument("--stage", choices=STAGES,
                        help="Run only this stage (default: all stages). "
                             "Earlier stages' artifacts are read from the "
                             "same run dir.")
    parser.add_argument("--fresh", action="store_true",
                        help="Wipe the run dir and start over from scratch.")

    parser.add_argument("--max-pulls", type=int, default=2000)
    parser.add_argument("--model", default="gemini/gemini-3-flash-preview")
    parser.add_argument("--strong-model", default="gemini/gemini-3-pro-preview",
                        help="Stronger model used to retry combine when verify "
                             "fails on a model-fixable reason "
                             "(combined_test_failure or "
                             "combined_regressed_parametrization). "
                             "Pre-v1.3 defaulted to the same as --model, "
                             "leaving the retry path dormant. "
                             "Pass an empty string to disable retry entirely.")
    parser.add_argument("--no-full-suite-check", action="store_true",
                        help="Skip the post-combine full-suite backward-compat "
                             "check. By default, after combined.patch passes "
                             "per-feature verification, the pipeline runs the "
                             "unfiltered test command twice (baseline + with "
                             "combined.patch) and demotes the task if any "
                             "previously-passing test now fails. Disable for "
                             "repos with very slow test suites.")
    parser.add_argument("--baseline-trials", type=int, default=3,
                        help="pass@N trials per setting in stage validate.")
    parser.add_argument("--baseline-timeout", type=int, default=1800,
                        help="Per-trial timeout (seconds) in stage validate.")
    parser.add_argument("--baseline-concurrency", type=int, default=6,
                        help="Parallel cooperbench runs per task in stage validate.")
    parser.add_argument("--skip-validate", action="store_true",
                        help="Skip Docker validation of seeded tasks")
    parser.add_argument("--skip-baseline", action="store_true",
                        help="Skip stage 6 (baseline pass@N solo+coop trials). "
                             "Use this when you don't have a deployed baseline "
                             "endpoint or just want to stop after combine.")
    parser.add_argument("--clear-dataset", action="store_true",
                        help="Clear existing dataset dir before seeding")
    parser.add_argument("--max-tasks", type=int, default=0,
                        help="Stop seeding after this many validated tasks (0=unlimited)")

    parser.add_argument("--target-features", type=int, default=8)
    parser.add_argument("--max-features", type=int, default=12)
    parser.add_argument("--max-cost", type=float, default=3.0)
    parser.add_argument("--max-failures", type=int, default=3)
    parser.add_argument("--concurrency", type=int, default=4,
                        help="Number of tasks to run in parallel in stage 4 "
                             "(generate) and stage 5 (combine).  Bounded above "
                             "by --max-tasks; extra workers idle.")
    parser.add_argument("--timeout", type=int, default=600)

    # SWE-smith integration (always on — the pipeline only supports
    # SWE-smith-backed images)
    parser.add_argument("--swesmith-image",
                        help="Override the auto-resolved SWE-smith source image.")
    parser.add_argument("--install-cmd",
                        help="Per-task install command run once in stage 3.  "
                             "Default is derived from the repo's SWE-smith profile.")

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
    for name in ("cooperdata.generation",):
        logging.getLogger(name).setLevel(level)
    if args.verbose:
        for name in ("cooperdata.generation.expand.agent",
                     "cooperdata.generation.resolve.agent",
                     "cooperdata.generation.decompose.agent",
                     "agent", "minisweagent"):
            logging.getLogger(name).setLevel(level)
    for name in ("LiteLLM", "litellm", "urllib3", "docker", "httpcore",
                 "httpx", "openai", "google", "grpc"):
        logging.getLogger(name).setLevel(logging.WARNING)

    # Resolve per-repo defaults (repo_name, repo_url, runner_type, install_cmd,
    # swesmith_image) from the SWE-smith profile.  Explicit flags still win.
    from cooperdata.utils import resolve_repo_config
    rc = resolve_repo_config(
        args.repo,
        repo_name=args.repo_name,
        repo_url=args.repo_url,
        install_cmd=args.install_cmd,
        swesmith_image=args.swesmith_image,
    )
    logger.info(
        "Resolved: %s -> repo_name=%s, runner=%s, swesmith=%s, install_cmd=%r",
        args.repo, rc.repo_name, rc.runner_type,
        rc.swesmith_image or "(none)", rc.install_cmd,
    )

    config = {
        "repo": rc.repo,
        "repo_name": rc.repo_name,
        "repo_url": rc.repo_url,
        "install_cmd": rc.install_cmd,
        "swesmith_image": rc.swesmith_image,
        "runner_type": rc.runner_type,
        "max_pulls": args.max_pulls,
        "model": args.model,
        "strong_model": args.strong_model,
        "baseline_trials": args.baseline_trials,
        "baseline_timeout": args.baseline_timeout,
        "baseline_concurrency": args.baseline_concurrency,
        "skip_validate": args.skip_validate,
        "max_tasks": args.max_tasks,
        "clear_dataset": args.clear_dataset,
        "target_features": args.target_features,
        "max_features": args.max_features,
        "max_cost": args.max_cost,
        "max_failures": args.max_failures,
        "concurrency": args.concurrency,
        "timeout": args.timeout,
        "check_full_suite": not args.no_full_suite_check,
    }

    if args.stage:
        stages = [args.stage]
    else:
        stages = list(STAGES)
        if args.skip_baseline:
            stages = [s for s in stages if s != "validate"]

    run_dir = run_pipeline(config, stages=stages, fresh=args.fresh)

    # Print final summary
    print(f"\nRun directory: {run_dir}")
    for i, stage_name in enumerate(STAGES):
        stage_dir = run_dir / f"stage{i + 1}_{stage_name}"
        # Batch-aware stages write result_batchN.json; others write result.json
        batch_results = sorted(
            stage_dir.glob("result_batch*.json"),
            key=lambda p: int(p.stem.split("batch")[-1]),
        )
        result_path = batch_results[-1] if batch_results else stage_dir / "result.json"
        if result_path.exists():
            result = json.loads(result_path.read_text())
            print(f"  Stage {i + 1} ({stage_name}): {json.dumps({k: v for k, v in result.items() if k != 'tasks'}, default=str)}")


if __name__ == "__main__":
    main()
