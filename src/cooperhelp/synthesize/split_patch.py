from __future__ import annotations

from collections import defaultdict

import unidiff


def _changed_lines(patch_text: str) -> tuple[set[str], set[str]]:
    """Return (added_lines, removed_lines) as stripped content sets from a patch."""
    added: set[str] = set()
    removed: set[str] = set()
    try:
        for pf in unidiff.PatchSet(patch_text):
            for hunk in pf:
                for line in hunk:
                    s = line.value.strip()
                    if not s:
                        continue
                    if line.is_added:
                        added.add(s)
                    elif line.is_removed:
                        removed.add(s)
    except Exception:
        pass
    return added, removed


def _score_hunk(
    hunk: unidiff.Hunk,
    f1_added: set[str],
    f1_removed: set[str],
    f2_added: set[str],
    f2_removed: set[str],
) -> tuple[int, int]:
    """Return (score_for_f1, score_for_f2) for a hunk based on content overlap."""
    added = {l.value.strip() for l in hunk if l.is_added and l.value.strip()}
    removed = {l.value.strip() for l in hunk if l.is_removed and l.value.strip()}
    s1 = len((added & f1_added) | (removed & f1_removed))
    s2 = len((added & f2_added) | (removed & f2_removed))
    return s1, s2


def _rebuild_patch(hunks_by_file: dict[str, list[tuple[unidiff.PatchedFile, unidiff.Hunk]]]) -> str:
    """Reconstruct a unified diff string from attributed (PatchedFile, Hunk) pairs."""
    parts: list[str] = []
    for path, items in hunks_by_file.items():
        if not items:
            continue
        pf = items[0][0]
        # File header — use the original patch_info line plus source/target
        patch_info = str(pf.patch_info).strip()
        parts.append(f"{patch_info}\n")
        parts.append(f"--- {pf.source_file}\n")
        parts.append(f"+++ {pf.target_file}\n")
        for _, hunk in items:
            parts.append(str(hunk))
    return "".join(parts)


def split_combined_patch(
    combined_patch: str,
    feature1_patch: str,
    feature2_patch: str,
) -> tuple[str, str]:
    """
    Split combined.patch into two per-feature patches using content-based attribution.

    Each hunk in combined_patch is scored against the changed lines in feature1_patch
    and feature2_patch. Hunks with more matching lines go to that feature's patch.
    Residual hunks (matching neither) go to patch2. Equal-score hunks go to patch1.

    Returns (patch1_text, patch2_text).
    """
    f1_added, f1_removed = _changed_lines(feature1_patch)
    f2_added, f2_removed = _changed_lines(feature2_patch)

    hunks1: dict[str, list[tuple[unidiff.PatchedFile, unidiff.Hunk]]] = defaultdict(list)
    hunks2: dict[str, list[tuple[unidiff.PatchedFile, unidiff.Hunk]]] = defaultdict(list)

    try:
        patchset = unidiff.PatchSet(combined_patch)
    except Exception:
        return combined_patch, ""

    for pf in patchset:
        path = pf.path
        f1_knows_file = any(p.path == path for p in unidiff.PatchSet(feature1_patch)) if feature1_patch else False
        f2_knows_file = any(p.path == path for p in unidiff.PatchSet(feature2_patch)) if feature2_patch else False

        for hunk in pf:
            s1, s2 = _score_hunk(hunk, f1_added, f1_removed, f2_added, f2_removed)

            if s1 > s2:
                hunks1[path].append((pf, hunk))
            elif s2 > s1:
                hunks2[path].append((pf, hunk))
            elif s1 == 0 and s2 == 0:
                # Residual hunk — merge resolution content from neither individual patch
                # Assign to whichever feature owns this file, defaulting to patch2
                if f1_knows_file and not f2_knows_file:
                    hunks1[path].append((pf, hunk))
                else:
                    hunks2[path].append((pf, hunk))
            else:
                # Equal non-zero score — hunk overlaps both; assign to patch1
                hunks1[path].append((pf, hunk))

    return _rebuild_patch(hunks1), _rebuild_patch(hunks2)
