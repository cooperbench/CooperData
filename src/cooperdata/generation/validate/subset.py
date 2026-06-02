"""Subset / equivalence checks across feature patches.

Two failure modes this catches:

  1. ``combined.patch`` is equivalent to a single feature's patch -- one
     feature subsumed the others (PR #2, PR #4).
  2. ``featureA.patch`` is a strict subset of ``featureB.patch`` --
     featureA is redundant inside featureB (PR #5: f3 was a strict
     subset of f1).

Patches are compared by the SET of ``(file, op, content)`` triples for
their ``+`` / ``-`` lines.  Context lines and hunk headers are ignored,
so patches that differ only in surrounding context or hunk positioning
still compare equal.
"""
from __future__ import annotations

from collections.abc import Iterable


def _patch_changes(patch: str) -> set[tuple[str, str, str]]:
    """Set of ``(file, op, content)`` for every ``+`` / ``-`` line.

    File-header, hunk-header and context lines are ignored.
    """
    changes: set[tuple[str, str, str]] = set()
    current_file = ""
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            current_file = ""
            continue
        if line.startswith("+++ "):
            current_file = line.removeprefix("+++ ").lstrip()
            if current_file.startswith("b/"):
                current_file = current_file[2:]
            continue
        if line.startswith("--- "):
            continue
        if line.startswith("@@"):
            continue
        # `++ ` / `-- ` are file-header markers handled above; bare `+` /
        # `-` are added/removed content lines.
        if line.startswith("+") and not line.startswith("++"):
            changes.add((current_file, "+", line[1:]))
        elif line.startswith("-") and not line.startswith("--"):
            changes.add((current_file, "-", line[1:]))
    return changes


def is_equivalent(a_patch: str, b_patch: str) -> bool:
    """True iff *a* and *b* have identical change sets."""
    return _patch_changes(a_patch) == _patch_changes(b_patch)


def is_strict_subset(a_patch: str, b_patch: str) -> bool:
    """True iff *a*'s changes are a non-empty proper subset of *b*'s."""
    a = _patch_changes(a_patch)
    b = _patch_changes(b_patch)
    return bool(a) and a < b


def find_subset_pairs(
    feature_patches: Iterable[tuple[int, str]],
) -> list[tuple[int, int]]:
    """Return ``[(subset_id, superset_id), …]`` for every ordered pair
    where the first feature's changes are a strict subset of the second's.
    """
    sets = [(fid, _patch_changes(p)) for fid, p in feature_patches]
    out: list[tuple[int, int]] = []
    for id_a, set_a in sets:
        if not set_a:
            continue
        for id_b, set_b in sets:
            if id_a == id_b:
                continue
            if set_a < set_b:
                out.append((id_a, id_b))
    return out


def combined_equals_feature(
    combined_patch: str,
    feature_patches: Iterable[tuple[int, str]],
) -> int | None:
    """Return the feature_id if ``combined.patch`` has the same change
    set as one single feature's patch (degenerate task).

    Returns ``None`` otherwise, or if ``combined.patch`` is empty.
    """
    combined = _patch_changes(combined_patch)
    if not combined:
        return None
    for fid, p in feature_patches:
        if _patch_changes(p) == combined:
            return fid
    return None


__all__ = [
    "is_equivalent",
    "is_strict_subset",
    "find_subset_pairs",
    "combined_equals_feature",
]
