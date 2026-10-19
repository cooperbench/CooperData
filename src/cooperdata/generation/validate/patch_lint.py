"""Deterministic lints over feature / tests / combined patches (v1.5).

Two checks, both pure text over unified diffs (no container, no LLM):

* :func:`find_private_test_refs` — tests.patch references a ``_``-prefixed
  identifier that feature.patch *introduces*.  Such a test pins an
  implementation detail the spec can't name (feature.md is told not to
  name private helpers), so a correct re-derivation that picks a different
  helper name fails.  Check B examples: flake8 ``config._find_config_file``
  / ``_get_user_config_file``, oauthlib ``Request._PARAM_MAP``, cantools
  ``monitor._compiled_exclude_filter``.

* :func:`find_test_gaming` — combined.patch introduces an equality
  override (``__eq__`` / ``__ne__`` / ``impl PartialEq``) or a subclass
  of a builtin type that no individual feature.patch introduced.  That is
  the signature of the Stage-5 agent "resolving" two contradictory test
  suites by making one value compare equal to two different literals
  (``class MagicString(str): def __eq__`` in flake8 task1985,
  ``SpecialMay`` in arrow task1184, ``DbtMockString`` in sqlfluff task7793).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

_IDENT = r"_[A-Za-z0-9][A-Za-z0-9_]*"

# Definition sites on added lines.  Each pattern captures the private name.
_PRIVATE_DEF_PATTERNS = [
    re.compile(rf"^\s*(?:async\s+)?def\s+({_IDENT})\s*\("),            # py def
    re.compile(rf"^\s*class\s+({_IDENT})\b"),                          # py/js class
    re.compile(rf"^\s*(?:pub(?:\([^)]*\))?\s+)?fn\s+({_IDENT})\b"),     # rust fn
    re.compile(rf"^\s*func\s+(?:\([^)]*\)\s*)?({_IDENT})\s*\("),       # go func
    re.compile(rf"^\s*(?:export\s+)?(?:async\s+)?function\s+({_IDENT})\b"),  # js fn
    re.compile(rf"^\s*(?:export\s+)?(?:const|let|var)\s+({_IDENT})\b"),     # js binding
    re.compile(rf"^\s*(?:self|this|cls)\.({_IDENT})\s*(?::[^=]*)?=(?!=)"),  # attr assign
    re.compile(rf"^\s*({_IDENT})\s*(?::[^=]*)?=(?!=)"),                # module/class attr
    re.compile(rf"^\s*({_IDENT})\s*\([^)]*\)\s*\{{"),                   # js method
]


@dataclass
class PrivateRef:
    name: str
    test_file: str
    line: str

    def to_dict(self) -> dict:
        return asdict(self)


def _iter_diff_lines(patch: str):
    """Yield ``(file, kind, text)`` for every body line of a unified diff.

    *kind* is ``"+"``, ``"-"`` or ``" "``.  Header lines are skipped.
    """
    current = ""
    in_hunk = False
    for raw in patch.splitlines():
        if raw.startswith("diff --git"):
            in_hunk = False
            parts = raw.split()
            current = parts[3].removeprefix("b/") if len(parts) >= 4 else ""
            continue
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            if path != "/dev/null":
                current = path.removeprefix("b/")
            continue
        if raw.startswith("--- ") and not in_hunk:
            continue
        if raw.startswith("@@"):
            in_hunk = True
            continue
        if not in_hunk or not raw:
            continue
        kind = raw[0]
        if kind in "+- ":
            yield current, kind, raw[1:]


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def introduced_private_names(feature_patch: str) -> set[str]:
    """``_``-prefixed names defined on added lines and absent from the base.

    "Absent from the base" is approximated from the diff itself: a name
    that also appears on a removed or context line already existed, so
    re-assigning it doesn't count as introducing it.
    """
    defined: set[str] = set()
    preexisting_text: list[str] = []
    for _, kind, text in _iter_diff_lines(feature_patch):
        if kind == "+":
            for pat in _PRIVATE_DEF_PATTERNS:
                m = pat.match(text)
                if m:
                    defined.add(m.group(1))
        else:
            preexisting_text.append(text)
    blob = "\n".join(preexisting_text)
    out = set()
    for name in defined:
        if _is_dunder(name):
            continue
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", blob):
            continue
        out.add(name)
    return out


_COMMENT_PREFIXES = ("#", "//", "/*", "*", "--")


def find_private_test_refs(feature_patch: str, tests_patch: str) -> list[PrivateRef]:
    """Return every added tests.patch line that references a private name
    introduced by *feature_patch* (asserted on, patched, imported, called).

    Names the tests themselves define (local helpers that happen to share a
    name) are ignored.
    """
    names = introduced_private_names(feature_patch)
    if not names:
        return []
    test_defined: set[str] = set()
    added: list[tuple[str, str]] = []
    for path, kind, text in _iter_diff_lines(tests_patch):
        if kind != "+":
            continue
        added.append((path, text))
        for pat in _PRIVATE_DEF_PATTERNS[:6]:   # def/class/fn/func/function/binding
            m = pat.match(text)
            if m:
                test_defined.add(m.group(1))
    names -= test_defined
    if not names:
        return []
    pattern = re.compile(
        r"(?<![A-Za-z0-9_])(" + "|".join(sorted(map(re.escape, names))) + r")(?![A-Za-z0-9_])"
    )
    refs: list[PrivateRef] = []
    for path, text in added:
        if text.lstrip().startswith(_COMMENT_PREFIXES):
            continue
        for m in pattern.finditer(text):
            refs.append(PrivateRef(name=m.group(1), test_file=path, line=text.strip()[:200]))
    return refs


# ---------------------------------------------------------------------------
# Combined-patch test-gaming scan
# ---------------------------------------------------------------------------

_BUILTIN_BASES = (
    "str", "int", "float", "bytes", "bool", "complex", "tuple", "list",
    "dict", "set", "frozenset", "datetime", "date", "time", "timedelta",
    "Decimal", "Fraction", "String", "Number", "Array", "Object", "Date", "Map",
)

_GAMING_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("eq_override", re.compile(r"^\s*def\s+__(eq|ne)__\s*\(")),
    ("rust_partialeq_impl", re.compile(r"^\s*impl\b[^{]*\bPartial(Eq|Ord)\b")),
    ("go_equal_method", re.compile(r"^\s*func\s*\([^)]*\)\s*Equal\s*\(")),
    ("js_valueof_override", re.compile(r"^\s*(?:valueOf|\[Symbol\.toPrimitive\])\s*\(")),
    ("builtin_subclass", re.compile(
        r"^\s*class\s+\w+\s*\(\s*(?:[\w.]+\.)?(" + "|".join(_BUILTIN_BASES) + r")\s*[,)]"
    )),
    ("js_builtin_subclass", re.compile(
        r"^\s*class\s+\w+\s+extends\s+(" + "|".join(_BUILTIN_BASES) + r")\b"
    )),
]


@dataclass
class GamingHit:
    kind: str
    file: str
    line: str

    def to_dict(self) -> dict:
        return asdict(self)


def _gaming_hits(patch: str) -> list[GamingHit]:
    hits: list[GamingHit] = []
    for path, kind, text in _iter_diff_lines(patch):
        if kind != "+":
            continue
        for label, pat in _GAMING_PATTERNS:
            if pat.match(text):
                hits.append(GamingHit(kind=label, file=path, line=text.strip()[:200]))
    return hits


def _normalise(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def find_test_gaming(combined_patch: str, feature_patches: list[str]) -> list[GamingHit]:
    """Return gaming constructs in *combined_patch* that no feature introduced.

    A construct is excused when an individual feature.patch adds the same
    kind of construct (same kind label and whitespace-normalised line) —
    e.g. a feature that legitimately defines ``__eq__`` on a new value
    type.  Everything else is the combine agent's invention.
    """
    allowed = {
        (h.kind, _normalise(h.line))
        for fp in feature_patches for h in _gaming_hits(fp)
    }
    return [
        h for h in _gaming_hits(combined_patch)
        if (h.kind, _normalise(h.line)) not in allowed
    ]


__all__ = [
    "PrivateRef",
    "GamingHit",
    "introduced_private_names",
    "find_private_test_refs",
    "find_test_gaming",
]
