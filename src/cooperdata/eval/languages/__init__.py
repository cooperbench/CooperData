"""Per-language data for CooperData.

Each submodule is pure data:

    KEY                       # "python"/"go"/"js"/"rust"
    SWESMITH_PROFILE_CLASSES  # profile classes that map here
    ENV_SETUP                 # shell snippet that restores PATH / activates env
    TEST_FILE_REGEX           # shell regex to classify test files
    FALLBACK_TEST_CMD         # used when no SWE-smith profile is available

The test execution command is NOT owned here — it comes from the repo's
SWE-smith profile (``profile.test_cmd``), baked into the Docker image at
``/etc/cooperdata/test_cmd`` by ``convert_swesmith``.  Language modules
only contribute env setup + filename classification.
"""
from __future__ import annotations

from cooperdata.eval.languages import go, js, python, rust

# First element is the fallback when no SWE-smith profile matches.
LANGUAGES = (python, go, js, rust)

ENV_SETUP_BY_TYPE: dict[str, str] = {m.KEY: m.ENV_SETUP for m in LANGUAGES}
TEST_FILE_REGEX_BY_TYPE: dict[str, str] = {m.KEY: m.TEST_FILE_REGEX for m in LANGUAGES}

_PROFILE_CLASS_TO_KEY: dict[str, str] = {
    cls: mod.KEY
    for mod in LANGUAGES
    for cls in mod.SWESMITH_PROFILE_CLASSES
}


def runner_type_from_profile(profile) -> str:
    """Infer language from a SWE-smith profile's class MRO."""
    for cls in type(profile).__mro__:
        key = _PROFILE_CLASS_TO_KEY.get(cls.__name__)
        if key is not None:
            return key
    return LANGUAGES[0].KEY  # python fallback


_COMMON_PATH_REGEX = r"(^tests?/|/tests?/|__tests__/)"


def test_file_regex_for(runner_type: str) -> str:
    """Shell regex (for ``grep -qE``) that classifies test files."""
    lang_regex = TEST_FILE_REGEX_BY_TYPE.get(
        runner_type, TEST_FILE_REGEX_BY_TYPE[LANGUAGES[0].KEY],
    )
    return f"({_COMMON_PATH_REGEX}|{lang_regex})"


__all__ = [
    "LANGUAGES",
    "ENV_SETUP_BY_TYPE",
    "TEST_FILE_REGEX_BY_TYPE",
    "runner_type_from_profile",
    "test_file_regex_for",
]
