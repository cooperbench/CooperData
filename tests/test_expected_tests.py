"""Tests for expected_tests.txt loading + regex fallback."""
from __future__ import annotations

from pathlib import Path

from cooperdata.eval.test_parsers import (
    extract_expected_tests,
    load_expected_tests,
)

# ---- regex fallback (extract_expected_tests) -------------------------------

PY_TESTS_PATCH = """\
diff --git a/tests/test_x.py b/tests/test_x.py
--- a/tests/test_x.py
+++ b/tests/test_x.py
@@ -1,2 +1,8 @@
 import pytest

+def test_new_thing():
+    assert True
+
+def test_other_thing():
+    assert 1 == 1
+
"""

GO_TESTS_PATCH = """\
diff --git a/foo_test.go b/foo_test.go
--- a/foo_test.go
+++ b/foo_test.go
@@ -10,3 +10,8 @@
 package foo

+func TestSomething(t *testing.T) {
+    if true {
+    }
+}
+
"""

# This is the bug from PR #12: only modifies an existing test, no new
# function definition.  The regex extractor returns [] for this — we need
# the agent's expected_tests.txt declaration to recover.
PY_MODIFY_ONLY_PATCH = """\
diff --git a/tests/test_y.py b/tests/test_y.py
--- a/tests/test_y.py
+++ b/tests/test_y.py
@@ -10,2 +10,3 @@
 def test_existing():
     assert do_thing() == 1
+    assert do_thing(case=2) == 2
"""


def test_extract_python_new_tests():
    names = extract_expected_tests(PY_TESTS_PATCH)
    assert names == ["test_new_thing", "test_other_thing"]


def test_extract_go_new_test():
    assert extract_expected_tests(GO_TESTS_PATCH) == ["TestSomething"]


def test_extract_returns_empty_for_modify_only():
    """PR #12 case: regex misses test functions whose body is modified
    but not redeclared.  Returning [] here is the documented behaviour;
    the agent's expected_tests.txt is the recovery mechanism."""
    assert extract_expected_tests(PY_MODIFY_ONLY_PATCH) == []


def test_extract_dedupes_in_order():
    patch = PY_TESTS_PATCH + PY_TESTS_PATCH
    assert extract_expected_tests(patch) == ["test_new_thing", "test_other_thing"]


# ---- load_expected_tests (file path + fallback) ----------------------------

def test_load_prefers_explicit_declaration(tmp_path: Path):
    """When expected_tests.txt is present, it's authoritative."""
    fdir = tmp_path / "feature1"
    fdir.mkdir()
    (fdir / "expected_tests.txt").write_text(
        "test_existing_modified\n"
        "test_other\n"
    )
    # Even though the patch only modifies an existing test (regex returns []),
    # the explicit declaration recovers the names.
    names = load_expected_tests(fdir, PY_MODIFY_ONLY_PATCH)
    assert names == ["test_existing_modified", "test_other"]


def test_load_ignores_blank_and_comment_lines(tmp_path: Path):
    fdir = tmp_path / "feature1"
    fdir.mkdir()
    (fdir / "expected_tests.txt").write_text(
        "# this comment is ignored\n"
        "\n"
        "test_one\n"
        "  # leading-whitespace comment\n"
        "test_two\n"
    )
    assert load_expected_tests(fdir, "") == ["test_one", "test_two"]


def test_load_falls_back_to_regex_when_no_file(tmp_path: Path):
    fdir = tmp_path / "feature1"
    fdir.mkdir()
    # No expected_tests.txt — should fall back to regex.
    names = load_expected_tests(fdir, PY_TESTS_PATCH)
    assert names == ["test_new_thing", "test_other_thing"]


def test_load_falls_back_when_file_is_empty(tmp_path: Path):
    """Empty file (no test names, only blanks/comments) → regex fallback."""
    fdir = tmp_path / "feature1"
    fdir.mkdir()
    (fdir / "expected_tests.txt").write_text("# nothing\n\n")
    names = load_expected_tests(fdir, PY_TESTS_PATCH)
    assert names == ["test_new_thing", "test_other_thing"]
