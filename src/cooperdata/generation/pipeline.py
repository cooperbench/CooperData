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
import shutil
import time
from pathlib import Path

import litellm
from dotenv import load_dotenv

from cooperdata.utils import DEFAULT_DATASET_DIR

load_dotenv()

litellm.num_retries = 5

logger = logging.getLogger(__name__)

STAGES = ["collect", "filter", "rank", "seed", "generate", "combine", "validate"]

# Maps each stage name to its on-disk directory. Stage 2.5 (rank) sits
# between filter and seed without renumbering existing stages.
STAGE_DIRS = {
    "collect": "stage1_collect",
    "filter": "stage2_filter",
    "rank": "stage2_5_rank",
    "seed": "stage3_seed",
    "generate": "stage4_generate",
    "combine": "stage5_combine",
    "validate": "stage6_validate",
}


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
    """Collect PRs from GitHub and build instances."""
    from cooperdata.generation.ingest.collect import build_instances, collect_prs

    stage_dir = run_dir / "stage1_collect"
    stage_dir.mkdir(parents=True, exist_ok=True)

    repo = config["repo"]
    max_pulls = config.get("max_pulls", 200)
    sleep_interval = config.get("sleep_interval", 0)
    max_workers = config.get("collect_max_workers", 24)

    logger.info("=== Stage 1: COLLECT PRs from %s (max=%d, workers=%d) ===",
                repo, max_pulls, max_workers)

    prs_path = collect_prs(repo, stage_dir, max_pulls=max_pulls)
    prs_copy = stage_dir / "prs.jsonl"
    if prs_path != prs_copy and prs_path.exists():
        shutil.copy2(prs_path, prs_copy)

    repo_slug = repo.replace("/", "-")
    insts_path = stage_dir / f"{repo_slug}-insts.jsonl"

    # Early-stop modes. Prefer target_candidates (interleaved filter check)
    # so we stop as soon as enough candidates have accumulated; fall back
    # to max_instances scaled from max_tasks for backwards-compat runs.
    target_candidates = config.get("target_candidates", 0) or 0
    max_tasks = config.get("max_tasks", 0)
    max_instances = (max_tasks * 20) if max_tasks and not target_candidates else 0
    filter_kwargs = {
        "min_test_lines": config.get("min_test_lines", 5),
        "max_patch_lines": config.get("max_patch_lines", 500),
        "max_patch_files": config.get("max_patch_files", 10),
    }
    build_instances(
        prs_path, insts_path,
        sleep_interval=sleep_interval,
        max_instances=max_instances,
        max_workers=max_workers,
        target_candidates=target_candidates,
        candidate_filter_kwargs=filter_kwargs,
    )

    n_prs = sum(1 for _ in open(prs_path)) if prs_path.exists() else 0
    n_insts = sum(1 for _ in open(insts_path)) if insts_path.exists() else 0

    result = {
        "prs_path": str(prs_path),
        "instances_path": str(insts_path),
        "total_prs": n_prs,
        "total_instances": n_insts,
    }
    (stage_dir / "result.json").write_text(json.dumps(result, indent=2))
    logger.info("Collect done: %d PRs → %d instances", n_prs, n_insts)
    return result


# ---------------------------------------------------------------------------
# Stage 2: Filter
# ---------------------------------------------------------------------------

def stage_filter(run_dir: Path, config: dict) -> dict:
    """Filter instances for seed quality."""
    from cooperdata.generation.ingest.collect import filter_instances

    stage_dir = run_dir / "stage2_filter"
    stage_dir.mkdir(parents=True, exist_ok=True)

    collect_dir = run_dir / "stage1_collect"
    repo_slug = config["repo"].replace("/", "-")
    insts_path = collect_dir / f"{repo_slug}-insts.jsonl"
    if not insts_path.exists():
        insts_files = list(collect_dir.glob("*-insts.jsonl"))
        if insts_files:
            insts_path = insts_files[0]
        else:
            raise FileNotFoundError(f"No instances JSONL in {collect_dir}")

    logger.info("=== Stage 2: FILTER instances from %s ===", insts_path)

    candidates = filter_instances(
        insts_path,
        min_test_lines=config.get("min_test_lines", 5),
        max_patch_lines=config.get("max_patch_lines", 500),
        max_patch_files=config.get("max_patch_files", 10),
    )

    # Save candidates
    cand_path = stage_dir / "candidates.jsonl"
    with open(cand_path, "w") as f:
        for c in candidates:
            f.write(json.dumps(c, default=str) + "\n")

    # If we have image constraints, note which task IDs have images
    available_images = config.get("available_images", [])
    if available_images:
        matched = [c for c in candidates
                   if c.get("pull_number") in available_images]
        unmatched = [c for c in candidates
                     if c.get("pull_number") not in available_images]
        matched_path = stage_dir / "candidates_with_images.jsonl"
        with open(matched_path, "w") as f:
            for c in matched:
                f.write(json.dumps(c, default=str) + "\n")
        logger.info(
            "Filter: %d candidates total, %d have Docker images, %d do not",
            len(candidates), len(matched), len(unmatched),
        )
    else:
        matched = candidates

    result = {
        "instances_path": str(insts_path),
        "total_candidates": len(candidates),
        "candidates_with_images": len(matched),
        "candidate_pull_numbers": [c.get("pull_number") for c in candidates],
        "matched_pull_numbers": [c.get("pull_number") for c in matched],
    }
    (stage_dir / "result.json").write_text(json.dumps(result, indent=2))
    logger.info("Filter done: %d candidates (%d with images)",
                len(candidates), len(matched))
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


def stage_seed(run_dir: Path, config: dict) -> dict:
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

    # Prefer ranked.jsonl from stage 2.5 when it exists. Falls back to
    # the raw filter output (backwards-compatible: old run dirs / users
    # who skip rank still work).
    rank_dir = run_dir / "stage2_5_rank"
    ranked_path = rank_dir / "ranked.jsonl"
    cand_path = filter_dir / "candidates.jsonl"

    if ranked_path.exists():
        candidates = []
        for line in ranked_path.read_text().splitlines():
            if line.strip():
                obj = json.loads(line)
                candidates.append(obj)
        seed_cap = config.get("seed_top_n", 0) or 0
        if seed_cap:
            candidates = candidates[:seed_cap]
        logger.info(
            "Stage 3 reading ranked candidates: %d (seed_top_n=%s)",
            len(candidates), seed_cap or "all",
        )
    elif cand_path.exists():
        candidates = []
        with open(cand_path) as f:
            for line in f:
                line = line.strip()
                if line:
                    candidates.append(json.loads(line))
        logger.info("Stage 3 reading unranked candidates: %d", len(candidates))
    else:
        raise FileNotFoundError(
            f"No ranked.jsonl in {rank_dir} and no candidates.jsonl in {filter_dir}"
        )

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
    (stage_dir / "result.json").write_text(json.dumps(result, indent=2, default=str))
    logger.info("Onboard done: %d validated, %d failed out of %d processed",
                len(validated), len(failed), len(results))
    return result


# ---------------------------------------------------------------------------
# Stage 2.5: Rank (between filter and seed)
# ---------------------------------------------------------------------------

def stage_rank(run_dir: Path, config: dict) -> dict:
    """Rank filtered candidates by entanglement + LLM richness.

    Reads ``stage2_filter/candidates.jsonl`` and writes
    ``stage2_5_rank/ranked.jsonl`` sorted by combined score (desc).
    Stage 3 (seed) reads ranked.jsonl when present, falling back to
    candidates.jsonl when this stage was skipped.

    Config keys (all optional):
      - rank_budget_usd (float, default 50)
      - target_candidates (int, default 0=keep all)
      - rank_model (str, default config['model'] which defaults to flash)
      - skip_rank (bool, default False) — write candidates.jsonl through
        unchanged when True (useful for resuming without re-spending LLM)
    """
    from cooperdata.generation.ingest.rank import rank_candidates

    stage_dir = run_dir / "stage2_5_rank"
    stage_dir.mkdir(parents=True, exist_ok=True)

    filter_dir = run_dir / "stage2_filter"
    cand_path = filter_dir / "candidates.jsonl"
    if not cand_path.exists():
        raise FileNotFoundError(f"No candidates.jsonl in {filter_dir}")

    candidates = [
        json.loads(l) for l in cand_path.read_text().splitlines() if l.strip()
    ]
    seed_cap = config.get("seed_top_n", 0) or 0

    logger.info("=== Stage 2.5: RANK %d candidates "
                "(seed_top_n=%s) ===",
                len(candidates), seed_cap or "all")

    if config.get("skip_rank"):
        # Pass-through: write candidates as-is, no ranking
        out_path = stage_dir / "ranked.jsonl"
        with open(out_path, "w") as f:
            for i, c in enumerate(candidates):
                c2 = dict(c)
                c2["rank"] = {"rank_position": i, "skipped": True}
                f.write(json.dumps(c2, default=str) + "\n")
        result = {"total": len(candidates), "skipped": True}
        (stage_dir / "result.json").write_text(json.dumps(result, indent=2))
        return result

    ranked = rank_candidates(
        candidates,
        model=config.get("rank_model") or config.get("model", "gemini/gemini-3-flash-preview"),
        cache_path=stage_dir / "richness_cache.json",
        budget_usd=config.get("rank_budget_usd", 50.0),
    )

    # All of them get written to ranked.jsonl so future re-runs can re-cut
    # the seed_top_n without re-scoring.
    out_path = stage_dir / "ranked.jsonl"
    with open(out_path, "w") as f:
        for it in ranked:
            f.write(json.dumps(it, default=str) + "\n")

    top_n = ranked[:seed_cap] if seed_cap else ranked

    # Also write a human-readable summary
    summary_path = stage_dir / "ranked.summary.md"
    with open(summary_path, "w") as f:
        f.write(f"# Stage 2.5: ranked candidates\n\n")
        f.write(f"Total: {len(ranked)} candidates ranked\n")
        if seed_cap:
            f.write(f"Top-{seed_cap} retained for stage 3 (seed)\n\n")
        f.write("| Rank | PR | Score | Ent | Rich | Cat | NewAPI | Branches | RigTests | Refactor |\n")
        f.write("|---|---|---|---|---|---|---|---|---|---|\n")
        for it in top_n:
            r = it["rank"]
            rv = r["richness"]
            f.write(
                f"| {r['rank_position']} | "
                f"#{it.get('pull_number')} | "
                f"{r['combined_score']} | "
                f"{r['entanglement_fraction']:.2f} | "
                f"{rv['score']} | "
                f"{rv['category']} | "
                f"{'✓' if rv['introduces_new_public_surface'] else ''} | "
                f"{'✓' if rv['has_observable_branches'] else ''} | "
                f"{'✓' if rv['tests_appear_rigorous'] else ''} | "
                f"{'✓' if rv['is_behaviour_preserving_refactor'] else ''} |\n"
            )

    result = {
        "total_ranked": len(ranked),
        "seed_top_n": seed_cap,
        "retained": len(top_n),
        "top_pull_numbers": [it.get("pull_number") for it in top_n],
    }
    (stage_dir / "result.json").write_text(json.dumps(result, indent=2))
    logger.info("Rank done: %d ranked, retained top-%d for seed",
                len(ranked), len(top_n))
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
        return {"task_id": tid, "status": "missing"}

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


def stage_generate(run_dir: Path, config: dict) -> dict:
    """Run the controller agent on each validated task.

    Tasks are processed in parallel up to *concurrency* workers.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from cooperdata.generation.generate.controller import ControllerConfig

    stage_dir = run_dir / "stage4_generate"
    stage_dir.mkdir(parents=True, exist_ok=True)

    seed_dir = run_dir / "stage3_seed"
    seed_result_path = seed_dir / "result.json"
    if not seed_result_path.exists():
        raise FileNotFoundError(f"No seed result in {seed_dir}")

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
        check_pass_to_pass=config.get("check_full_suite", True),
    )

    results = []
    if concurrency <= 1:
        for i, tid in enumerate(task_ids):
            logger.info("--- Task %d/%d ---", i + 1, len(task_ids))
            entry = _run_single_task(tid, repo_name, dataset_dir, ctrl_config, stage_dir)
            results.append(entry)
    else:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {
                pool.submit(
                    _run_single_task, tid, repo_name, dataset_dir, ctrl_config, stage_dir,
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
    (stage_dir / "result.json").write_text(json.dumps(result, indent=2, default=str))
    logger.info(
        "Controller done: %d tasks, %d features, %d conflict pairs, $%.2f (%d pruned)",
        len(task_ids), total_features, total_conflict_pairs, total_cost, pruned,
    )
    return result


# ---------------------------------------------------------------------------
# Stage 5: Combine
# ---------------------------------------------------------------------------

def stage_combine(run_dir: Path, config: dict) -> dict:
    """Generate and externally verify combined.patch for each surviving task.

    Iterates every task directory under ``dataset/<repo_name>/`` that has
    at least two ``featureN/`` subdirectories (i.e. survived pruning), runs
    the combined-patch agent, and writes the verified patch to disk.
    """
    from cooperdata.generation.generate.combined import (
        CONTRADICTION_REASONS,
        choose_feature_to_drop,
        drop_feature,
        generate_combined_patch,
    )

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

    task_dirs = sorted(
        td for td in repo_dir.glob("task*")
        if td.is_dir()
        and sum(1 for p in td.iterdir() if p.is_dir() and p.name.startswith("feature")) >= 2
    )
    concurrency = config.get("concurrency", 1)
    logger.info(
        "=== Stage 5: COMBINE — combined.patch for %d tasks in %s "
        "(model=%s, concurrency=%d) ===",
        len(task_dirs), repo_name, model, concurrency,
    )

    max_feature_drops = config.get("max_feature_drops", 2)
    drop_root = stage_dir / "dropped_features"

    def _attempt(td: Path, task_id: int, traj_dir: Path):
        """One combine attempt: base model, then strong-model retry."""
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
        # typeguard cons #3.  v1.5: test gaming / a declared contradiction /
        # a feature breaking pass-to-pass are NOT retried either — they are
        # evidence the feature set itself is unsatisfiable (see below).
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
        return r

    def _run_one(td: Path) -> dict:
        try:
            task_id = int(td.name.removeprefix("task"))
        except ValueError:
            return {"task_id": -1, "verified": False,
                    "failure_reason": "bad_task_dir", "task_dir": str(td)}
        try:
            traj_root = stage_dir / f"task{task_id}" / "agent_artifacts"
            total_cost = 0.0
            dropped: list[dict] = []
            # v1.5: a combine failure that indicates the features contradict
            # each other (test gaming, declared contradiction, still failing
            # after the strong retry) or a feature that breaks pass-to-pass
            # drops the offending feature and re-combines the rest, instead
            # of discarding the whole task or shipping a hacked combined.patch.
            while True:
                traj_dir = traj_root if not dropped else traj_root / f"after_drop_{len(dropped)}"
                r = _attempt(td, task_id, traj_dir)
                total_cost += r.agent_cost
                if r.verified or len(dropped) >= max_feature_drops:
                    break
                fids = sorted(
                    int(p.name.removeprefix("feature")) for p in td.iterdir()
                    if p.is_dir() and p.name.startswith("feature")
                    and p.name.removeprefix("feature").isdigit()
                )
                base_reason = (r.failure_reason or "").removesuffix("_after_strong_retry")
                victim = choose_feature_to_drop(
                    r.failure_reason if r.failure_reason in CONTRADICTION_REASONS else base_reason,
                    r.failing_features, fids,
                )
                if victim is None:
                    break
                info = {
                    "feature_id": victim,
                    "failure_reason": r.failure_reason,
                    "failing_features": r.failing_features,
                    "gaming_hits": r.gaming_hits,
                    "declared_contradiction": r.declared_contradiction,
                }
                drop_feature(td, victim, drop_root, info)
                dropped.append(info)
                logger.warning(
                    "task%d: dropped feature%d (%s); re-combining %d remaining feature(s) …",
                    task_id, victim, r.failure_reason, len(fids) - 1,
                )
            entry = {
                "task_id": task_id,
                "verified": r.verified,
                "bytes": r.bytes,
                "agent_cost": total_cost,
                "failure_reason": r.failure_reason,
                "failing_features": r.failing_features,
                "gaming_hits": r.gaming_hits,
                "dropped_features": dropped,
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
    (stage_dir / "result.json").write_text(
        json.dumps({"tasks": results, "summary": summary}, indent=2, default=str)
    )
    logger.info("Combined done: %d/%d tasks verified", n_verified, len(task_dirs))
    return {"tasks": results, "summary": summary}


# ---------------------------------------------------------------------------
# Stage 6: Agent-run validation (pass@N solo + coop)
# ---------------------------------------------------------------------------

def stage_validate(run_dir: Path, config: dict) -> dict:
    """Run pass@N solo + coop against the baseline endpoint per viable task.

    Only tasks that passed the combine stage (have a verified ``combined.patch``
    and ``all_features_valid`` / ``any_pair_conflict`` in their
    ``verification.json``) are validated.  Writes ``baseline.json`` to each
    task dir and stashes every trial's trajectory in a single flat tree at
    ``logs/validate/<run_name>/`` for easy SFT-data extraction across runs.
    Writes this stage's own summary to ``run_dir/stage6_validate/result.json``.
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

    task_dirs = sorted(td for td in repo_dir.glob("task*") if td.is_dir() and _viable(td))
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
    (stage_dir / "result.json").write_text(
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

STAGE_FUNCS = {
    "collect": stage_collect,
    "filter": stage_filter,
    "rank": stage_rank,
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

    for stage_name in stages:
        logger.info("=" * 60)
        logger.info("Starting stage: %s", stage_name)
        logger.info("=" * 60)
        t0 = time.time()

        STAGE_FUNCS[stage_name](run_dir, config)

        elapsed = time.time() - t0
        logger.info("Stage %s completed in %.1fs", stage_name, elapsed)

    # Write a per-run funnel summary (per-stage attrition + failure classes)
    try:
        from cooperdata.generation.funnel import write_run_funnel
        f = write_run_funnel(run_dir)
        logger.info("Wrote funnel.md (promoted=%d, run=%s)",
                    f.promoted, run_dir.name)
    except Exception as e:
        logger.warning("Funnel summary failed: %s", e)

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

    parser.add_argument("--max-pulls", type=int, default=5000,
                        help="Max PRs to list from GitHub in stage 1. "
                             "Most healthy repos hit --target-candidates "
                             "well before this cap; raise it for huge "
                             "or low-yield repos that need a wider net.")
    parser.add_argument("--collect-max-workers", type=int, default=24,
                        help="Parallel workers used in stage 1 build_instances. "
                             "GitHub authenticated quota is 5000/hr; default 24 "
                             "is well under burst limits.")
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
                        help="Skip the full-suite backward-compat checks. By "
                             "default the pipeline runs the unfiltered test "
                             "command on the base (once per task, cached) and "
                             "again with each candidate feature (Stage 4 + "
                             "Stage 5 pass-to-pass on gold, v1.5) and with "
                             "combined.patch; any previously-passing test that "
                             "now fails (outside the feature's expected_tests) "
                             "rejects the feature / demotes the task. Disable "
                             "for repos with very slow test suites (the "
                             "touched-test-files pass-to-pass check still runs).")
    parser.add_argument("--max-feature-drops", type=int, default=2,
                        help="Stage 5 (v1.5): max features to drop per task when "
                             "combine shows the feature set is contradictory "
                             "(test gaming, declared contradiction, failure after "
                             "strong retry, feature breaks pass-to-pass). 0 = "
                             "never drop.")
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

    parser.add_argument("--target-candidates", type=int, default=500,
                        help="Stage 1 + 2.5 pool size: build_instances "
                             "early-stops once this many filter-passing "
                             "candidates have accumulated, and stage 2.5 "
                             "ranks all of them. Default 500 gives the "
                             "ranker a wide pool to discriminate over. "
                             "Pass 0 to disable the early-stop (process "
                             "every PR fetched).")
    parser.add_argument("--seed-top-n", type=int, default=100,
                        help="Stage 3 input cap: only the top N candidates "
                             "(by combined rank) get passed to seed. "
                             "Default 100 means: collect 500, rank them, "
                             "attempt to seed only the top 100 in order "
                             "until --max-tasks validate. Pass 0 to feed "
                             "every ranked candidate to seed.")
    parser.add_argument("--skip-rank", action="store_true",
                        help="Skip the stage 2.5 ranking pass. candidates.jsonl "
                             "is passed through to seed in arbitrary order "
                             "(pre-v1.4 behaviour). Use when stage 3+ infra is "
                             "the constraint, not seed selection.")
    parser.add_argument("--rank-budget", type=float, default=10.0,
                        help="Dollar cap on LLM richness calls in stage 2.5. "
                             "At gemini-3-flash-preview's ~$0.005/PR a 50-PR "
                             "repo costs ~$0.25; $10 buys ~2000 PR evaluations.")
    parser.add_argument("--rank-model", default=None,
                        help="Override the model used for stage 2.5 richness "
                             "scoring (default: same as --model).")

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
    parser.add_argument("--test-cmd",
                        default=None,
                        help="Override the test_cmd auto-resolved from the "
                             "SWE-smith profile. Use when the profile pin "
                             "predates a test-runner migration in the repo "
                             "and the actual PR window uses a different "
                             "runner (e.g. axios profile says "
                             "'npm run test:mocha' but vitest-era PR bases "
                             "need 'npm run test:vitest').")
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
        test_cmd=args.test_cmd,
    )
    logger.info(
        "Resolved: %s -> repo_name=%s, runner=%s, swesmith=%s, install_cmd=%r, test_cmd=%r%s",
        args.repo, rc.repo_name, rc.runner_type,
        rc.swesmith_image or "(none)", rc.install_cmd, rc.test_cmd,
        " (overridden)" if args.test_cmd else "",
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
        "max_feature_drops": args.max_feature_drops,
        "target_candidates": args.target_candidates,
        "seed_top_n": args.seed_top_n,
        "skip_rank": args.skip_rank,
        "rank_budget_usd": args.rank_budget,
        "rank_model": args.rank_model,
        "collect_max_workers": args.collect_max_workers,
    }

    if args.stage:
        stages = [args.stage]
    else:
        stages = list(STAGES)
        if args.skip_baseline:
            stages = [s for s in stages if s != "validate"]
        if args.skip_rank:
            stages = [s for s in stages if s != "rank"]

    run_dir = run_pipeline(config, stages=stages, fresh=args.fresh)

    # Print final summary using the per-stage directory map (handles
    # stage 2.5 rank, which doesn't fit the stage{N}_<name> pattern).
    print(f"\nRun directory: {run_dir}")
    for stage_name in STAGES:
        result_path = run_dir / STAGE_DIRS[stage_name] / "result.json"
        if result_path.exists():
            result = json.loads(result_path.read_text())
            print(f"  {stage_name}: "
                  f"{json.dumps({k: v for k, v in result.items() if k != 'tasks'}, default=str)}")


if __name__ == "__main__":
    main()
