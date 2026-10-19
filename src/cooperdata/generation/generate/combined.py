"""Combined-patch stage — produce one patch that implements every feature.

Runs after the controller finishes generating the feature set.  Flow:

1. Pre-seed every feature/test patch into /patches/ in the task's image.
2. Run ``mini-swe-agent`` to apply all feature patches, resolve conflicts,
   and write ``/patches/combined.patch`` once it has verified (inside its
   own sandbox) that every feature's tests pass.
3. Extract ``/patches/combined.patch``.
4. **External verification**: in a fresh container, apply the extracted
   patch + each feature's ``tests.patch`` and run the tests via the
   language-aware verbose runner.  Every feature's expected tests must
   pass.  Only then is the patch saved as ``combined.patch``.

If external verification fails, the candidate patch is saved as
``combined.candidate.patch`` for audit and the task is left without a
validated joint solution.
"""
from __future__ import annotations

import base64
import json
import logging
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from cooperdata.eval.container import copy_file_from_container
from cooperdata.utils import get_image_name

logger = logging.getLogger(__name__)


@dataclass
class CombinedResult:
    """Outcome of combined-patch generation + verification."""

    task: str
    verified: bool = False
    bytes: int = 0
    agent_cost: float = 0.0
    failure_reason: str | None = None
    failing_features: list[int] | None = None
    # v1.5: combine-agent hacks found by validate/patch_lint.find_test_gaming
    gaming_hits: list[dict] | None = None
    # v1.5: agent-declared "CONTRADICTION: featureA vs featureB" line, if any
    declared_contradiction: str | None = None


def _load_feature_patches(task_dir: Path) -> list[tuple[int, str, str]]:
    out: list[tuple[int, str, str]] = []
    for fdir in sorted(p for p in task_dir.iterdir()
                       if p.is_dir() and p.name.startswith("feature")):
        fp = fdir / "feature.patch"
        tp = fdir / "tests.patch"
        if not (fp.exists() and tp.exists()):
            continue
        try:
            fid = int(fdir.name.removeprefix("feature"))
        except ValueError:
            continue
        out.append((fid, fp.read_text(), tp.read_text()))
    return out


def _build_prompt(patches: list[tuple[int, str, str]]) -> str:
    feature_patches_block = "\n".join(
        f"# Feature {fid}\n```diff\n{fp[:3000]}\n```" for fid, fp, _ in patches
    )
    apply_lines = "\n".join(
        f"     git apply /patches/feature{fid}_feature.patch"
        for fid, _, _ in patches
    )
    runner_lines = "\n".join(
        f"     bash /usr/local/bin/runner.sh feature{fid}_tests.patch combined.patch"
        for fid, _, _ in patches
    )
    files_lines = "\n".join(
        f"  /patches/feature{fid}_feature.patch  /patches/feature{fid}_tests.patch"
        for fid, _, _ in patches
    )
    return f"""\
You are resolving merge conflicts between {len(patches)} features applied simultaneously.

Your goal: produce a single combined feature patch (code changes only, no test
changes) such that when applied alongside each feature's test patch, ALL tests
from ALL features pass.

## Feature patches to merge

{feature_patches_block}

## Pre-seeded files (already at /patches/)

{files_lines}

## Steps

1. Apply every feature patch to /workspace/repo, resolving conflicts by hand
   so the merged code implements every feature correctly:
{apply_lines}

2. Save the combined feature-only diff:
     git diff HEAD > /patches/combined.patch

3. Verify EVERY feature's tests pass against that combined patch:
{runner_lines}
   Every command must exit 0.

4. Once every test passes, print the exact marker on its own line:
     echo "COMBINED_DONE"

Do NOT stop until every runner.sh call has exited 0 and you have printed COMBINED_DONE.

## Backward compatibility (verified post-submit by the host)

After applying combined.patch, the FULL existing test suite must still
pass — not just each feature's expected_tests. If a feature introduces a
new mode (config flag, strict variant, deprecation), the DEFAULT
behaviour in combined.patch MUST preserve pre-feature outcomes:

  - new config knobs default to the old behaviour (e.g. strict=False)
  - existing tests do not need to opt in to the new code path
  - paired test parametrizations (e.g. typing.X / typing_extensions.X)
    are both fixed if either is fixed

The pipeline runs the full test suite on the unmodified base then again
with combined.patch applied; any test that passed before but fails now
demotes the task. There is no point printing COMBINED_DONE unless this
holds.

## Forbidden outcomes

If your /patches/combined.patch ends up byte-equal to any single feature's
patch, the task is degenerate (one feature subsumes the others). Do NOT
submit. Exit without printing COMBINED_DONE -- the pipeline will drop the
task on the next external check.

## Do NOT game the tests

combined.patch must be an honest implementation a maintainer would merge.
If two features' tests demand DIFFERENT values for the same thing (e.g.
feature A's test asserts a code is "F543" and feature B's asserts the same
code is "F545"), the features contradict each other -- no honest merge can
satisfy both. In that case do NOT print COMBINED_DONE; instead print, on
its own line:
     echo "CONTRADICTION: feature<A> vs feature<B>: <one-line reason>"
and stop.

Never make tests pass by:
  - overriding __eq__ / __ne__ / __hash__, `impl PartialEq`, `Equal()`,
    valueOf / Symbol.toPrimitive so one value compares equal to several
    different literals
  - subclassing str / int / dict / datetime / other builtins to fake a
    value (e.g. `class MagicString(str): def __eq__(...)`)
  - monkeypatching, mocking, or special-casing test inputs / test module
    names inside source code
The host scans combined.patch for these constructs (any not already present
in an individual feature.patch) and rejects the patch.
"""


def generate_combined_patch(
    task_dir: Path,
    repo_name: str,
    task_id: int,
    *,
    model_name: str = "gemini/gemini-3-flash-preview",
    cost_limit: float = 1.00,
    step_limit: int = 80,
    timeout: int = 600,
    traj_dir: Path | None = None,
    check_full_suite: bool = True,
) -> CombinedResult:
    """Produce combined.patch for one task, with external verification.

    Writes into *task_dir*:
      * ``combined.patch`` — the validated joint patch (only on success).
      * ``combined.candidate.patch`` — the agent's unverified output (only on failure).
      * ``combined_verification.json`` — per-feature test results.
    """
    from minisweagent.agents.default import DefaultAgent
    from minisweagent.environments.docker import DockerEnvironment
    from minisweagent.models.litellm_model import LitellmModel

    result = CombinedResult(task=f"{repo_name}/task{task_id}")

    patches = _load_feature_patches(task_dir)
    if len(patches) < 2:
        result.failure_reason = "too_few_features"
        logger.warning("%s: only %d feature(s), skipping combined stage",
                       result.task, len(patches))
        return result

    image = get_image_name(repo_name, task_id)

    # If a candidate patch already exists (e.g. from a previous run that
    # crashed during verification), skip the agent and re-verify it.
    existing_combined = task_dir / "combined.patch"
    if existing_combined.exists() and existing_combined.stat().st_size > 0:
        logger.info("%s: combined.patch already exists — re-verifying …", result.task)
        combined_content: str | None = existing_combined.read_text()
    else:
        combined_content = None

    if combined_content is None:
        logger.info("%s: generating combined.patch (%d features) …",
                    result.task, len(patches))

    # --- Agent run: produce candidate patch (skip if already have content) ------
    env = None
    if combined_content is None:
        try:
            env = DockerEnvironment(
                image=image,
                cwd="/workspace/repo",
                run_args=["--rm", "--entrypoint", ""],
                forward_env=["GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"],
            )
            for fid, fp, tp in patches:
                for name, content in [(f"feature{fid}_feature.patch", fp),
                                       (f"feature{fid}_tests.patch", tp)]:
                    encoded = base64.b64encode(content.encode()).decode()
                    env.execute({
                        "command": f"mkdir -p /patches && "
                                   f"echo '{encoded}' | base64 -d > /patches/{name}",
                    })

            agent = DefaultAgent(
                LitellmModel(model_name=model_name),
                env,
                step_limit=step_limit,
                cost_limit=cost_limit,
                system_template="You are a helpful assistant.",
                instance_template="{{task}}",
            )
            agent.run(task=_build_prompt(patches))
            result.agent_cost = getattr(agent, "cost", 0.0)
            result.declared_contradiction = _find_declared_contradiction(
                getattr(agent, "messages", []) or []
            )

            traj_out = traj_dir or task_dir
            traj_out.mkdir(parents=True, exist_ok=True)
            agent.save(traj_out / "trajectory.json", {"meta": {"model": model_name, "task": result.task}})

            if env.container_id:
                combined_content = copy_file_from_container(
                    env.container_id, "/patches/combined.patch",
                )
        except Exception:
            logger.exception("%s: agent run failed", result.task)
            result.failure_reason = "agent_exception"
        finally:
            if env is not None:
                try:
                    env.cleanup()
                except Exception:
                    pass

    if result.declared_contradiction and not result.failure_reason:
        # The agent judged the features un-mergeable; trust it over any
        # half-finished diff it may have written in step 2.
        result.failure_reason = "combined_declared_contradiction"
        result.failing_features = _fids_in(result.declared_contradiction)
        if combined_content and combined_content.strip():
            (task_dir / "combined.candidate.patch").write_text(combined_content)
        logger.warning("%s: combine agent declared %s",
                       result.task, result.declared_contradiction)
        return result

    if not combined_content or not combined_content.strip():
        result.failure_reason = result.failure_reason or "empty_patch"
        logger.warning("%s: agent produced no patch", result.task)
        return result

    result.bytes = len(combined_content)

    # --- Test-gaming scan (v1.5, pre-verify, deterministic) ---------------
    # An equality override / builtin subclass that no individual feature
    # introduced is how the combine agent "satisfies" contradictory test
    # suites (check B: flake8 1985 MagicString, arrow 1184 SpecialMay,
    # sqlfluff 7793 DbtMockString).  Reject without spending a verify run.
    from cooperdata.generation.validate.patch_lint import find_test_gaming
    hits = find_test_gaming(combined_content, [fp for _, fp, _ in patches])
    if hits:
        result.gaming_hits = [h.to_dict() for h in hits]
        result.failure_reason = "combined_test_gaming"
        result.failing_features = _features_touching(
            patches, {h["file"] for h in result.gaming_hits},
        )
        (task_dir / "combined.candidate.patch").write_text(combined_content)
        (task_dir / "test_gaming_reject.json").write_text(json.dumps({
            "reason": "combined_test_gaming",
            "hits": result.gaming_hits,
            "features_touching_hit_files": result.failing_features,
        }, indent=2))
        existing = task_dir / "combined.patch"
        if existing.exists():
            existing.unlink()
        logger.warning("%s: combined.patch REJECTED — test gaming: %s",
                       result.task, [(h["kind"], h["line"][:60]) for h in result.gaming_hits])
        return result

    # Decide provisionally so we can place the file where full verify_task
    # expects it; if verification fails we rename to combined.candidate.patch.
    combined_path = task_dir / "combined.patch"
    combined_path.write_text(combined_content)

    # --- External verification -------------------------------------------
    # Run the full task-level verification: noop/oracle per feature,
    # 3-way merge per pair, combined-patch check.  Writes verification.json
    # next to the task.  Reviewers read this from the PR body.
    logger.info("%s: running full task verification …", result.task)
    from cooperdata.eval.verify import verify_task as _verify_task

    report = _verify_task(
        task_dir, test_timeout=timeout, check_full_suite=check_full_suite,
    )

    combined_ok = (report.get("combined") or {}).get("verified", False)
    all_features_ok = report.get("summary", {}).get("all_features_valid", False)
    any_pair_conflict = report.get("summary", {}).get("any_pair_conflict", False)
    combined_collection_error = report.get("summary", {}).get(
        "combined_collection_error", False
    )
    combined_regressed_parametrization = report.get("summary", {}).get(
        "combined_regressed_parametrization", False
    )
    combined_breaks_base_suite = report.get("summary", {}).get(
        "combined_breaks_base_suite", False
    )
    features_breaking_p2p = report.get("summary", {}).get(
        "features_breaking_pass_to_pass", []
    ) or []

    # --- Subset / equivalence reject (post-verify) -----------------------
    # Even when verification passes, the task is degenerate if combined.patch
    # equals any single feature's patch (one feature subsumed the others) or
    # any feature.patch is a strict subset of another feature.patch.
    subset_reason: str | None = None
    subset_detail: dict | None = None
    if combined_ok and all_features_ok and any_pair_conflict:
        from cooperdata.generation.validate.subset import (
            combined_equals_feature,
            find_subset_pairs,
        )
        feature_patches = [(fid, fp) for fid, fp, _ in patches]
        eq_fid = combined_equals_feature(combined_content, feature_patches)
        if eq_fid is not None:
            subset_reason = "combined_equals_feature"
            subset_detail = {"matched_feature_id": eq_fid}
        else:
            sub_pairs = find_subset_pairs(feature_patches)
            if sub_pairs:
                subset_reason = "feature_subset_of_feature"
                subset_detail = {"subset_pairs": sub_pairs}

    # v1.5: combined_breaks_base_suite now gates (pre-v1.5 it only labelled
    # failures, so a combined.patch that regressed the base suite but
    # passed every feature's own tests was promoted).
    if (combined_ok and all_features_ok and any_pair_conflict
            and not combined_breaks_base_suite and subset_reason is None):
        result.verified = True
        logger.info("%s: task fully VERIFIED", result.task)
    else:
        # Demote combined.patch -> combined.candidate.patch; do not leave a
        # half-verified patch claiming success.
        combined_path.rename(task_dir / "combined.candidate.patch")
        failing = sorted(
            fid for fid, r in (
                (report.get("combined") or {}).get("per_feature") or {}
            ).items()
            if not r.get("passed")
        )
        if subset_reason is not None:
            result.failure_reason = subset_reason
            (task_dir / "subset_reject.json").write_text(
                json.dumps({"reason": subset_reason, **(subset_detail or {})},
                           indent=2)
            )
            logger.warning(
                "%s: task REJECTED post-verify: %s (%s)",
                result.task, subset_reason, subset_detail,
            )
        else:
            # Failure-reason ladder. Distinguish "tests didn't load" (import /
            # compile error in combined.patch), "combined dropped half a
            # parametrization", "combined broke the base test suite", and
            # "tests ran and failed" so reviewers can triage without opening
            # verification.json — see v1.3 typeguard cons #4 + #5 + #6.
            #
            # Note: combined_breaks_base_suite can fire EVEN WHEN combined_ok
            # is True (per-feature expected_tests passed), because a feature
            # that ships a non-default mode can regress unrelated tests
            # outside any feature's expected_tests filter.
            if features_breaking_p2p:
                # Broken gold, not a combine problem: a feature.patch on its
                # own regresses previously-passing tests (v1.5).
                result.failure_reason = "feature_breaks_pass_to_pass"
            elif not combined_ok and combined_collection_error:
                result.failure_reason = "combined_collection_error"
            elif not combined_ok and combined_regressed_parametrization:
                result.failure_reason = "combined_regressed_parametrization"
            elif not combined_ok:
                result.failure_reason = "combined_test_failure"
            elif combined_breaks_base_suite:
                result.failure_reason = "combined_breaks_base_suite"
            elif not all_features_ok:
                result.failure_reason = "some_feature_invalid"
            else:
                result.failure_reason = "no_pair_conflicts"
            logger.warning(
                "%s: task verification FAILED (reason=%s, combined=%s, features=%s, any_pair_conflict=%s)",
                result.task, result.failure_reason,
                combined_ok, all_features_ok, any_pair_conflict,
            )
        result.failing_features = (
            sorted(features_breaking_p2p)
            if result.failure_reason == "feature_breaks_pass_to_pass" else failing
        )

    return result


# ---------------------------------------------------------------------------
# v1.5: contradiction handling — drop the offending feature
# ---------------------------------------------------------------------------

_CONTRADICTION_RE = re.compile(r"CONTRADICTION:\s*(.+)")


def _find_declared_contradiction(messages: list) -> str | None:
    """Last ``CONTRADICTION: ...`` line the combine agent printed, if any."""
    found = None
    for m in messages:
        content = m.get("content") if isinstance(m, dict) else None
        if not isinstance(content, str):
            continue
        for line in content.splitlines():
            mm = _CONTRADICTION_RE.search(line)
            if mm and "feature<A>" not in line:
                found = mm.group(0).strip()[:300]
    return found


def _fids_in(text: str) -> list[int]:
    return sorted({int(x) for x in re.findall(r"feature\s*(\d+)", text)})


def _features_touching(patches: list[tuple[int, str, str]], files: set[str]) -> list[int]:
    from cooperdata.generation.generate.controller import _files_from_patch
    return sorted(fid for fid, fp, _ in patches if set(_files_from_patch(fp)) & files)


# Failure reasons that mean "no honest merged tree satisfies every feature's
# tests" (or a feature is broken on its own) — retrying the combine agent
# can't fix these; dropping a feature can.
CONTRADICTION_REASONS = {
    "combined_test_gaming",
    "combined_declared_contradiction",
    "feature_breaks_pass_to_pass",
    "combined_test_failure_after_strong_retry",
    "combined_regressed_parametrization_after_strong_retry",
}


def choose_feature_to_drop(
    failure_reason: str | None,
    failing_features: list[int] | None,
    all_feature_ids: list[int],
) -> int | None:
    """Pick the feature to drop after a contradiction-class failure.

    Heuristic: among the implicated features (or all, if none implicated),
    drop the highest id that isn't the seed feature1.  Later features were
    generated *against* earlier ones (expand is told to conflict with
    them), so the newest implicated feature is the one that introduced the
    contradiction; feature1 is the real merged PR and is kept unless it is
    the only candidate.  Returns None for non-contradiction failures or
    when dropping would leave < 2 features.
    """
    if failure_reason not in CONTRADICTION_REASONS:
        return None
    if len(all_feature_ids) <= 2:
        return None
    implicated = [f for f in (failing_features or []) if f in all_feature_ids]
    pool = implicated or list(all_feature_ids)
    non_seed = [f for f in pool if f != 1]
    return max(non_seed or pool)


def drop_feature(task_dir: Path, feature_id: int, dest_root: Path, reason: dict) -> Path:
    """Move ``task_dir/feature<N>`` out of the task (into *dest_root*) and
    clear stale combine artefacts so the next combine starts fresh."""
    src = task_dir / f"feature{feature_id}"
    dest = dest_root / task_dir.name / f"feature{feature_id}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(src), str(dest))
    (dest / "drop_reason.json").write_text(json.dumps(reason, indent=2, default=str))
    for name in ("combined.patch", "combined.candidate.patch",
                 "combined.candidate.first_attempt.patch", "test_gaming_reject.json",
                 "subset_reject.json", "verification.json"):
        p = task_dir / name
        if p.exists():
            p.unlink()
    return dest


__all__ = [
    "CONTRADICTION_REASONS",
    "CombinedResult",
    "choose_feature_to_drop",
    "drop_feature",
    "generate_combined_patch",
]
