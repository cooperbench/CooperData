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


# Map our repo_name -> swesmith registry key. This lets us reuse SWE-smith's
# tested framework parsers (pytest / go test / mocha / jest / etc.).
#
# Keys are {owner}__{repo}.{hash} as used by SWE-smith's profile registry.
# When a repo's language-level parser is generic enough, a mismatched hash
# still gives the correct parser (e.g. Python repos all use PythonProfile's
# pytest parser regardless of commit).
REPO_NAME_TO_SWESMITH_KEY = {
    "flask_task":       "pallets__flask.bc098406",
    "click_task":       "pallets__click.fde47b4b",
    "marshmallow_task": "marshmallow-code__marshmallow.9716fc62",
    "pydantic_task":    "pydantic__pydantic.acb0f10f",  # our image is .a0de2302, parser is pytest-generic
    "scrapy_task":      "scrapy__scrapy.35212ec5",
    "gin_task":         "gin-gonic__gin.3c12d2a8",
    "cobra_task":       "spf13__cobra.6dec1ae2",
    "echo_task":        "labstack__echo.98ca08e7",
    "express_task":     "expressjs__express.ef5f2e13",
    "axios_task":       "axios__axios.ef36347f",
}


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


def _get_profile(repo_name: str):
    """Get the SWE-smith profile for a repo_name (e.g. 'cobra_task')."""
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = _load_swesmith_registry()
    if _REGISTRY is None:
        return None
    key = REPO_NAME_TO_SWESMITH_KEY.get(repo_name)
    if not key:
        return None
    try:
        return _REGISTRY.get(key)
    except Exception:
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
    "REPO_NAME_TO_SWESMITH_KEY",
]
