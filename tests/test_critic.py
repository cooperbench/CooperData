"""Tests for the test-rigor critic LLM stage (4.5e)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from cooperdata.generation.validate import critic as critic_mod
from cooperdata.generation.validate.critic import (
    CriticClaim,
    _build_user_message,
    _parse_response,
    critique_tests,
)

# ---- pure-function helpers --------------------------------------------------

def test_build_user_message_includes_all_three_inputs():
    m = _build_user_message("MD\n", "FP\n", "TP\n")
    assert "## feature.md" in m
    assert "## feature.patch" in m
    assert "## tests.patch" in m
    assert "MD" in m and "FP" in m and "TP" in m


def test_build_user_message_handles_empty():
    """Empty inputs are signalled clearly so the model knows what's missing."""
    m = _build_user_message("", "", "")
    assert "(no feature.md)" in m


def test_parse_response_well_formed_json():
    raw = (
        '{"claims":[{"claim_from_md":"x defaults to false",'
        '"is_pinned":false,"evidence":"none","missing_test":"need test"}],'
        '"summary":{"claims_total":1,"claims_pinned":0,"claims_unpinned":1}}'
    )
    claims, summary = _parse_response(raw)
    assert claims == [
        CriticClaim(claim_from_md="x defaults to false", is_pinned=False,
                    evidence="none", missing_test="need test"),
    ]
    assert summary["claims_unpinned"] == 1


def test_parse_response_recovers_from_fenced_output():
    """Some models wrap JSON in markdown fences; we should still parse."""
    raw = "```json\n" + '{"claims":[],"summary":{"claims_total":0}}' + "\n```"
    claims, summary = _parse_response(raw)
    assert claims == []
    assert summary["claims_total"] == 0


def test_parse_response_raises_on_garbage():
    with pytest.raises(Exception):
        _parse_response("totally not json at all")


# ---- critique_tests with mocked litellm ------------------------------------

def _fake_response(content: str, *, cost: float = 0.001):
    """Build a SimpleNamespace mimicking litellm's response object."""
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        _hidden_params={"response_cost": cost},
    )


def test_critique_short_circuits_on_empty_tests():
    r = critique_tests("md", "fp", "")
    assert r.error == "tests.patch is empty"
    assert r.claims == []


def test_critique_short_circuits_on_empty_md():
    r = critique_tests("", "fp", "tp")
    assert r.error == "feature.md is empty"


def test_critique_happy_path(monkeypatch):
    raw = (
        '{"claims":['
        '{"claim_from_md":"X is on by default","is_pinned":true,'
        '"evidence":"test_default","missing_test":""},'
        '{"claim_from_md":"flag=False keeps prior behaviour","is_pinned":false,'
        '"evidence":"none","missing_test":"need test that asserts old path"}'
        '],"summary":{"claims_total":2,"claims_pinned":1,"claims_unpinned":1}}'
    )

    def fake_completion(**kwargs):
        # Sanity: the prompt should contain all three blocks.
        msgs = kwargs["messages"]
        assert msgs[0]["role"] == "system"
        assert "feature.md" in msgs[1]["content"]
        return _fake_response(raw, cost=0.0007)

    monkeypatch.setattr(critic_mod, "litellm",
                        SimpleNamespace(completion=fake_completion),
                        raising=False)
    # Also override the local-import path used inside critique_tests
    import sys
    fake_litellm = SimpleNamespace(completion=fake_completion)
    monkeypatch.setitem(sys.modules, "litellm", fake_litellm)

    r = critique_tests("md", "fp", "tp")
    assert r.error is None
    assert r.claims_total == 2
    assert r.claims_pinned == 1
    assert r.claims_unpinned == 1
    assert r.has_unpinned is True
    assert r.cost == pytest.approx(0.0007)
    assert r.claims[1].claim_from_md == "flag=False keeps prior behaviour"


def test_critique_handles_llm_exception(monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("network down")

    import sys
    monkeypatch.setitem(sys.modules, "litellm",
                        SimpleNamespace(completion=boom))
    r = critique_tests("md", "fp", "tp")
    assert r.error is not None
    assert "network down" in r.error
    assert r.claims == []


def test_critique_handles_unparseable_response(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "litellm",
                        SimpleNamespace(completion=lambda **_: _fake_response("not json")))
    r = critique_tests("md", "fp", "tp")
    assert r.error is not None
    assert r.error.startswith("parse_error")


def test_critique_recomputes_summary_when_missing(monkeypatch):
    """If the model omits the summary block, we count claims ourselves."""
    raw = '{"claims":[{"claim_from_md":"a","is_pinned":true},{"claim_from_md":"b","is_pinned":false}]}'
    import sys
    monkeypatch.setitem(sys.modules, "litellm",
                        SimpleNamespace(completion=lambda **_: _fake_response(raw)))
    r = critique_tests("md", "fp", "tp")
    assert r.error is None
    assert r.claims_total == 2
    assert r.claims_pinned == 1
    assert r.claims_unpinned == 1
