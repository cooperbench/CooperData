"""Per-language support modules for CooperData.

Each submodule (``python``, ``go``, ``js``, ``rust``) owns everything
language-specific: runner.sh text, the stage-3 install default, the
test-file regex, and the SWE-smith profile class names that map here.

Users of this package should go through the helpers below so the
language dispatch stays in one place.
"""
from __future__ import annotations

from cooperdata.eval.languages import go, js, python, rust

# Ordered so that ``LANGUAGES[0]`` is Python — the fallback when a repo
# has no SWE-smith profile (most CooperBench repos are Python).
LANGUAGES = (python, go, js, rust)

RUNNERS_BY_TYPE: dict[str, str] = {mod.KEY: mod.RUNNER_SH for mod in LANGUAGES}
INSTALL_CMD_BY_TYPE: dict[str, str] = {mod.KEY: mod.INSTALL_CMD_DEFAULT for mod in LANGUAGES}
TEST_FILE_REGEX_BY_TYPE: dict[str, str] = {mod.KEY: mod.TEST_FILE_REGEX for mod in LANGUAGES}

# SWE-smith profile class name -> our language key.  Flattened for
# O(1) lookup when we walk a profile's MRO.
_PROFILE_CLASS_TO_KEY: dict[str, str] = {
    cls: mod.KEY
    for mod in LANGUAGES
    for cls in mod.SWESMITH_PROFILE_CLASSES
}


def runner_type_from_profile(profile) -> str:
    """Infer runner kind from a SWE-smith profile's class hierarchy.

    Falls back to ``python`` when no SWE-smith language profile is in the
    MRO (covers repos not in the registry).
    """
    for cls in type(profile).__mro__:
        key = _PROFILE_CLASS_TO_KEY.get(cls.__name__)
        if key is not None:
            return key
    return LANGUAGES[0].KEY


# Common test-file path prefixes (shared by every language; combined with
# each language's filename regex in :func:`test_file_regex_for`).
_COMMON_PATH_REGEX = r"(^tests?/|/tests?/|__tests__/)"


def test_file_regex_for(runner_type: str) -> str:
    """Shell regex (for ``grep -qE``) that classifies test files for a given
    language.  Combines path conventions with the language's filename pattern.
    """
    lang_pattern = TEST_FILE_REGEX_BY_TYPE.get(runner_type,
                                               TEST_FILE_REGEX_BY_TYPE[LANGUAGES[0].KEY])
    return f"({_COMMON_PATH_REGEX}|{lang_pattern})"


__all__ = [
    "LANGUAGES",
    "RUNNERS_BY_TYPE",
    "INSTALL_CMD_BY_TYPE",
    "TEST_FILE_REGEX_BY_TYPE",
    "runner_type_from_profile",
    "test_file_regex_for",
]
