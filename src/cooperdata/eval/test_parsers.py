"""Language-aware test log parsing.

Delegates to SWE-smith's per-repo log_parser when available (to get the same
framework-specific parsing SWE-bench uses), and falls back to a built-in
multi-framework regex parser otherwise.

Also provides :func:`extract_expected_tests` which reads a tests.patch and
returns the test names it adds — so callers can verify each *specific* added
test passes, not just "some tests passed".
"""
from __future__ import annotations

import logging
import os
import re
import sys
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)


class Status(str, Enum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    ERROR = "ERROR"
    UNKNOWN = "UNKNOWN"


# The registry key format is ``owner__repo.hash``.  We find the right profile
# for a given ``repo_name`` (our dataset dir convention, e.g. ``cobra_task``)
# by stripping the ``_task`` suffix, turning underscores back into hyphens,
# and scanning the registry for a matching profile.  This replaces the
# previous hand-maintained map so any new repo "just works".


def _load_swesmith_registry():
    """Try to import swesmith's profile registry. Returns None if unavailable."""
    try:
        # Allow SWE-smith to be checked out alongside CooperData
        for candidate in [
            "/home/arpan/SWE-smith",
            os.environ.get("SWESMITH_PATH", ""),
        ]:
            if candidate and candidate not in sys.path and Path(candidate).exists():
                sys.path.insert(0, candidate)
        from swesmith.profiles import registry  # type: ignore
        return registry
    except Exception as e:
        logger.debug("swesmith registry unavailable: %s", e)
        return None


_REGISTRY = None


_PROFILE_CACHE: dict[str, object] = {}


def _get_profile(repo_name: str):
    """Get the SWE-smith profile for a ``repo_name`` like ``cobra_task``.

    Strips the ``_task`` suffix, turns underscores back into hyphens, and
    scans the registry for a profile whose ``repo`` attribute matches.  No
    hardcoded mapping — any repo with a SWE-smith profile works.
    """
    global _REGISTRY
    if repo_name in _PROFILE_CACHE:
        return _PROFILE_CACHE[repo_name]
    if _REGISTRY is None:
        _REGISTRY = _load_swesmith_registry()
    if _REGISTRY is None:
        _PROFILE_CACHE[repo_name] = None
        return None

    stem = repo_name.removesuffix("_task").replace("_", "-")
    try:
        for key in _REGISTRY.keys():
            # Registry keys look like "owner__repo.hash" or
            # "swesmith/owner__repo.hash"; only pick one canonical form.
            if key.startswith("swesmith/"):
                continue
            owner_repo, _, _ = key.partition(".")
            if "__" not in owner_repo:
                continue
            _, _, repo_short = owner_repo.partition("__")
            if repo_short == stem:
                profile = _REGISTRY.get(key)
                _PROFILE_CACHE[repo_name] = profile
                return profile
    except Exception as e:
        logger.debug("registry scan failed for %s: %s", repo_name, e)

    _PROFILE_CACHE[repo_name] = None
    return None


# ---------------------------------------------------------------------------
# Status map normalization
# ---------------------------------------------------------------------------

def _normalize_status(raw: str) -> Status:
    """Map swesmith/SWE-bench TestStatus.value strings to our Status enum."""
    r = (raw or "").strip().upper()
    if r in ("PASSED", "XFAIL"):
        return Status.PASSED
    if r == "FAILED":
        return Status.FAILED
    if r == "SKIPPED":
        return Status.SKIPPED
    if r == "ERROR":
        return Status.ERROR
    return Status.UNKNOWN


# ---------------------------------------------------------------------------
# Fallback parser (when swesmith is unavailable)
# ---------------------------------------------------------------------------

def _fallback_parse(output: str) -> dict[str, Status]:
    """Simple fallback parser that handles pytest, go test, jest/vitest, cargo.

    Returns a dict keyed by test name.  Less precise than per-repo parsers
    but covers the common cases.
    """
    results: dict[str, Status] = {}

    # pytest verbose: "path/to/test.py::test_name PASSED" / "FAILED" / "SKIPPED" / "ERROR"
    for m in re.finditer(r"^(\S+::\S+)\s+(PASSED|FAILED|SKIPPED|ERROR|XFAIL)",
                         output, re.MULTILINE):
        results[m.group(1)] = _normalize_status(m.group(2))

    # go test verbose: "--- PASS: TestName" / "--- FAIL: TestName" / "--- SKIP: TestName"
    for m in re.finditer(r"^\s*---\s+(PASS|FAIL|SKIP):\s+(\S+)",
                         output, re.MULTILINE):
        status_str = {"PASS": "PASSED", "FAIL": "FAILED", "SKIP": "SKIPPED"}[m.group(1)]
        results[m.group(2)] = _normalize_status(status_str)

    # jest/mocha: "  ✓ test name" / "  ✗ test name" / "  ✕ test name"
    for m in re.finditer(r"^\s+[✓✔]\s+(.+)$", output, re.MULTILINE):
        results[m.group(1).strip()] = Status.PASSED
    for m in re.finditer(r"^\s+[✗✕×]\s+(.+)$", output, re.MULTILINE):
        results[m.group(1).strip()] = Status.FAILED

    # cargo test: "test module::name ... ok" / "FAILED"
    for m in re.finditer(r"^test\s+(\S+)\s+\.\.\.\s+(ok|FAILED|ignored)",
                         output, re.MULTILINE):
        status = {"ok": Status.PASSED, "FAILED": Status.FAILED,
                  "ignored": Status.SKIPPED}[m.group(2)]
        results[m.group(1)] = status

    return results


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_test_output(repo_name: str, output: str) -> dict[str, Status]:
    """Parse test output into {test_name: Status}.

    Uses SWE-smith's per-repo parser when available, falls back to regex.
    """
    profile = _get_profile(repo_name)
    if profile is not None:
        try:
            raw = profile.log_parser(output)
            return {name: _normalize_status(v) for name, v in raw.items()}
        except Exception as e:
            logger.warning("swesmith log_parser for %s failed: %s — falling back",
                           repo_name, e)
    return _fallback_parse(output)


# ---------------------------------------------------------------------------
# Expected-test extraction from a tests.patch
# ---------------------------------------------------------------------------

# Python: `def test_foo(...)` or `def test_foo():` at start of diff + line
_PY_TEST_FN = re.compile(r"^\+\s*(?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\s*\(",
                         re.MULTILINE)
# Python: class-scoped tests `class TestFoo: def test_bar`
# We keep bare `test_*` names since pytest matches on function name.

# Go: `func TestFoo(t *testing.T) { ... }` or `func BenchmarkFoo`
_GO_TEST_FN = re.compile(r"^\+\s*func\s+(Test[A-Za-z0-9_]+)\s*\(", re.MULTILINE)

# Rust: `#[test] fn name()` — the test name is the function name
_RUST_TEST_FN = re.compile(
    r"^\+\s*#\[test\][^\n]*\n(?:[^\n]*\n)?\+\s*(?:pub\s+)?fn\s+(\w+)",
    re.MULTILINE,
)

# JS/TS: `it('name', ...)` / `test('name', ...)` / `describe('block', ...)`
_JS_TEST_FN = re.compile(
    r"^\+\s*(?:it|test)\s*\(\s*(['\"])([^'\"]+)\1", re.MULTILINE
)


def extract_expected_tests(tests_patch: str) -> list[str]:
    """Return the list of test names added by a tests.patch.

    For Python, these are function names like ``test_foo``.
    For Go, these are ``TestFoo``.  For JS/TS, these are the string labels
    passed to ``it(...)`` / ``test(...)``.  For Rust, ``fn name``.

    The returned names are what ``parse_test_output`` is expected to report,
    allowing callers to assert each specific added test passed.
    """
    names: list[str] = []
    names.extend(m.group(1) for m in _PY_TEST_FN.finditer(tests_patch))
    names.extend(m.group(1) for m in _GO_TEST_FN.finditer(tests_patch))
    names.extend(m.group(1) for m in _RUST_TEST_FN.finditer(tests_patch))
    names.extend(m.group(2) for m in _JS_TEST_FN.finditer(tests_patch))

    # Dedupe while preserving order
    seen: set[str] = set()
    out: list[str] = []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def check_tests(
    repo_name: str,
    output: str,
    expected_tests: list[str] | None = None,
) -> dict:
    """Full verification: parse output and check expected tests.

    Returns:
        dict with keys:
          - statuses: {test_name: Status}
          - passed_count, failed_count, skipped_count, error_count
          - expected: list of expected test names (may be a substring match
            on parsed names — Python often reports ``path/to/test.py::name``)
          - matched: [(expected_name, matched_parsed_name, Status), …]
          - missing: [expected_name that didn't appear in output at all]
          - all_expected_passed: every expected test found AND passed
    """
    statuses = parse_test_output(repo_name, output)
    passed_count = sum(1 for s in statuses.values() if s == Status.PASSED)
    failed_count = sum(1 for s in statuses.values() if s == Status.FAILED)
    skipped_count = sum(1 for s in statuses.values() if s == Status.SKIPPED)
    error_count = sum(1 for s in statuses.values() if s == Status.ERROR)

    matched: list[tuple[str, str, Status]] = []
    missing: list[str] = []
    if expected_tests:
        parsed_names = list(statuses.keys())
        for exp in expected_tests:
            # Match by substring (e.g. "test_foo" matches "tests/x.py::test_foo")
            hits = [p for p in parsed_names if exp in p]
            if not hits:
                missing.append(exp)
            else:
                # Pick the best match — exact > most specific
                best = min(hits, key=len)
                matched.append((exp, best, statuses[best]))

        all_expected_passed = (
            not missing
            and all(s == Status.PASSED for _, _, s in matched)
        )
    else:
        all_expected_passed = failed_count == 0 and error_count == 0 and passed_count > 0

    return {
        "statuses": {k: v.value for k, v in statuses.items()},
        "passed_count": passed_count,
        "failed_count": failed_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
        "expected": expected_tests or [],
        "matched": [(e, m, s.value) for e, m, s in matched],
        "missing": missing,
        "all_expected_passed": all_expected_passed,
    }


__all__ = [
    "Status",
    "parse_test_output",
    "extract_expected_tests",
    "check_tests",
]
