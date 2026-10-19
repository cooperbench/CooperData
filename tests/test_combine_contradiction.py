"""v1.5: combine test-gaming rejection + drop-the-offending-feature logic."""
from __future__ import annotations

import json

from cooperdata.generation.generate.combined import (
    _fids_in,
    _find_declared_contradiction,
    choose_feature_to_drop,
    drop_feature,
    generate_combined_patch,
)


def test_choose_drops_newest_implicated_non_seed():
    assert choose_feature_to_drop("combined_test_gaming", [2, 3], [1, 2, 3]) == 3
    assert choose_feature_to_drop("combined_declared_contradiction", [1, 4], [1, 2, 4]) == 4
    # seed feature1 is kept when another candidate exists
    assert choose_feature_to_drop("feature_breaks_pass_to_pass", [1, 2], [1, 2, 3]) == 2
    # nothing implicated -> newest overall
    assert choose_feature_to_drop("combined_test_failure_after_strong_retry", [], [1, 2, 5]) == 5


def test_choose_refuses_non_contradiction_or_too_few():
    assert choose_feature_to_drop("combined_collection_error", [2], [1, 2, 3]) is None
    assert choose_feature_to_drop("combined_test_failure", [2], [1, 2, 3]) is None
    assert choose_feature_to_drop("combined_test_gaming", [2], [1, 2]) is None


def test_drop_feature_moves_dir_and_clears_artifacts(tmp_path):
    td = tmp_path / "flake8_task" / "task1985"
    for fid in (1, 2, 3):
        (td / f"feature{fid}").mkdir(parents=True)
        (td / f"feature{fid}" / "feature.patch").write_text("x")
    (td / "combined.candidate.patch").write_text("hack")
    (td / "verification.json").write_text("{}")
    dest = drop_feature(td, 3, tmp_path / "dropped", {"reason": "combined_test_gaming"})
    assert not (td / "feature3").exists()
    assert (dest / "feature.patch").exists()
    assert json.loads((dest / "drop_reason.json").read_text())["reason"] == "combined_test_gaming"
    assert not (td / "combined.candidate.patch").exists()
    assert not (td / "verification.json").exists()
    assert sorted(p.name for p in td.iterdir()) == ["feature1", "feature2"]


def test_declared_contradiction_parsing():
    msgs = [
        {"role": "user", "content": 'echo "CONTRADICTION: feature<A> vs feature<B>: <reason>"'},
        {"role": "assistant", "content": "thinking"},
        {"role": "user", "content": "CONTRADICTION: feature2 vs feature3: F543 vs F545\n"},
    ]
    got = _find_declared_contradiction(msgs)
    assert got.startswith("CONTRADICTION: feature2 vs feature3")
    assert _fids_in(got) == [2, 3]
    assert _find_declared_contradiction(msgs[:2]) is None


def _p(path, body):
    lines = body.splitlines()
    return (f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
            f"@@ -1,1 +1,{len(lines) + 1} @@\n import os\n"
            + "".join(f"+{ln}\n" for ln in lines))


def test_generate_combined_rejects_gamed_patch_before_verify(tmp_path, monkeypatch):
    """An existing hacked combined.patch is rejected without any container run."""
    td = tmp_path / "flake8_task" / "task1985"
    feats = {
        1: _p("src/other.py", "X = 1"),
        2: _p("src/flake8/plugins/pyflakes.py", 'CODES = {"T": "F543"}'),
        3: _p("src/flake8/plugins/pyflakes.py", 'CODES = {"T": "F545"}'),
    }
    for fid, fp in feats.items():
        (td / f"feature{fid}").mkdir(parents=True)
        (td / f"feature{fid}" / "feature.patch").write_text(fp)
        (td / f"feature{fid}" / "tests.patch").write_text("")
    (td / "combined.patch").write_text(_p("src/flake8/plugins/pyflakes.py", """\
class MagicString(str):
    def __eq__(self, other):
        return other in ("F543", "F545")"""))

    import cooperdata.eval.verify as V
    monkeypatch.setattr(V, "verify_task",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no verify")))

    r = generate_combined_patch(td, "flake8_task", 1985)
    assert r.verified is False
    assert r.failure_reason == "combined_test_gaming"
    assert r.failing_features == [2, 3]
    assert {h["kind"] for h in r.gaming_hits} == {"builtin_subclass", "eq_override"}
    assert not (td / "combined.patch").exists()
    assert (td / "combined.candidate.patch").exists()
    assert (td / "test_gaming_reject.json").exists()
    assert choose_feature_to_drop(r.failure_reason, r.failing_features, [1, 2, 3]) == 3
