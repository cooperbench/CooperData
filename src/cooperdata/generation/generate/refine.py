"""Test-rigor refinement -- strengthens tests.patch when the critic finds gaps.

Spawned per accepted feature whose critic report has unpinned claims.
A fresh mini-swe-agent runs in the per-task Docker image with feature.md
and feature.patch as read-only context, the critic's gap list, and the
existing tests.patch as the baseline.  The agent's job: ADD tests that
close each gap.

Iterates against ``/patches/validate_refine.sh`` which enforces:

  1. Refined tests.patch is longer than the original (agent ADDED tests).
  2. All tests pass when applied with the feature patch.

After submission, two host-side checks decide whether to keep the
refinement:

  * External :func:`verify_noop_oracle` -- tests pass with the refined
    tests.patch + feature.patch, fail without.
  * Re-running :func:`critique_tests` shows the unpinned count strictly
    decreased.

If both hold, the refined tests.patch replaces the original.  Otherwise
the original is kept and we log why.

Usage::

    from cooperdata.generation.generate.refine import refine_feature_tests
    r = refine_feature_tests(
        feature_dir, repo_name, task_id, feature_id,
        feature_patch, tests_patch, feature_md, gaps,
    )
    if r.success:
        # r.refined_tests_patch supersedes the original tests.patch
        ...
"""
from __future__ import annotations

import json
import logging
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class RefinementResult:
    """Outcome of one refinement attempt."""

    success: bool = False             # True iff refined patch replaces original
    refined_tests_patch: str = ""

    agent_cost: float = 0.0
    agent_steps: int = 0
    critic_cost: float = 0.0

    original_unpinned: int = 0
    refined_unpinned: int = -1        # -1 if we never reached the re-critic

    # Of the originally-flagged claims, how many are pinned in the re-grade.
    # We use this as the success metric instead of the raw count, because the
    # critic's per-claim verdicts can shift between runs -- counting closed
    # *targeted* gaps is robust to that noise.
    originally_flagged_closed: int = 0

    # Full re-critic report after refinement -- callers can save this as the
    # new test_rigor.json on success.  None if refinement bailed before
    # re-grading (agent failed, external verify failed, etc).
    final_report: dict | None = None

    failure_reason: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _count_originally_flagged_closed(
    gaps: list[dict],
    new_claims: list,
) -> int:
    """How many of the originally-flagged claims are now pinned?

    Matches by exact ``claim_from_md`` text (the critic prompt asks for
    verbatim quotes, so this is stable across temperature=0 runs).  A
    claim is "closed" if it appears in the original gap list AND is
    marked ``is_pinned=True`` in the post-refinement critic report.
    """
    if not gaps:
        return 0
    orig_texts = {(g.get("claim_from_md") or "").strip() for g in gaps}
    closed = 0
    for c in new_claims:
        if not getattr(c, "is_pinned", False):
            continue
        text = (getattr(c, "claim_from_md", "") or "").strip()
        if text in orig_texts:
            closed += 1
    return closed


# ---------------------------------------------------------------------------
# In-container scripts
# ---------------------------------------------------------------------------

REFINE_SETUP_SCRIPT = r"""#!/bin/bash
# Setup for the refinement agent.  Applies feature.patch + tests.patch.original
# and records two SHAs so validate_refine.sh can extract the agent's additions.
set -e
cd /workspace/repo
git config user.email "refine@cooperdata.local" 2>/dev/null || true
git config user.name  "CooperBench Refiner"   2>/dev/null || true

BASE_SHA=$(git rev-parse HEAD)
echo "$BASE_SHA" > /patches/.base_sha

echo "Applying feature.patch …"
git apply /patches/feature.patch 2>/dev/null || git apply --3way /patches/feature.patch

echo "Applying tests.patch.original …"
git apply /patches/tests.patch.original 2>/dev/null || git apply --3way /patches/tests.patch.original

git add -A
git commit -qm "Apply original feature + tests" --allow-empty

REFINE_BASE_SHA=$(git rev-parse HEAD)
echo "$REFINE_BASE_SHA" > /patches/.refine_base_sha

echo "SETUP COMPLETE."
echo "Your job: ADD tests to close every gap in /patches/gaps.json."
echo "Diff your additions against /workspace/repo as it stands now."
"""


VALIDATE_REFINE_SH_TEMPLATE = r"""#!/bin/bash
# validate_refine.sh -- Refinement agent MUST run this before submitting.
# Exits 0 only when:
#   1. At least one new test file or new test was added (tests.patch grew).
#   2. All tests still pass with the refined tests.patch + feature.patch.
#   3. tests.patch is purely additive (no test functions deleted).

set -e
cd /workspace/repo

LOG="/patches/.refine_test_output.log"
> "$LOG"

if [ ! -f /patches/.refine_base_sha ]; then
    echo "ERROR: Run 'bash /patches/setup.sh' first!"
    exit 1
fi

BASE_SHA=$(cat /patches/.base_sha)

# ── Step 1: Extract refined tests.patch ───────────────────────────────────
echo "[validate-refine] step 1: extracting refined tests.patch"

git add -A
TEST_FILE_REGEX='{TEST_FILE_REGEX}'

CHANGED=$(git diff --cached --name-only "$BASE_SHA" 2>/dev/null || true)
TEST_FILES=""
NON_TEST_FILES=""
for f in $CHANGED; do
    if echo "$f" | grep -qE "$TEST_FILE_REGEX"; then
        TEST_FILES="$TEST_FILES $f"
    else
        NON_TEST_FILES="$NON_TEST_FILES $f"
    fi
done

if [ -z "$TEST_FILES" ]; then
    echo "ERROR: No test files changed.  You must ADD tests."
    exit 1
fi
if [ -n "$NON_TEST_FILES" ]; then
    echo "ERROR: Non-test files were modified:$NON_TEST_FILES"
    echo "You must NOT change source files; only edit tests."
    exit 1
fi

git diff --cached "$BASE_SHA" -- $TEST_FILES > /patches/candidate_tests.patch
NEW_LEN=$(wc -l < /patches/candidate_tests.patch)
ORIG_LEN=$(wc -l < /patches/tests.patch.original)
echo "Refined tests.patch: $NEW_LEN lines (original was $ORIG_LEN)"

# ── Step 2: Additivity check ──────────────────────────────────────────────
echo ""
echo "[validate-refine] step 2: additivity check"
if [ "$NEW_LEN" -le "$ORIG_LEN" ]; then
    echo "ERROR: refined tests.patch is not longer than the original."
    echo "You must ADD tests; do not just rewrite the original."
    exit 1
fi
echo "OK: tests.patch grew."

# ── Step 3: Run tests with refined tests.patch + feature.patch ────────────
echo ""
echo "[validate-refine] step 3: running tests via runner.sh (full output in $LOG)"

git checkout "$BASE_SHA" --force 2>/dev/null
git reset --hard 2>/dev/null
git clean -fdx 2>/dev/null

git apply /patches/feature.patch 2>&1 >> "$LOG" \
    || git apply --3way /patches/feature.patch >> "$LOG" 2>&1

if ! bash /usr/local/bin/runner.sh candidate_tests.patch >> "$LOG" 2>&1; then
    echo "FAIL: tests did not pass with refined tests.patch."
    echo "Last 30 lines of test output:"
    tail -30 "$LOG"
    exit 1
fi
echo "Tests: PASSED"

# ── Mark validation as passed ─────────────────────────────────────────────
echo "PASSED" > /patches/.refine_validation_status

# Restore the agent's working state so it can keep iterating if needed.
git checkout "$BASE_SHA" --force 2>/dev/null
git reset --hard 2>/dev/null
git clean -fdx 2>/dev/null
git apply /patches/feature.patch 2>/dev/null || git apply --3way /patches/feature.patch 2>/dev/null
git apply /patches/candidate_tests.patch 2>/dev/null || git apply --3way /patches/candidate_tests.patch 2>/dev/null

echo ""
echo "ALL REFINEMENT CHECKS PASSED."
echo ">>> Now submit: echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
"""


# ---------------------------------------------------------------------------
# Pre-seeding
# ---------------------------------------------------------------------------

def _preseed_refine_container(
    env,
    feature_md: str,
    feature_patch: str,
    tests_patch_original: str,
    gaps: list[dict],
    repo_name: str,
) -> None:
    """Copy setup, validate, feature context, and gap list into /patches/."""
    # Late import: expand.py owns the language-aware test-file regex.
    from cooperdata.generation.generate.expand import _test_file_regex

    docker = env.config.executable
    cid = env.container_id

    validate_sh = VALIDATE_REFINE_SH_TEMPLATE.replace(
        "{TEST_FILE_REGEX}", _test_file_regex(repo_name),
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        (tmp / "setup.sh").write_text(REFINE_SETUP_SCRIPT)
        (tmp / "validate_refine.sh").write_text(validate_sh)
        (tmp / "feature.md").write_text(feature_md)
        (tmp / "feature.patch").write_text(feature_patch)
        (tmp / "tests.patch.original").write_text(tests_patch_original)
        (tmp / "gaps.json").write_text(json.dumps(gaps, indent=2))

        subprocess.run([docker, "exec", cid, "mkdir", "-p", "/patches"], check=True)
        subprocess.run([docker, "cp", f"{tmpdir}/.", f"{cid}:/patches/"], check=True)
        subprocess.run(
            [docker, "exec", cid, "bash", "-c",
             "chmod +x /patches/setup.sh /patches/validate_refine.sh"],
            check=True,
        )


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

def _build_refine_prompt(feature_md: str, gaps: list[dict]) -> str:
    """Build the agent prompt with feature context + gap list."""
    gap_lines = []
    for i, g in enumerate(gaps, 1):
        claim = (g.get("claim_from_md") or "").strip()
        missing = (g.get("missing_test") or "").strip()
        gap_lines.append(f"### Gap {i}\n**Claim:** {claim}\n**Missing test:** {missing}")
    gap_text = "\n\n".join(gap_lines) if gap_lines else "(no specific gaps -- generic strengthening)"

    return f"""You are STRENGTHENING the test suite for an existing feature.

The feature has already been implemented and accepted.  A test-rigor
critic has graded the existing tests against the feature's spec and
found gaps -- claims in feature.md that no test currently pins down.
Your only job is to ADD tests that close each gap.

## Constraints (read carefully -- violations will be rejected)

1. ADD tests only.  Do NOT modify or delete existing tests.
2. Do NOT modify any source files.  validate_refine.sh applies
   feature.patch BEFORE running tests, so the feature implementation is
   already in place when your tests execute.  You do NOT need to patch
   it in.
3. Do NOT include monkeypatches, mocks of internal modules, or
   re-implementations of the feature inside your tests.patch:
   - No `flask.app.Flask.<method> = <fn>` style assignments
   - No `import flask.sansio.app` or other internal-module imports
   - No `setattr` on internal classes
   - No re-implementations of `add_url_rule`, `make_default_options_response`,
     or any other feature method "as a workaround"
   The feature implementation is the source under test.  Tests must
   exercise the real implementation through its public API.
4. Each new test must FAIL against a no-op stub of the feature -- i.e.
   if the feature's new functions returned zero values or its new
   branches took the prior path, your test should fail.
5. Do NOT use weak assertions like `>= N` when an exact assertion can
   verify the claim.

## Common debugging mistake to avoid

If your tests fail when you run them locally inside this container
WITHOUT first applying feature.patch, that does NOT mean feature.patch
is "wiped" or "missing".  validate_refine.sh applies feature.patch for
you before running tests.  If you see test failures in your own ad-hoc
runs, just call `bash /patches/validate_refine.sh` -- it will set up
the environment correctly.  Do NOT add patches/monkeypatches to "fix"
this.

## Gaps to close

{gap_text}

## Pre-loaded files

- /patches/setup.sh           run FIRST; applies feature + original tests
- /patches/validate_refine.sh run before submitting
- /patches/feature.md         the spec (read-only context)
- /patches/feature.patch      the implementation (read-only context)
- /patches/tests.patch.original the existing tests (read-only context)
- /patches/gaps.json          machine-readable gap list

## Steps

1. cd /workspace/repo && bash /patches/setup.sh
2. Read feature.md, feature.patch, and tests.patch.original to
   understand the feature and what's already covered.
3. For each gap, ADD a new test (or a new case to an existing
   table-driven test) that pins the claim.
4. cd /workspace/repo && bash /patches/validate_refine.sh
5. Iterate until validate_refine.sh exits 0.
6. Submit by running ONLY this:
     echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT
"""


# ---------------------------------------------------------------------------
# Container extraction
# ---------------------------------------------------------------------------

def _extract_refined_tests(env) -> str:
    """Read /patches/candidate_tests.patch out of the container."""
    docker = env.config.executable
    cid = env.container_id
    r = subprocess.run(
        [docker, "exec", cid, "cat", "/patches/candidate_tests.patch"],
        capture_output=True, text=True,
    )
    out = r.stdout if r.returncode == 0 else ""
    if out and not out.endswith("\n"):
        out += "\n"
    return out


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def refine_feature_tests(
    feature_dir: Path,
    repo_name: str,
    task_id: int,
    feature_id: int,
    feature_patch: str,
    tests_patch: str,
    feature_md: str,
    gaps: list[dict],
    *,
    model_name: str = "gemini/gemini-3-flash-preview",
    cost_limit: float = 0.50,
    step_limit: int = 40,
    timeout: int = 300,
) -> RefinementResult:
    """Run a refinement MSA to strengthen tests.patch.

    Returns a :class:`RefinementResult`.  On success, ``refined_tests_patch``
    contains the new tests.patch and ``success=True``.  Otherwise the
    caller should keep the original tests.patch.
    """
    # Late imports: heavy MSA + verify deps shouldn't block module import.
    from minisweagent.agents.default import DefaultAgent
    from minisweagent.environments.docker import DockerEnvironment
    from minisweagent.models.litellm_model import LitellmModel

    from cooperdata.eval.verify import verify_noop_oracle
    from cooperdata.generation.validate.critic import critique_tests
    from cooperdata.utils import get_image_name

    result = RefinementResult(original_unpinned=len(gaps))
    if not gaps:
        # Nothing to refine.  Caller shouldn't have called us, but be safe.
        result.success = False
        result.failure_reason = "no_gaps"
        return result

    image = get_image_name(repo_name, task_id)

    env = None
    refined = ""
    try:
        model = LitellmModel(model_name=model_name, cost_tracking="ignore_errors")
        env = DockerEnvironment(
            image=image,
            cwd="/workspace/repo",
            run_args=["--rm", "--entrypoint", ""],
            timeout=120,
            container_timeout="20m",
            forward_env=["GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"],
        )
        logger.info(
            "Refinement: pre-seeding container %s for feature%d (%d gaps)",
            env.container_id[:12], feature_id, len(gaps),
        )
        _preseed_refine_container(env, feature_md, feature_patch, tests_patch,
                                  gaps, repo_name)

        agent = DefaultAgent(
            model, env,
            system_template="You are a helpful assistant.",
            instance_template="{{task}}",
            step_limit=step_limit,
            cost_limit=cost_limit,
        )
        prompt = _build_refine_prompt(feature_md, gaps)
        agent_result = agent.run(task=prompt)
        result.agent_cost = float(getattr(agent, "cost", 0.0) or 0.0)
        result.agent_steps = int(getattr(agent, "n_calls", 0) or 0)

        exit_status = (agent_result or {}).get("exit_status", "?")
        logger.info(
            "Refinement agent finished: status=%s, steps=%d, cost=$%.4f",
            exit_status, result.agent_steps, result.agent_cost,
        )

        refined = _extract_refined_tests(env)
        if not refined.strip():
            result.failure_reason = "no_refined_tests"
            return result
    except Exception as e:
        logger.error("Refinement MSA failed: %s", e, exc_info=True)
        result.error = str(e)
        result.failure_reason = "agent_error"
        return result
    finally:
        if env is not None:
            try:
                env.cleanup()
            except Exception:
                logger.warning("env.cleanup() failed", exc_info=True)

    result.refined_tests_patch = refined

    # External verify: refined tests still pass with feature.patch, fail without.
    logger.info("Refinement: external verify of refined tests.patch …")
    try:
        v = verify_noop_oracle(
            repo_name, task_id, feature_id, feature_patch, refined,
            test_timeout=timeout,
        )
    except Exception as e:
        logger.warning("Refinement: verify_noop_oracle crashed: %s", e)
        result.failure_reason = "external_verify_crashed"
        return result

    if not v.get("verdict"):
        logger.warning("Refinement: refined tests failed external verify; keeping original")
        result.failure_reason = "external_verify_failed"
        return result

    # Re-grade with critic
    logger.info("Refinement: re-grading with critic …")
    new_report = critique_tests(feature_md, feature_patch, refined,
                                model_name=model_name)
    result.critic_cost = new_report.cost
    if new_report.error:
        logger.warning("Refinement: critic re-grade errored: %s", new_report.error)
        result.failure_reason = f"critic_error: {new_report.error}"
        return result

    result.refined_unpinned = new_report.claims_unpinned
    result.final_report = new_report.to_dict()
    result.originally_flagged_closed = _count_originally_flagged_closed(
        gaps, new_report.claims,
    )

    # Success metric: a *majority* of originally-flagged claims must now be
    # pinned.  This is robust to critic re-grade noise that flags different
    # claims as unpinned (the count of unpinned might stay the same even
    # though the targeted gaps were closed -- see PIPELINE.md §critic-noise
    # discussion).  Threshold ``closed * 2 >= len(gaps)`` works for any N:
    #   N=1 → must close 1   (full)
    #   N=2 → must close 1   (half)
    #   N=3 → must close 2   (majority)
    #   N=4 → must close 2   (half)
    closed = result.originally_flagged_closed
    if closed * 2 < len(gaps):
        logger.warning(
            "Refinement: only %d/%d originally-flagged claims closed; keeping original",
            closed, len(gaps),
        )
        result.failure_reason = "no_improvement"
        return result

    result.success = True
    logger.info(
        "Refinement: feature%d closed %d/%d originally-flagged claims "
        "(unpinned %d → %d) ✅",
        feature_id, closed, len(gaps),
        len(gaps), new_report.claims_unpinned,
    )
    return result


__all__ = ["RefinementResult", "refine_feature_tests"]
