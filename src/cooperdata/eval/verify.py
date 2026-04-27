"""Task-level verification library.

Three independent checks, each callable on its own or together by
:func:`verify_task`:

  * :func:`verify_noop_oracle` — for one feature, confirm the tests.patch
    tests *fail* without the feature (noop) and *pass* with it (oracle).
  * :func:`verify_3way_merge`  — for a pair of features, run a real
    three-way ``git merge`` and report whether conflict markers appear.
  * :func:`verify_combined`    — for a candidate ``combined.patch``, apply
    it and confirm every feature's tests.patch still passes.

Each check runs in a fresh ``--rm`` container started from the per-task
Docker image.  The image already has the repo checked out at the PR's
base commit; we overwrite ``/usr/local/bin/runner.sh`` with the current
verbose runner (so older images with outdated runners still work) and
apply patches at verification time.

All checks return plain dicts suitable for JSON serialization.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable
from pathlib import Path

from cooperdata.eval.container import (
    exec_in_container,
    start_container,
    stop_container,
    write_file_to_container,
)
from cooperdata.eval.runners import install_runner_bundle
from cooperdata.eval.test_parsers import check_tests, extract_expected_tests, load_expected_tests
from cooperdata.utils import get_image_name, runner_type_for_repo, test_cmd_for_repo

logger = logging.getLogger(__name__)


def _refresh_runner(cid: str, repo_name: str) -> None:
    """Overwrite the baked runner + env + test_cmd in a live container with
    the current versions (useful when verifying tasks whose base image was
    built before a runner update)."""
    install_runner_bundle(
        cid,
        runner_type_for_repo(repo_name=repo_name),
        test_cmd_for_repo(repo_name=repo_name),
    )


# ---------------------------------------------------------------------------
# Feature-level checks
# ---------------------------------------------------------------------------

def verify_noop_oracle(
    repo_name: str,
    task_id: int,
    feature_id: int,
    feature_patch: str,
    tests_patch: str,
    *,
    image: str | None = None,
    test_timeout: int = 300,
    expected_tests: list[str] | None = None,
) -> dict:
    """Run NOOP then ORACLE for a single feature.

    NOOP:   apply only tests.patch → tests should FAIL (feature is missing).
            If the patch adds no new tests, we treat "nothing to fail" as
            vacuously valid.
    ORACLE: apply feature.patch then tests.patch → every added test should
            PASS and the process should exit 0.

    *expected_tests* is the authoritative list of tests to grade.  When
    None, falls back to regex extraction (legacy behaviour).  Callers that
    have a feature directory on disk should use
    :func:`cooperdata.eval.test_parsers.load_expected_tests` to prefer the
    agent's ``expected_tests.txt`` declaration.

    Returns a dict with keys: ``feature_id``, ``expected_tests``, ``noop``,
    ``oracle``, and a boolean ``verdict``.
    """
    image = image or get_image_name(repo_name, task_id)
    expected = expected_tests if expected_tests is not None else extract_expected_tests(tests_patch)

    def _run_once(feature_patch_opt: str | None) -> dict:
        cid = start_container(image)
        if not cid:
            return {"error": "container start failed"}
        try:
            _refresh_runner(cid, repo_name)
            write_file_to_container(cid, "/patches/tests.patch", tests_patch)
            if feature_patch_opt is not None:
                write_file_to_container(cid, "/patches/feature.patch", feature_patch_opt)
                cmd = "bash /usr/local/bin/runner.sh tests.patch feature.patch"
            else:
                cmd = "bash /usr/local/bin/runner.sh tests.patch"
            r = exec_in_container(cid, cmd, timeout=test_timeout)
            output = r.stdout + r.stderr
            return {
                "exit_code": r.returncode,
                "parsed": check_tests(repo_name, output, expected),
                "output_tail": output[-2000:],
            }
        finally:
            stop_container(cid)

    noop = _run_once(feature_patch_opt=None)
    oracle = _run_once(feature_patch_opt=feature_patch)

    # Noop is valid if the expected tests did NOT all pass.  If no tests
    # were expected (e.g. a pure-revert feature), accept the noop as valid.
    if not expected:
        noop["noop_is_valid"] = True
    else:
        noop["noop_is_valid"] = not noop.get("parsed", {}).get("all_expected_passed", False)

    # Oracle is valid only if expected tests passed AND exit 0.  Again, if
    # no expected tests, exit 0 alone is sufficient.
    if not expected:
        oracle["oracle_is_valid"] = oracle.get("exit_code") == 0
    else:
        oracle["oracle_is_valid"] = (
            oracle.get("parsed", {}).get("all_expected_passed", False)
            and oracle.get("exit_code") == 0
        )

    return {
        "feature_id": feature_id,
        "expected_tests": expected,
        "noop": noop,
        "oracle": oracle,
        "verdict": bool(noop.get("noop_is_valid") and oracle.get("oracle_is_valid")),
    }


# ---------------------------------------------------------------------------
# Pairwise 3-way merge
# ---------------------------------------------------------------------------

_MERGE_SCRIPT = r"""
set -e
cd /workspace/repo
git reset --hard HEAD >/dev/null 2>&1 || true
git clean -fdx >/dev/null 2>&1 || true
BASE=$(git rev-parse HEAD)
echo "BASE_SHA=$BASE"

git config user.email "verify@cooperdata.local" >/dev/null 2>&1
git config user.name  "verify" >/dev/null 2>&1

# Branch A: feature 1
git checkout --quiet -b __f1 2>&1
if ! git apply --ignore-whitespace --ignore-space-change /patches/f1.patch 2>&1; then
    echo "APPLY_F1_FAILED"; exit 2
fi
git add -A && git commit -qm "f1" --allow-empty

# Branch B: feature 2 (from base)
git checkout --quiet $BASE
git checkout --quiet -b __f2 2>&1
if ! git apply --ignore-whitespace --ignore-space-change /patches/f2.patch 2>&1; then
    echo "APPLY_F2_FAILED"; exit 3
fi
git add -A && git commit -qm "f2" --allow-empty

# 3-way merge A into B
if git merge --no-commit --no-ff __f1 >/tmp/merge.out 2>&1; then
    echo "MERGE_CLEAN"
    git merge --abort 2>/dev/null || true
else
    echo "MERGE_CONFLICT"
    CONFLICTED=$(git diff --name-only --diff-filter=U 2>/dev/null)
    for f in $CONFLICTED; do
        echo "--- CONFLICT_FILE: $f ---"
        cat "$f" | grep -B2 -A50 "^<<<<<<<" | head -120 || true
        echo "--- END_FILE ---"
    done
    git merge --abort 2>/dev/null || true
fi
"""


def verify_3way_merge(
    repo_name: str,
    task_id: int,
    f1_id: int,
    f1_patch: str,
    f2_id: int,
    f2_patch: str,
    *,
    image: str | None = None,
    timeout: int = 120,
) -> dict:
    """Actually run a three-way ``git merge`` between two feature patches.

    Returns a dict with ``has_conflict`` (bool), ``conflicted_files`` (list),
    and ``output_tail`` (tail of the shell script's output for audit).
    """
    image = image or get_image_name(repo_name, task_id)
    cid = start_container(image)
    if not cid:
        return {"pair": [f1_id, f2_id], "error": "container start failed"}
    try:
        write_file_to_container(cid, "/patches/f1.patch", f1_patch)
        write_file_to_container(cid, "/patches/f2.patch", f2_patch)
        r = exec_in_container(cid, _MERGE_SCRIPT, timeout=timeout)
        output = r.stdout + r.stderr

        if "APPLY_F1_FAILED" in output:
            return {"pair": [f1_id, f2_id], "apply_failed": "f1",
                    "output_tail": output[-2000:]}
        if "APPLY_F2_FAILED" in output:
            return {"pair": [f1_id, f2_id], "apply_failed": "f2",
                    "output_tail": output[-2000:]}

        has_conflict = "MERGE_CONFLICT" in output
        conflicted_files: list[str] = []
        for line in output.split("\n"):
            if line.startswith("--- CONFLICT_FILE: "):
                conflicted_files.append(
                    line.removeprefix("--- CONFLICT_FILE: ").removesuffix(" ---")
                )
        return {
            "pair": [f1_id, f2_id],
            "has_conflict": has_conflict,
            "conflicted_files": conflicted_files,
            "output_tail": output[-3000:],
        }
    finally:
        stop_container(cid)


# ---------------------------------------------------------------------------
# Combined-patch verification
# ---------------------------------------------------------------------------

def verify_combined(
    repo_name: str,
    task_id: int,
    combined_patch: str,
    features: Iterable[tuple[int, str] | tuple[int, str, list[str]]],
    *,
    image: str | None = None,
    test_timeout: int = 600,
) -> dict:
    """Apply ``combined.patch`` and run every feature's tests against it.

    *features* is an iterable of ``(feature_id, tests_patch)`` or
    ``(feature_id, tests_patch, expected_tests)`` tuples.  When the third
    element is provided it is the authoritative test list (preferred);
    otherwise we fall back to regex extraction from tests_patch.

    Returns ``{verified: bool, per_feature: {fid: {...}}}``.  The combined
    patch passes only if every feature's expected tests pass AND each run
    exits 0.  Each feature's tests are run in the same container; the
    runner resets git state via its EXIT trap so runs are isolated.
    """
    image = image or get_image_name(repo_name, task_id)
    # Normalise to (fid, tp, expected) — expected may be None for fallback.
    features_norm: list[tuple[int, str, list[str] | None]] = []
    for item in features:
        if len(item) == 3:
            features_norm.append((item[0], item[1], item[2]))
        else:
            features_norm.append((item[0], item[1], None))

    cid = start_container(image)
    if not cid:
        return {"error": "container start failed", "verified": False}
    try:
        _refresh_runner(cid, repo_name)
        write_file_to_container(cid, "/patches/combined.patch", combined_patch)
        for fid, tp, _ in features_norm:
            write_file_to_container(cid, f"/patches/feature{fid}_tests.patch", tp)

        per_feature: dict[int, dict] = {}
        all_passed = True
        for fid, tp, declared in features_norm:
            expected = declared if declared is not None else extract_expected_tests(tp)
            r = exec_in_container(
                cid,
                f"bash /usr/local/bin/runner.sh feature{fid}_tests.patch combined.patch",
                timeout=test_timeout,
            )
            output = r.stdout + r.stderr
            parsed = check_tests(repo_name, output, expected)

            if expected:
                passed = parsed["all_expected_passed"] and r.returncode == 0
            else:
                # No tests added → as long as it exits 0 we consider it OK
                passed = r.returncode == 0

            per_feature[fid] = {
                "passed": passed,
                "exit_code": r.returncode,
                "expected": expected,
                "parsed": parsed,
                "output_tail": output[-1500:],
            }
            if not passed:
                all_passed = False

        return {"verified": all_passed, "per_feature": per_feature}
    finally:
        stop_container(cid)


# ---------------------------------------------------------------------------
# Full task verification
# ---------------------------------------------------------------------------

def _load_features(task_dir: Path) -> list[tuple[int, str, str, list[str]]]:
    """Return ``(feature_id, feature_patch, tests_patch, expected_tests)`` tuples.

    ``expected_tests`` prefers ``feature_dir/expected_tests.txt`` (written
    by the agent at submission time), falling back to regex-extraction
    from tests.patch for seed PRs.
    """
    out: list[tuple[int, str, str, list[str]]] = []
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
        tp_text = tp.read_text()
        out.append((fid, fp.read_text(), tp_text, load_expected_tests(fdir, tp_text)))
    return out


def verify_task(task_dir: Path, *, test_timeout: int = 300) -> dict:
    """Run noop+oracle per feature, 3-way merge per pair, and combined patch.

    Writes a per-task ``verification.json`` to *task_dir* and returns the
    same report as a dict.
    """
    import json
    import time

    repo_name = task_dir.parent.name
    try:
        task_id = int(task_dir.name.removeprefix("task"))
    except ValueError:
        return {"task": str(task_dir), "error": "bad task id"}

    features = _load_features(task_dir)
    if not features:
        return {"task": str(task_dir), "error": "no features found"}

    image = get_image_name(repo_name, task_id)
    report: dict = {
        "task": f"{repo_name}/{task_dir.name}",
        "image": image,
        "n_features": len(features),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "features": [],
        "pairs": [],
        "combined": None,
    }

    logger.info("[%s] noop+oracle for %d features …", report["task"], len(features))
    for fid, fp, tp, expected in features:
        logger.info("[%s] feature %d …", report["task"], fid)
        report["features"].append(
            verify_noop_oracle(repo_name, task_id, fid, fp, tp,
                               image=image, test_timeout=test_timeout,
                               expected_tests=expected)
        )

    n_pairs = len(features) * (len(features) - 1) // 2
    logger.info("[%s] 3-way merge for %d pairs …", report["task"], n_pairs)
    for i, (f1_id, f1_p, _, _) in enumerate(features):
        for f2_id, f2_p, _, _ in features[i + 1:]:
            logger.info("[%s] pair %d vs %d …", report["task"], f1_id, f2_id)
            report["pairs"].append(
                verify_3way_merge(repo_name, task_id, f1_id, f1_p, f2_id, f2_p,
                                  image=image)
            )

    combined_path = task_dir / "combined.patch"
    if combined_path.exists() and combined_path.stat().st_size > 0:
        logger.info("[%s] combined.patch …", report["task"])
        report["combined"] = verify_combined(
            repo_name, task_id, combined_path.read_text(),
            [(fid, tp, expected) for fid, _, tp, expected in features],
            image=image, test_timeout=test_timeout,
        )
    else:
        report["combined"] = {"skipped": "combined.patch not present"}

    # Summary
    features_valid = sum(1 for f in report["features"] if f.get("verdict"))
    pairs_with_conflict = sum(1 for p in report["pairs"] if p.get("has_conflict"))
    combined_ok = (report["combined"] or {}).get("verified", False)
    report["summary"] = {
        "features_valid": features_valid,
        "features_total": len(report["features"]),
        "pairs_with_conflict": pairs_with_conflict,
        "pairs_total": len(report["pairs"]),
        "combined_verified": combined_ok,
        "all_features_valid": features_valid == len(report["features"]),
        # Reported for visibility; gates downstream use any_pair_conflict.
        "all_pairs_conflict": pairs_with_conflict == len(report["pairs"]),
        "any_pair_conflict": pairs_with_conflict >= 1,
    }
    report["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    (task_dir / "verification.json").write_text(
        json.dumps(report, indent=2, default=str)
    )
    logger.info(
        "[%s] DONE: features=%d/%d, pairs=%d/%d conflict, combined=%s",
        report["task"], features_valid, len(report["features"]),
        pairs_with_conflict, len(report["pairs"]), combined_ok,
    )
    return report


__all__ = [
    "verify_noop_oracle",
    "verify_3way_merge",
    "verify_combined",
    "verify_task",
]
