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
import threading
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


# Runner-specific exit codes that mean "tests didn't load" (compile error,
# import error, etc.) as distinct from "tests ran and N failed". Used to
# split combined.patch failures into combined_collection_error vs
# combined_test_failure so reviewers can triage import errors directly
# from the failure_reason field instead of opening verification.json.
COLLECTION_ERROR_EXIT_CODES: dict[str, set[int]] = {
    "python": {2},        # pytest: usage / collection / interruption
    "rust":   {101},      # cargo: compile failure / panic at top-level
    "go":     {2},        # go test: build / vet failure
    # JS runners (jest/mocha) collapse most errors into exit=1, indistinguishable
    # from a normal test failure — leave unset, fall through to test_failure.
}


def _is_collection_error(exit_code: int | None, runner_type: str) -> bool:
    """True if *exit_code* is the runner's signal that tests didn't load."""
    return exit_code in COLLECTION_ERROR_EXIT_CODES.get(runner_type, set())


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
    runner_type = runner_type_for_repo(repo_name=repo_name)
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
        any_collection_error = False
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

            collection_error = (not passed) and _is_collection_error(
                r.returncode, runner_type
            )
            if collection_error:
                any_collection_error = True

            per_feature[fid] = {
                "passed": passed,
                "exit_code": r.returncode,
                "collection_error": collection_error,
                "expected": expected,
                "parsed": parsed,
                "output_tail": output[-1500:],
            }
            if not passed:
                all_passed = False

        return {
            "verified": all_passed,
            "per_feature": per_feature,
            "collection_error": any_collection_error,
            "runner_type": runner_type,
        }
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


def verify_full_suite(
    repo_name: str,
    task_id: int,
    *,
    combined_patch: str | None = None,
    patches: list[str] | None = None,
    image: str | None = None,
    test_timeout: int = 600,
) -> dict:
    """Run the unfiltered test command in a fresh container.

    When *combined_patch* is provided it's applied before the run; otherwise
    the run captures the baseline of the per-task base image (i.e. tests
    passing at the PR's parent commit, with no features applied).
    *patches* (v1.5) is an ordered list of further patches applied after
    *combined_patch* — e.g. ``[feature_patch, tests_patch]`` for the
    per-feature pass-to-pass check.

    Returns ``{exit_code, statuses, output_tail}`` where ``statuses`` maps
    test id → "PASSED"/"FAILED"/etc.  Used by ``verify_task`` to detect
    combine-induced regressions of previously-passing tests outside the
    per-feature ``expected_tests`` filter — see v1.3 typeguard cons #4.
    """
    image = image or get_image_name(repo_name, task_id)
    cid = start_container(image)
    if not cid:
        return {"error": "container start failed", "statuses": {}}
    try:
        _refresh_runner(cid, repo_name)
        to_apply: list[tuple[str, str]] = []
        if combined_patch is not None:
            to_apply.append(("combined.patch", combined_patch))
        for i, p in enumerate(patches or []):
            if p and p.strip():
                to_apply.append((f"full_suite_{i}.patch", p))
        for name, content in to_apply:
            write_file_to_container(cid, f"/patches/{name}", content)
            apply_cmd = (
                "set -e; cd /workspace/repo; "
                f"git apply --ignore-whitespace --ignore-space-change /patches/{name} || "
                f"git apply --3way /patches/{name}"
            )
            ar = exec_in_container(cid, apply_cmd, timeout=120)
            if ar.returncode != 0:
                return {
                    "error": f"{name} did not apply",
                    "exit_code": ar.returncode,
                    "statuses": {},
                    "output_tail": (ar.stdout + ar.stderr)[-1500:],
                }
        # Run the language-specific test_cmd directly (no runner.sh filter).
        test_cmd = test_cmd_for_repo(repo_name=repo_name)
        r = exec_in_container(
            cid,
            f"set -o pipefail; cd /workspace/repo; {test_cmd}",
            timeout=test_timeout,
        )
        output = r.stdout + r.stderr
        # check_tests with empty expected just returns parsed statuses.
        parsed = check_tests(repo_name, output, expected_tests=[])
        return {
            "exit_code": r.returncode,
            "statuses": parsed.get("statuses", {}),
            "output_tail": output[-1500:],
        }
    finally:
        stop_container(cid)


# ---------------------------------------------------------------------------
# Pass-to-pass on gold (v1.5)
# ---------------------------------------------------------------------------

def _is_expected(test_id: str, expected_tests: Iterable[str]) -> bool:
    """Same substring rule :func:`check_tests` uses to match expected names."""
    return any(e and e in test_id for e in expected_tests)


def pass_to_pass_regressions(
    before: dict[str, str],
    after: dict[str, str],
    expected_tests: Iterable[str] | None = None,
) -> list[str]:
    """Test ids that PASSED in *before*, FAILED/ERROR in *after*, and are not
    one of the feature's own *expected_tests*.

    Pure function over parsed status maps (``check_tests(...)["statuses"]``).
    A feature is allowed to change behaviour its own tests.patch updates;
    anything else that flips from pass to fail is collateral breakage.
    """
    exp = [e for e in (expected_tests or []) if e]
    passing = {t for t, st in before.items() if st == "PASSED"}
    failing = {t for t, st in after.items() if st in ("FAILED", "ERROR")}
    return sorted(t for t in passing & failing if not _is_expected(t, exp))


_BASELINE_CACHE: dict[tuple[str, int, str], dict] = {}
_BASELINE_LOCK = threading.Lock()


def full_suite_baseline(
    repo_name: str,
    task_id: int,
    *,
    image: str | None = None,
    test_timeout: int = 600,
    refresh: bool = False,
) -> dict:
    """Full-suite run on the unmodified base, memoised per (repo, task, image).

    Stage 4 checks every candidate feature against the same baseline, and
    Stage 5 reuses it for both per-feature and combined checks.  Failed
    baseline runs (container error / empty parse) are not cached.
    """
    image = image or get_image_name(repo_name, task_id)
    key = (repo_name, task_id, image)
    with _BASELINE_LOCK:
        if not refresh and key in _BASELINE_CACHE:
            return _BASELINE_CACHE[key]
    baseline = verify_full_suite(repo_name, task_id, image=image, test_timeout=test_timeout)
    if baseline.get("statuses") and not baseline.get("error"):
        with _BASELINE_LOCK:
            _BASELINE_CACHE[key] = baseline
    return baseline


def verify_pass_to_pass(
    repo_name: str,
    task_id: int,
    feature_patch: str,
    tests_patch: str,
    expected_tests: list[str] | None,
    *,
    image: str | None = None,
    test_timeout: int = 600,
    baseline: dict | None = None,
) -> dict:
    """Full suite on base vs base+feature.patch+tests.patch.

    Fails (``passed=False``) when any test that passed on the base fails
    with the feature applied and is not in *expected_tests*.  Catches gold
    that breaks the rest of the repo (check B: arrow 1035 f3 made
    ``arrow.utcnow()`` raise NameError; cobra 2241 f2 / typeguard 551 f2
    broke pre-existing tests) — Stage-4 ``check_tests`` and Stage-5
    noop/oracle only run the feature's own test files.

    ``passed`` is ``None`` when the check could not run (container error,
    baseline parse empty) — callers must not gate on an unknown.
    """
    image = image or get_image_name(repo_name, task_id)
    if baseline is None:
        baseline = full_suite_baseline(
            repo_name, task_id, image=image, test_timeout=test_timeout,
        )
    out: dict = {
        "scope": "full_suite",
        "baseline_exit_code": baseline.get("exit_code"),
        "baseline_passing_count": sum(
            1 for st in (baseline.get("statuses") or {}).values() if st == "PASSED"
        ),
        "regressed_tests": [],
        "passed": None,
    }
    if baseline.get("error") or not baseline.get("statuses"):
        out["error"] = baseline.get("error") or "baseline produced no parsed statuses"
        return out
    with_feature = verify_full_suite(
        repo_name, task_id, patches=[feature_patch, tests_patch],
        image=image, test_timeout=test_timeout,
    )
    out["feature_exit_code"] = with_feature.get("exit_code")
    if with_feature.get("error") or not with_feature.get("statuses"):
        out["error"] = with_feature.get("error") or "feature run produced no parsed statuses"
        out["output_tail"] = with_feature.get("output_tail", "")
        return out
    regressed = pass_to_pass_regressions(
        baseline["statuses"], with_feature["statuses"], expected_tests,
    )
    if regressed:
        # Flake guard: only keep regressions that reproduce on a re-run.
        rerun = verify_full_suite(
            repo_name, task_id, patches=[feature_patch, tests_patch],
            image=image, test_timeout=test_timeout,
        )
        if rerun.get("statuses") and not rerun.get("error"):
            again = set(pass_to_pass_regressions(
                baseline["statuses"], rerun["statuses"], expected_tests,
            ))
            out["flaky_tests"] = sorted(set(regressed) - again)
            regressed = sorted(set(regressed) & again)
    out["regressed_tests"] = regressed
    out["passed"] = not regressed
    if regressed:
        out["output_tail"] = with_feature.get("output_tail", "")
    return out


def verify_task(task_dir: Path, *, test_timeout: int = 300, check_full_suite: bool = True) -> dict:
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

    baseline: dict | None = None
    if check_full_suite:
        logger.info("[%s] full-suite baseline …", report["task"])
        baseline = full_suite_baseline(
            repo_name, task_id, image=image, test_timeout=test_timeout,
        )

    logger.info("[%s] noop+oracle for %d features …", report["task"], len(features))
    for fid, fp, tp, expected in features:
        logger.info("[%s] feature %d …", report["task"], fid)
        fres = verify_noop_oracle(repo_name, task_id, fid, fp, tp,
                                  image=image, test_timeout=test_timeout,
                                  expected_tests=expected)
        # Pass-to-pass on gold (v1.5).  Always: tests in tests.patch's own
        # files that passed under noop (base+tests) but fail under oracle
        # (base+feature+tests).  With check_full_suite: the whole suite,
        # base vs base+feature+tests.  A regression invalidates the feature.
        touched = pass_to_pass_regressions(
            (fres.get("noop") or {}).get("parsed", {}).get("statuses", {}),
            (fres.get("oracle") or {}).get("parsed", {}).get("statuses", {}),
            expected,
        )
        p2p: dict = {"touched_files_regressed_tests": touched}
        if baseline is not None:
            logger.info("[%s] feature %d pass-to-pass (full suite) …", report["task"], fid)
            p2p.update(verify_pass_to_pass(
                repo_name, task_id, fp, tp, expected,
                image=image, test_timeout=test_timeout, baseline=baseline,
            ))
        else:
            p2p["scope"] = "touched_files"
        regressed = sorted(set(touched) | set(p2p.get("regressed_tests") or []))
        p2p["regressed_tests"] = regressed
        if regressed:
            p2p["passed"] = False
        elif p2p.get("error"):
            p2p["passed"] = None   # full-suite check couldn't run; don't gate
        else:
            p2p["passed"] = True
        fres["pass_to_pass"] = p2p
        if regressed:
            fres["verdict"] = False
            fres["failure"] = "breaks_pass_to_pass"
            logger.warning("[%s] feature %d breaks %d previously-passing test(s): %s",
                           report["task"], fid, len(regressed), regressed[:5])
        report["features"].append(fres)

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
        combined_text = combined_path.read_text()
        report["combined"] = verify_combined(
            repo_name, task_id, combined_text,
            [(fid, tp, expected) for fid, _, tp, expected in features],
            image=image, test_timeout=test_timeout,
        )

        # Per-test-id pass-rate regression: if a test passed in single-feature
        # oracle but fails in combined, the combine MSA dropped half of a
        # paired parametrization (e.g. typing vs typing_extensions). Catches
        # the v1.3 typeguard cons #5 class deterministically.
        oracle_by_fid = {f.get("feature_id"): f.get("oracle", {}).get(
            "parsed", {}).get("statuses", {}) for f in report["features"]}
        for fid_str, info in (report["combined"].get("per_feature") or {}).items():
            try:
                fid = int(fid_str)
            except (ValueError, TypeError):
                continue
            oracle_statuses = oracle_by_fid.get(fid) or {}
            combined_statuses = info.get("parsed", {}).get("statuses", {})
            oracle_passed = {tid for tid, st in oracle_statuses.items()
                             if st == "PASSED"}
            combined_failed = {tid for tid, st in combined_statuses.items()
                               if st in ("FAILED", "ERROR")}
            regressed = sorted(oracle_passed & combined_failed)
            if regressed:
                info["regressed_tests"] = regressed

        # Full-suite backward-compatibility check: capture the baseline of
        # the per-task base image, then re-run with combined.patch and
        # surface any test that passed at baseline but fails now.  Catches
        # regressions outside any feature's expected_tests — see v1.3
        # typeguard cons #4 (e.g. task544 strict_typeddict broke base
        # TypedDict tests). Skipped via check_full_suite=False for repos
        # whose suites are too slow to run twice per task.
        if check_full_suite and baseline is not None:
            logger.info("[%s] full-suite under combined.patch …", report["task"])
            with_combined = verify_full_suite(
                repo_name, task_id, combined_patch=combined_text,
                image=image, test_timeout=test_timeout,
            )
            baseline_passing = {
                tid for tid, st in baseline.get("statuses", {}).items()
                if st == "PASSED"
            }
            # combined.patch runs WITHOUT any tests.patch here, so a test a
            # feature intentionally updates still has its old assertion and
            # would "regress".  Exclude every feature's expected_tests (v1.5:
            # this signal now gates promotion, so false positives matter).
            all_expected = [e for _, _, _, exp in features for e in (exp or [])]
            base_regressions = pass_to_pass_regressions(
                baseline.get("statuses", {}),
                with_combined.get("statuses", {}),
                all_expected,
            )
            report["combined"]["full_suite"] = {
                "baseline_passing_count": len(baseline_passing),
                "regressed_tests": base_regressions,
                "baseline_exit_code": baseline.get("exit_code"),
                "combined_exit_code": with_combined.get("exit_code"),
            }
    else:
        report["combined"] = {"skipped": "combined.patch not present"}

    # Summary
    features_valid = sum(1 for f in report["features"] if f.get("verdict"))
    pairs_with_conflict = sum(1 for p in report["pairs"] if p.get("has_conflict"))
    combined_obj = report["combined"] or {}
    combined_ok = combined_obj.get("verified", False)
    report["summary"] = {
        "features_valid": features_valid,
        "features_total": len(report["features"]),
        "pairs_with_conflict": pairs_with_conflict,
        "pairs_total": len(report["pairs"]),
        "combined_verified": combined_ok,
        # Surfaced in summary so combined.py can split failure_reason
        # into combined_collection_error vs combined_test_failure without
        # re-parsing per-feature data — see v1.3 typeguard cons #6.
        "combined_collection_error": bool(combined_obj.get("collection_error")),
        # Aggregate regressed-parametrization signal — see v1.3 typeguard
        # cons #5. True iff any feature's combined run failed test ids that
        # passed in oracle (typically dropped twin parametrizations).
        "combined_regressed_parametrization": bool(any(
            info.get("regressed_tests")
            for info in (combined_obj.get("per_feature") or {}).values()
        )),
        # Full-suite backward-compatibility signal — see v1.3 typeguard
        # cons #4. True iff combined.patch broke a test that passed on the
        # unmodified base image (i.e. unrelated to any feature's tests.patch).
        "combined_breaks_base_suite": bool(
            (combined_obj.get("full_suite") or {}).get("regressed_tests")
        ),
        # Pass-to-pass on gold (v1.5): features whose feature.patch broke a
        # previously-passing test outside their own expected_tests.  These
        # features also have verdict=False, so all_features_valid is False.
        "features_breaking_pass_to_pass": [
            f.get("feature_id") for f in report["features"]
            if (f.get("pass_to_pass") or {}).get("regressed_tests")
        ],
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
    "full_suite_baseline",
    "pass_to_pass_regressions",
    "verify_pass_to_pass",
    "verify_noop_oracle",
    "verify_3way_merge",
    "verify_combined",
    "verify_task",
]
