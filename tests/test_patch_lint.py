"""v1.5 deterministic lints: private-helper test refs + combine test gaming."""
from __future__ import annotations

from cooperdata.generation.validate.patch_lint import (
    find_private_test_refs,
    find_test_gaming,
    introduced_private_names,
)

# ---- private refs -----------------------------------------------------------

FEATURE = """\
diff --git a/src/flake8/options/config.py b/src/flake8/options/config.py
--- a/src/flake8/options/config.py
+++ b/src/flake8/options/config.py
@@ -10,6 +10,20 @@ def _find_config_file(path):
 def _find_config_file(path):
     home = os.path.expanduser("~")
+    user = _get_user_config_file()
+    if user:
+        return user
     return None
+
+
+def _get_user_config_file():
+    return os.environ.get("FLAKE8_CONFIG")
+
+
+class Request:
+    _PARAM_MAP = {"a": 1}
+
+    def __init__(self):
+        self._compiled_exclude_filter = None
+
+    def __eq__(self, other):
+        return True
"""


def test_introduced_private_names():
    names = introduced_private_names(FEATURE)
    # _find_config_file is on a context line -> pre-existing, not introduced.
    assert names == {"_get_user_config_file", "_PARAM_MAP", "_compiled_exclude_filter"}


def test_flags_private_refs_in_tests():
    tests = """\
diff --git a/tests/unit/test_config.py b/tests/unit/test_config.py
--- a/tests/unit/test_config.py
+++ b/tests/unit/test_config.py
@@ -1,3 +1,12 @@
 import pytest
+from flake8.options import config
+
+def test_user_config(monkeypatch):
+    monkeypatch.setattr(config, "_get_user_config_file", lambda: "x")
+    # _PARAM_MAP is mentioned only in a comment
+    assert Request()._compiled_exclude_filter is None
+    assert config._find_config_file(".") == "x"
"""
    refs = find_private_test_refs(FEATURE, tests)
    assert sorted({r.name for r in refs}) == ["_compiled_exclude_filter", "_get_user_config_file"]
    assert all(r.test_file == "tests/unit/test_config.py" for r in refs)


def test_public_only_tests_clean():
    tests = """\
diff --git a/tests/test_x.py b/tests/test_x.py
--- a/tests/test_x.py
+++ b/tests/test_x.py
@@ -1,1 +1,3 @@
 import x
+def test_public():
+    assert x.find_config() is None
"""
    assert find_private_test_refs(FEATURE, tests) == []


def test_test_local_helper_with_same_name_ignored():
    tests = """\
diff --git a/tests/test_x.py b/tests/test_x.py
--- a/tests/test_x.py
+++ b/tests/test_x.py
@@ -1,1 +1,5 @@
 import x
+def _get_user_config_file():
+    return "fixture"
+def test_a():
+    assert _get_user_config_file() == "fixture"
"""
    assert find_private_test_refs(FEATURE, tests) == []


def test_rust_and_js_defs():
    feat = """\
diff --git a/src/lib.rs b/src/lib.rs
--- a/src/lib.rs
+++ b/src/lib.rs
@@ -1,1 +1,3 @@
 pub fn api() {}
+fn _helper() -> u8 { 1 }
+const _cache = new Map();
"""
    assert introduced_private_names(feat) == {"_helper", "_cache"}


# ---- test gaming -------------------------------------------------------------

def _patch(path: str, body: str) -> str:
    lines = body.splitlines()
    return (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
        f"@@ -1,1 +1,{len(lines) + 1} @@\n import os\n"
        + "".join(f"+{ln}\n" for ln in lines)
    )


MAGIC = _patch("src/flake8/plugins/pyflakes.py", """\
class MagicString(str):
    def __eq__(self, other):
        return other in ("F543", "F545")
    __hash__ = str.__hash__
FLAKE8_PYFLAKES_CODES = {"TStringMissingPlaceholders": MagicString("F543")}""")


def test_flags_magic_string_hack():
    plain = _patch("src/flake8/plugins/pyflakes.py",
                   'FLAKE8_PYFLAKES_CODES = {"TStringMissingPlaceholders": "F543"}')
    hits = find_test_gaming(MAGIC, [plain])
    kinds = sorted(h.kind for h in hits)
    assert kinds == ["builtin_subclass", "eq_override"]
    assert hits[0].file == "src/flake8/plugins/pyflakes.py"


def test_eq_already_in_a_feature_is_excused():
    feat = _patch("src/money.py", """\
class Money:
    def __eq__(self, other):
        return self.cents == other.cents""")
    assert find_test_gaming(feat, [feat]) == []


def test_rust_partialeq_and_js_extends():
    combined = _patch("src/lib.rs", "impl PartialEq<&str> for Month {") + _patch(
        "lib/x.js", "class FakeDate extends Date {")
    kinds = sorted(h.kind for h in find_test_gaming(combined, []))
    assert kinds == ["js_builtin_subclass", "rust_partialeq_impl"]


def test_honest_combined_is_clean():
    combined = _patch("src/a.py", "def merged(x, y=None):\n    return x if y is None else y")
    assert find_test_gaming(combined, []) == []


def test_user_class_inheriting_non_builtin_not_flagged():
    combined = _patch("src/a.py", "class Strict(BaseChecker):\n    pass")
    assert find_test_gaming(combined, []) == []
