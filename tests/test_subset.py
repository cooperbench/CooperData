"""Tests for subset / equivalence checks across feature patches."""
from __future__ import annotations

from cooperdata.generation.validate.subset import (
    combined_equals_feature,
    find_subset_pairs,
    is_equivalent,
    is_strict_subset,
)

# ---- fixtures ---------------------------------------------------------------

PATCH_F1_BIG = """\
diff --git a/cli.py b/cli.py
index abc..def 100644
--- a/cli.py
+++ b/cli.py
@@ -1,2 +1,5 @@
 import os
+
+def load_dotenv(load_defaults=False):
+    pass
+
 # end
"""

# F3 is a strict subset of F1: only the signature change, none of the body.
PATCH_F3_SUBSET = """\
diff --git a/cli.py b/cli.py
--- a/cli.py
+++ b/cli.py
@@ -1,2 +1,3 @@
 import os
+
+def load_dotenv(load_defaults=False):
 # end
"""

PATCH_F2_DISJOINT = """\
diff --git a/util.py b/util.py
--- a/util.py
+++ b/util.py
@@ -10,1 +10,2 @@
 def helper():
+    return 1
"""

PATCH_COMBINED_EQ_F1 = """\
diff --git a/cli.py b/cli.py
--- a/cli.py
+++ b/cli.py
@@ -100,2 +100,5 @@
 import os
+
+def load_dotenv(load_defaults=False):
+    pass
+
 # end
"""


# ---- is_strict_subset ------------------------------------------------------

def test_strict_subset_detects_redundant_feature():
    """PR #5 case: f3 is a strict subset of f1."""
    assert is_strict_subset(PATCH_F3_SUBSET, PATCH_F1_BIG)


def test_strict_subset_is_asymmetric():
    assert not is_strict_subset(PATCH_F1_BIG, PATCH_F3_SUBSET)


def test_disjoint_features_not_subset():
    assert not is_strict_subset(PATCH_F2_DISJOINT, PATCH_F1_BIG)
    assert not is_strict_subset(PATCH_F1_BIG, PATCH_F2_DISJOINT)


def test_strict_subset_rejects_equal_patches():
    assert not is_strict_subset(PATCH_F1_BIG, PATCH_F1_BIG)


def test_empty_patch_is_never_subset():
    assert not is_strict_subset("", PATCH_F1_BIG)


# ---- is_equivalent ---------------------------------------------------------

def test_equivalence_ignores_hunk_position():
    """combined.patch lands at line 100; f1 was at line 1.  Same content."""
    assert is_equivalent(PATCH_F1_BIG, PATCH_COMBINED_EQ_F1)


def test_disjoint_not_equivalent():
    assert not is_equivalent(PATCH_F1_BIG, PATCH_F2_DISJOINT)


# ---- find_subset_pairs -----------------------------------------------------

def test_find_subset_pairs_flags_pr5_case():
    pairs = find_subset_pairs([(1, PATCH_F1_BIG), (2, PATCH_F2_DISJOINT),
                               (3, PATCH_F3_SUBSET)])
    assert (3, 1) in pairs
    # f2 is disjoint from f1 — neither subset of the other.
    assert (2, 1) not in pairs
    assert (1, 2) not in pairs


def test_find_subset_pairs_empty_when_all_disjoint():
    assert find_subset_pairs([(1, PATCH_F1_BIG), (2, PATCH_F2_DISJOINT)]) == []


# ---- combined_equals_feature ----------------------------------------------

def test_combined_equals_feature_pr2_case():
    """combined.patch is byte-equivalent (modulo hunk position) to f1."""
    fid = combined_equals_feature(
        PATCH_COMBINED_EQ_F1,
        [(1, PATCH_F1_BIG), (2, PATCH_F2_DISJOINT)],
    )
    assert fid == 1


def test_combined_not_equal_to_any_feature():
    # combined that contains BOTH features' changes is not equal to either
    combined_both = PATCH_F1_BIG + PATCH_F2_DISJOINT
    fid = combined_equals_feature(
        combined_both,
        [(1, PATCH_F1_BIG), (2, PATCH_F2_DISJOINT)],
    )
    assert fid is None


def test_combined_equals_feature_returns_none_for_empty():
    assert combined_equals_feature("", [(1, PATCH_F1_BIG)]) is None
