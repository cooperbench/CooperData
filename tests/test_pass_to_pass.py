"""v1.5: pass-to-pass check on gold (base vs base+feature) — no Docker."""
from __future__ import annotations

import json

import pytest

import cooperdata.eval.verify as V


@pytest.fixture(autouse=True)
def _clear_baseline_cache():
    V._BASELINE_CACHE.clear()
    yield
    V._BASELINE_CACHE.clear()


BASE = {
    "tests/test_arrow.py::test_utcnow": "PASSED",
    "tests/test_arrow.py::test_now": "PASSED",
    "tests/test_arrow.py::test_flaky": "PASSED",
    "tests/test_arrow.py::test_already_broken": "FAILED",
    "tests/test_arrow.py::test_dehumanize_old": "PASSED",
}


def test_regressions_pure():
    after = dict(BASE)
    after["tests/test_arrow.py::test_utcnow"] = "FAILED"            # collateral
    after["tests/test_arrow.py::test_dehumanize_old"] = "FAILED"    # feature's own
    after["tests/test_arrow.py::test_already_broken"] = "FAILED"    # was failing
    after["tests/test_arrow.py::test_new_thing"] = "ERROR"          # wasn't at base
    got = V.pass_to_pass_regressions(BASE, after, ["test_dehumanize_old"])
    assert got == ["tests/test_arrow.py::test_utcnow"]


def test_error_status_counts_as_regression():
    after = dict(BASE, **{"tests/test_arrow.py::test_now": "ERROR"})
    assert V.pass_to_pass_regressions(BASE, after, []) == ["tests/test_arrow.py::test_now"]


def _fake_full_suite(runs):
    """verify_full_suite stub: baseline when no patches, else pop from *runs*."""
    calls = []

    def fake(repo_name, task_id, *, combined_patch=None, patches=None, image=None,
             test_timeout=600):
        calls.append({"combined": combined_patch, "patches": patches})
        if combined_patch is None and not patches:
            return {"exit_code": 1, "statuses": dict(BASE)}
        return runs.pop(0)
    return fake, calls


def test_verify_pass_to_pass_flags_and_flake_guards(monkeypatch):
    broken = dict(BASE, **{
        "tests/test_arrow.py::test_utcnow": "FAILED",
        "tests/test_arrow.py::test_flaky": "FAILED",
    })
    rerun = dict(BASE, **{"tests/test_arrow.py::test_utcnow": "FAILED"})
    fake, calls = _fake_full_suite([
        {"exit_code": 1, "statuses": broken},
        {"exit_code": 1, "statuses": rerun},
    ])
    monkeypatch.setattr(V, "verify_full_suite", fake)
    out = V.verify_pass_to_pass("arrow_task", 1035, "FP", "TP", ["test_dehumanize"])
    assert out["passed"] is False
    assert out["regressed_tests"] == ["tests/test_arrow.py::test_utcnow"]
    assert out["flaky_tests"] == ["tests/test_arrow.py::test_flaky"]
    # feature + tests patches applied, in that order
    assert calls[1]["patches"] == ["FP", "TP"]


def test_verify_pass_to_pass_clean(monkeypatch):
    fake, calls = _fake_full_suite([{"exit_code": 0, "statuses": dict(BASE)}])
    monkeypatch.setattr(V, "verify_full_suite", fake)
    out = V.verify_pass_to_pass("arrow_task", 1, "FP", "TP", [])
    assert out["passed"] is True and out["regressed_tests"] == []
    assert out["baseline_passing_count"] == 4


def test_unknown_when_check_cannot_run(monkeypatch):
    fake, _ = _fake_full_suite([{"error": "container start failed", "statuses": {}}])
    monkeypatch.setattr(V, "verify_full_suite", fake)
    out = V.verify_pass_to_pass("arrow_task", 1, "FP", "TP", [])
    assert out["passed"] is None and "container" in out["error"]


def test_baseline_is_memoised(monkeypatch):
    fake, calls = _fake_full_suite([
        {"exit_code": 0, "statuses": dict(BASE)},
        {"exit_code": 0, "statuses": dict(BASE)},
    ])
    monkeypatch.setattr(V, "verify_full_suite", fake)
    V.verify_pass_to_pass("arrow_task", 1, "A", "B", [])
    V.verify_pass_to_pass("arrow_task", 1, "C", "D", [])
    baseline_calls = [c for c in calls if c["combined"] is None and not c["patches"]]
    assert len(baseline_calls) == 1


def _make_task(tmp_path, n=2):
    td = tmp_path / "arrow_task" / "task1035"
    for fid in range(1, n + 1):
        fd = td / f"feature{fid}"
        fd.mkdir(parents=True)
        (fd / "feature.patch").write_text(f"F{fid}")
        (fd / "tests.patch").write_text(f"T{fid}")
        (fd / "expected_tests.txt").write_text(f"test_f{fid}\n")
    return td


def test_verify_task_invalidates_feature_that_breaks_base(monkeypatch, tmp_path):
    td = _make_task(tmp_path)

    def fake_noop_oracle(repo, tid, fid, fp, tp, **kw):
        return {"feature_id": fid, "expected_tests": kw["expected_tests"],
                "noop": {"parsed": {"statuses": {}}},
                "oracle": {"parsed": {"statuses": {}}}, "verdict": True}

    def fake_full(repo_name, task_id, *, combined_patch=None, patches=None, image=None,
                  test_timeout=600):
        if not patches and combined_patch is None:
            return {"exit_code": 0, "statuses": dict(BASE)}
        if patches and patches[0] == "F2":   # feature2 breaks utcnow
            return {"exit_code": 1, "statuses": dict(
                BASE, **{"tests/test_arrow.py::test_utcnow": "FAILED"})}
        return {"exit_code": 0, "statuses": dict(BASE)}

    monkeypatch.setattr(V, "verify_noop_oracle", fake_noop_oracle)
    monkeypatch.setattr(V, "verify_full_suite", fake_full)
    monkeypatch.setattr(V, "verify_3way_merge",
                        lambda *a, **k: {"pair": [a[2], a[4]], "has_conflict": True})

    report = V.verify_task(td, check_full_suite=True)
    by_fid = {f["feature_id"]: f for f in report["features"]}
    assert by_fid[1]["verdict"] is True
    assert by_fid[1]["pass_to_pass"]["passed"] is True
    assert by_fid[2]["verdict"] is False
    assert by_fid[2]["failure"] == "breaks_pass_to_pass"
    assert by_fid[2]["pass_to_pass"]["regressed_tests"] == ["tests/test_arrow.py::test_utcnow"]
    assert report["summary"]["features_breaking_pass_to_pass"] == [2]
    assert report["summary"]["all_features_valid"] is False
    on_disk = json.loads((td / "verification.json").read_text())
    assert on_disk["features"][1]["pass_to_pass"]["regressed_tests"]


def test_verify_task_touched_files_scope_without_full_suite(monkeypatch, tmp_path):
    td = _make_task(tmp_path)

    def fake_noop_oracle(repo, tid, fid, fp, tp, **kw):
        noop = {"tests/test_x.py::test_old": "PASSED", "tests/test_x.py::test_f2": "FAILED"}
        oracle = dict(noop, **{"tests/test_x.py::test_f2": "PASSED"})
        if fid == 2:
            oracle["tests/test_x.py::test_old"] = "FAILED"
        return {"feature_id": fid, "expected_tests": kw["expected_tests"],
                "noop": {"parsed": {"statuses": noop}},
                "oracle": {"parsed": {"statuses": oracle}}, "verdict": True}

    monkeypatch.setattr(V, "verify_noop_oracle", fake_noop_oracle)
    monkeypatch.setattr(V, "verify_full_suite",
                        lambda *a, **k: pytest.fail("full suite must not run"))
    monkeypatch.setattr(V, "verify_3way_merge",
                        lambda *a, **k: {"pair": [a[2], a[4]], "has_conflict": True})
    report = V.verify_task(td, check_full_suite=False)
    f2 = report["features"][1]
    assert f2["pass_to_pass"]["scope"] == "touched_files"
    assert f2["pass_to_pass"]["regressed_tests"] == ["tests/test_x.py::test_old"]
    assert f2["verdict"] is False
    assert report["features"][0]["verdict"] is True
