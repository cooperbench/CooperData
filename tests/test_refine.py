"""Tests for the refinement MSA module (4.5f)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from cooperdata.generation.generate import refine as refine_mod
from cooperdata.generation.generate.refine import (
    RefinementResult,
    _build_refine_prompt,
    refine_feature_tests,
)

# ---- prompt builder --------------------------------------------------------

def test_prompt_builder_includes_each_gap():
    gaps = [
        {"claim_from_md": "X defaults to false", "missing_test": "Add a default test"},
        {"claim_from_md": "Y raises on None", "missing_test": "Add a None test"},
    ]
    p = _build_refine_prompt("FEATURE_MD", gaps)
    assert "Gap 1" in p and "Gap 2" in p
    assert "X defaults to false" in p
    assert "Add a None test" in p
    assert "ADD tests only" in p
    assert "no-op stub" in p


def test_prompt_builder_handles_empty_gaps():
    p = _build_refine_prompt("MD", [])
    assert "no specific gaps" in p


# ---- RefinementResult ------------------------------------------------------

def test_result_to_dict_round_trip():
    r = RefinementResult(success=True, original_unpinned=5, refined_unpinned=1)
    d = r.to_dict()
    assert d["success"] is True
    assert d["original_unpinned"] == 5
    assert d["refined_unpinned"] == 1
    assert d["final_report"] is None


# ---- refine_feature_tests with mocked deps ---------------------------------

def _install_mocks(
    monkeypatch,
    *,
    extracted_patch: str = "diff --git a/tests/x.py b/tests/x.py\n+++ b/tests/x.py\n+def test_new(): assert True\n",
    verify_passed: bool = True,
    pinned_claims: list[str] | None = None,
    unpinned_claims: list[str] | None = None,
    raise_in_agent: bool = False,
):
    """Patch out heavy dependencies (litellm, docker, MSA, verify, critic).

    ``pinned_claims`` and ``unpinned_claims`` are the verbatim claim_from_md
    texts the post-refinement critic returns -- they drive the new
    "originally-flagged closed" metric.  Defaults: 1 pinned ("c0"), 0
    unpinned, total=1.
    """
    pinned_claims = pinned_claims if pinned_claims is not None else ["c0"]
    unpinned_claims = unpinned_claims if unpinned_claims is not None else []
    # Fake DefaultAgent + DockerEnvironment + LitellmModel modules
    class _FakeAgent:
        cost = 0.0123
        n_calls = 7

        def __init__(self, *a, **k): pass

        def run(self, task=""):
            if raise_in_agent:
                raise RuntimeError("agent boom")
            return {"exit_status": "submitted"}

    class _FakeEnv:
        container_id = "abcdef1234567890"
        config = SimpleNamespace(executable="docker")

        def __init__(self, *a, **k): pass

        def cleanup(self): pass

    class _FakeModel:
        def __init__(self, *a, **k): pass

    monkeypatch.setitem(
        __import__("sys").modules,
        "minisweagent.agents.default",
        SimpleNamespace(DefaultAgent=_FakeAgent),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "minisweagent.environments.docker",
        SimpleNamespace(DockerEnvironment=_FakeEnv),
    )
    monkeypatch.setitem(
        __import__("sys").modules,
        "minisweagent.models.litellm_model",
        SimpleNamespace(LitellmModel=_FakeModel),
    )

    # _preseed_refine_container shells out to docker; stub it.
    monkeypatch.setattr(refine_mod, "_preseed_refine_container",
                        lambda *a, **k: None, raising=True)

    # _extract_refined_tests shells out to docker exec cat; stub it.
    monkeypatch.setattr(refine_mod, "_extract_refined_tests",
                        lambda env: extracted_patch, raising=True)

    # verify_noop_oracle is in cooperdata.eval.verify; stub it via module attr.
    import cooperdata.eval.verify as verify_mod
    monkeypatch.setattr(
        verify_mod, "verify_noop_oracle",
        lambda *a, **k: {"verdict": verify_passed},
        raising=True,
    )

    # critique_tests in validate.critic — stub.  Build per-claim entries
    # that match what _count_originally_flagged_closed iterates over.
    import cooperdata.generation.validate.critic as critic_mod_actual
    claim_objs = (
        [SimpleNamespace(claim_from_md=t, is_pinned=True,
                         evidence="test_x", missing_test="")
         for t in pinned_claims]
        + [SimpleNamespace(claim_from_md=t, is_pinned=False,
                           evidence="none", missing_test=f"add test for {t}")
           for t in unpinned_claims]
    )
    new_total = len(claim_objs)
    new_unpinned = len(unpinned_claims)
    fake_report = SimpleNamespace(
        cost=0.0042,
        error=None,
        claims=claim_objs,
        claims_unpinned=new_unpinned,
        claims_total=new_total,
        to_dict=lambda: {
            "claims": [{"claim_from_md": c.claim_from_md,
                        "is_pinned": c.is_pinned,
                        "evidence": c.evidence,
                        "missing_test": c.missing_test} for c in claim_objs],
            "claims_total": new_total,
            "claims_pinned": new_total - new_unpinned,
            "claims_unpinned": new_unpinned,
            "cost": 0.0042,
        },
    )
    monkeypatch.setattr(
        critic_mod_actual, "critique_tests",
        lambda *a, **k: fake_report,
        raising=True,
    )

    # get_image_name is a util — make it return a stable string
    import cooperdata.utils as utils_mod
    monkeypatch.setattr(utils_mod, "get_image_name",
                        lambda *a, **k: "fake/image:test",
                        raising=True)


def test_no_gaps_short_circuits(tmp_path: Path):
    r = refine_feature_tests(
        tmp_path, "flask_task", 1, 1,
        feature_patch="x", tests_patch="y", feature_md="md", gaps=[],
    )
    assert r.success is False
    assert r.failure_reason == "no_gaps"


def test_happy_path_replaces_tests(monkeypatch, tmp_path: Path):
    """5 gaps → refinement closes 4 of them → success (majority threshold)."""
    _install_mocks(
        monkeypatch,
        pinned_claims=["c0", "c1", "c2", "c3"],   # 4 of 5 gaps closed
        unpinned_claims=["c4"],                   # 1 still open
    )
    gaps = [{"claim_from_md": f"c{i}", "missing_test": f"m{i}"} for i in range(5)]

    r = refine_feature_tests(
        tmp_path, "flask_task", 5917, 2,
        feature_patch="FP", tests_patch="TP_orig", feature_md="MD",
        gaps=gaps,
    )
    assert r.success is True
    assert r.original_unpinned == 5
    assert r.refined_unpinned == 1
    assert r.originally_flagged_closed == 4
    assert r.failure_reason is None
    assert r.refined_tests_patch.startswith("diff --git")
    assert r.final_report is not None
    assert r.agent_cost > 0


def test_majority_close_succeeds(monkeypatch, tmp_path: Path):
    """3 gaps → 2 closed → success (PR analysis case from refine_log review)."""
    _install_mocks(
        monkeypatch,
        # The critic's re-grade flags one *original* gap as still unpinned,
        # plus a different claim that wasn't in the original gap list.
        pinned_claims=["c0", "c2"],
        unpinned_claims=["c1", "unrelated"],
    )
    gaps = [
        {"claim_from_md": "c0", "missing_test": "m0"},
        {"claim_from_md": "c1", "missing_test": "m1"},
        {"claim_from_md": "c2", "missing_test": "m2"},
    ]

    r = refine_feature_tests(
        tmp_path, "flask_task", 1, 1,
        feature_patch="FP", tests_patch="TP", feature_md="MD",
        gaps=gaps,
    )
    assert r.success is True
    assert r.originally_flagged_closed == 2
    # The total unpinned in the re-grade is 2 (c1 + unrelated) -- i.e.
    # the SAME count as the original 3 became 2, but using count alone we'd
    # have said "improved" only because total dropped.  The new metric is
    # measuring the targeted closure, not the total drop.


def test_external_verify_fail_keeps_original(monkeypatch, tmp_path: Path):
    """Refined tests pass agent's validate but fail external verify_noop_oracle."""
    _install_mocks(monkeypatch, verify_passed=False)
    gaps = [{"claim_from_md": "c", "missing_test": "m"}]

    r = refine_feature_tests(
        tmp_path, "flask_task", 1, 1,
        feature_patch="fp", tests_patch="tp", feature_md="md", gaps=gaps,
    )
    assert r.success is False
    assert r.failure_reason == "external_verify_failed"
    # We still got the refined patch out (caller can inspect)
    assert r.refined_tests_patch != ""


def test_critic_no_improvement_keeps_original(monkeypatch, tmp_path: Path):
    """Refined tests pass verify but NONE of the originally-flagged claims got closed.

    The critic's re-grade may have pinned other claims, but if the targeted
    gaps stay open, refinement counts as a failure.
    """
    _install_mocks(
        monkeypatch,
        pinned_claims=["unrelated_other"],   # 0 of the original gaps closed
        unpinned_claims=["a", "b"],
    )
    gaps = [{"claim_from_md": "a", "missing_test": "x"},
            {"claim_from_md": "b", "missing_test": "y"}]

    r = refine_feature_tests(
        tmp_path, "flask_task", 1, 1,
        feature_patch="fp", tests_patch="tp", feature_md="md", gaps=gaps,
    )
    assert r.success is False
    assert r.failure_reason == "no_improvement"
    assert r.original_unpinned == 2
    assert r.originally_flagged_closed == 0


def test_minority_close_fails(monkeypatch, tmp_path: Path):
    """3 gaps → only 1 closed → still considered failure (majority not met)."""
    _install_mocks(
        monkeypatch,
        pinned_claims=["c0"],            # only 1 of 3 closed
        unpinned_claims=["c1", "c2"],
    )
    gaps = [{"claim_from_md": f"c{i}", "missing_test": f"m{i}"} for i in range(3)]

    r = refine_feature_tests(
        tmp_path, "flask_task", 1, 1,
        feature_patch="FP", tests_patch="TP", feature_md="MD",
        gaps=gaps,
    )
    assert r.success is False
    assert r.failure_reason == "no_improvement"
    assert r.originally_flagged_closed == 1


def test_agent_exception_returns_failure(monkeypatch, tmp_path: Path):
    _install_mocks(monkeypatch, raise_in_agent=True)
    gaps = [{"claim_from_md": "c", "missing_test": "m"}]

    r = refine_feature_tests(
        tmp_path, "flask_task", 1, 1,
        feature_patch="fp", tests_patch="tp", feature_md="md", gaps=gaps,
    )
    assert r.success is False
    assert r.failure_reason == "agent_error"
    assert r.error is not None


def test_no_refined_patch_returns_failure(monkeypatch, tmp_path: Path):
    """Agent ran but produced an empty candidate_tests.patch."""
    _install_mocks(monkeypatch, extracted_patch="")
    gaps = [{"claim_from_md": "c", "missing_test": "m"}]

    r = refine_feature_tests(
        tmp_path, "flask_task", 1, 1,
        feature_patch="fp", tests_patch="tp", feature_md="md", gaps=gaps,
    )
    assert r.success is False
    assert r.failure_reason == "no_refined_tests"
