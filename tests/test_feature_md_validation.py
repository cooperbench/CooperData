"""v1.5: feature.md generation retries, validates, and fails instead of
writing a placeholder / reasoning transcript into the dataset."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import cooperdata.utils as cd_utils
from cooperdata.generation.ingest.onboard import (
    FeatureMdGenerationError,
    feature_md_problem,
    generate_feature_md,
)

GOOD_MD = """\
**Title**: Add `dehumanize()` to parse relative time strings

Arrow currently can format a time difference as a human string with
`humanize()` but cannot go the other way.  `Arrow.dehumanize(text)` should
parse strings like "in 2 hours" or "3 days ago" relative to the instance
and return a new Arrow shifted by that amount.  Unknown units should raise
`ValueError` with the message "Input string not valid."

**Files to modify**: arrow/arrow.py, arrow/locales.py
"""

PLACEHOLDER = (
    "(auto-generated feature -- description generation failed: "
    "litellm.Timeout: Connection timed out after None seconds.)"
)

REASONING = """\
% 1 != 0: ...`.

    *   *Wait*, the reference implementation for `dehumanize` uses `time_changes = {k: v}`.

    *   *Wait*, the reference implementation for `dehumanize` uses `return current_time.shift(**time_changes)`.

    *   *Wait*, the reference implementation for `constants.py` adds `AVG_DAYS_PER_MONTH = 30.436875`.
"""


def test_good_md_passes():
    assert feature_md_problem(GOOD_MD) is None


@pytest.mark.parametrize("text,needle", [
    ("", "empty"),
    (PLACEHOLDER, "placeholder"),
    ("**Title**: x\n\ntoo short", "too short"),
    (REASONING, "Title"),
    ("Some preamble line\n" * 3 + "\n".join(["blah"] * 3) + "\n" + GOOD_MD, "Title"),
])
def test_bad_md_rejected(text, needle):
    problem = feature_md_problem(text)
    assert problem is not None and needle in problem


def test_reasoning_with_title_still_rejected():
    md = GOOD_MD + "\n" + REASONING
    assert "reasoning" in feature_md_problem(md)


def _resp(text, finish="stop"):
    return SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=text), finish_reason=finish,
    )])


def test_retries_until_valid(monkeypatch):
    calls = []

    def fake(**kw):
        calls.append(kw)
        if len(calls) == 1:
            raise TimeoutError("litellm.Timeout")
        if len(calls) == 2:
            return _resp(REASONING)
        return _resp(GOOD_MD)

    monkeypatch.setattr(cd_utils, "llm_completion", fake)
    out = generate_feature_md(None, "diff --git a/x b/x\n", backoff_seconds=0)
    assert out == GOOD_MD.strip()
    assert len(calls) == 3


def test_truncated_output_is_retried(monkeypatch):
    seq = [_resp(GOOD_MD, finish="length"), _resp(GOOD_MD)]
    monkeypatch.setattr(cd_utils, "llm_completion", lambda **kw: seq.pop(0))
    assert generate_feature_md(None, "", backoff_seconds=0) == GOOD_MD.strip()


def test_raises_after_all_attempts(monkeypatch):
    def boom(**kw):
        raise TimeoutError("litellm.Timeout: Connection timed out")

    monkeypatch.setattr(cd_utils, "llm_completion", boom)
    with pytest.raises(FeatureMdGenerationError, match="Timeout"):
        generate_feature_md(None, "", attempts=2, backoff_seconds=0)
