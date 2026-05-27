"""Tests for the cooperbench team-harness → coop converter.

No network, no real run logs needed: we synthesize the on-disk shape a
cooperbench team run produces (result.json + eval.json + tasks.json +
task_log.json + agent{N}_full_traj.json) under a tmp_path, then assert
the converter writes the coop layout introduced by the SWE-chat
converter (PR #98) with lead → agent1, member → agent2, the
task-log-derived conversation, and the held-out-tests grading.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cooperdata.cooperation.ingest import convert_team as ct

# ---- fixtures ----------------------------------------------------------------


def _result(**over: Any) -> dict[str, Any]:
    base = {
        "repo": "acme_widget_task",
        "task_id": 42,
        "features": [1, 3],
        "setting": "team",
        "run_id": "abcd1234",
        "run_name": "src-run",
        "agent_framework": "mini_swe_agent_v2",
        "model": "openai/Qwen/Qwen3.5-9B",
        "started_at": "2026-05-26T20:00:00",
        "ended_at": "2026-05-26T20:07:00",
        "duration_seconds": 420.0,
        "lead_agent": "agent1",
        "agents": {
            "agent1": {
                "feature_id": 1,
                "team_role": "lead",
                "status": "Submitted",
                "cost": 0.0,
                "steps": 50,
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "cache_write_tokens": 0,
                "patch_lines": 30,
                "error": None,
            },
            "agent2": {
                "feature_id": 3,
                "team_role": "member",
                "status": "Submitted",
                "cost": 0.0,
                "steps": 40,
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "cache_write_tokens": 0,
                "patch_lines": 20,
                "error": None,
            },
        },
        "total_cost": 0.0,
        "total_steps": 90,
        "messages_sent": 0,
        "metrics": {
            "tasks_total": 3,
            "tasks_done": 2,
            "claims_per_agent": {"agent2": 1},
            "updates_per_agent": {"agent2": 2},
        },
        "team_features": {
            "task_list": True,
            "scratchpad": True,
            "mcp": True,
            "auto_refresh": True,
            "protocol": False,
        },
        "log_dir": "logs/src-run/team/acme_widget_task/42/f1_f3",
    }
    base.update(over)
    return base


def _eval(**over: Any) -> dict[str, Any]:
    base = {
        "repo": "acme_widget_task",
        "task_id": 42,
        "features": [1, 3],
        "setting": "coop",
        "apply_status": {"agent1": "applied", "agent2": "applied"},
        "merge": {"status": "clean", "strategy": "naive", "diff": "diff --git a/x b/x\n@@ ..."},
        "feature1": {"feature_id": 1, "passed": True, "tests_passed": 4, "tests_failed": 0},
        "feature2": {"feature_id": 3, "passed": True, "tests_passed": 3, "tests_failed": 0},
        "both_passed": True,
        "error": None,
        "evaluated_at": "2026-05-26T20:07:00",
    }
    base.update(over)
    return base


def _tasks() -> list[dict[str, Any]]:
    return [
        {
            "id": "t-lead",
            "title": "Lead-only: integrate and submit feature 1",
            "owner": "agent1",
            "status": "open",
            "created_by": "bench-runner",
            "created_at": 1779800000.0,
            "metadata": {"feature_id": 1, "assigned_to": "agent1", "lead_task": True},
        },
        {
            "id": "t-member",
            "title": "Implement feature 3",
            "owner": "agent2",
            "status": "done",
            "created_by": "bench-runner",
            "created_at": 1779800000.0,
            "last_note": "patch ready at /workspace/shared/agent2.patch",
            "metadata": {"feature_id": 3, "assigned_to": "agent2"},
        },
    ]


def _task_log() -> list[dict[str, Any]]:
    return [
        {"kind": "create", "task_id": "t-member", "by": "bench-runner", "title": "Implement feature 3", "ts": 1779800000.0},
        {"kind": "create", "task_id": "t-lead", "by": "bench-runner", "title": "Lead-only: integrate", "ts": 1779800000.5},
        {"kind": "claim", "task_id": "t-member", "by": "agent2", "ts": 1779800005.0},
        {
            "kind": "update",
            "task_id": "t-member",
            "by": "agent2",
            "status": "done",
            "note": "octal_str added",
            "ts": 1779800060.0,
        },
    ]


def _full_traj(*, with_coop_send: bool = False) -> dict[str, Any]:
    """Minimal mini_swe full-trajectory shape with two solver segments."""
    seg1 = {
        "kind": "solver",
        "messages": [
            {"role": "system", "content": "You are an engineer."},
            {"role": "user", "content": "Implement feature."},
            {
                "role": "assistant",
                "content": "ok",
                "extra": {"timestamp": 1779800010.0},
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "bash", "arguments": json.dumps({"command": "ls"})}}
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "file1\nfile2"},
        ],
    }
    seg2_summary = {"kind": "summarizer", "messages": [{"role": "system", "content": "summary"}]}
    seg3_msgs: list[dict[str, Any]] = [
        {"role": "system", "content": "You are an engineer."},  # dropped on flatten
        {
            "role": "assistant",
            "content": "now coordinate",
            "extra": {"timestamp": 1779800020.0},
        },
    ]
    if with_coop_send:
        seg3_msgs.append(
            {
                "role": "assistant",
                "content": "send",
                "extra": {"timestamp": 1779800025.0},
                "tool_calls": [
                    {
                        "id": "c2",
                        "type": "function",
                        "function": {
                            "name": "bash",
                            "arguments": json.dumps({"command": 'coop-send --to agent1 -m "patch ready"'}),
                        },
                    }
                ],
            }
        )
    seg3 = {"kind": "solver", "messages": seg3_msgs}
    return {
        "trajectory_format": "mini-swe-agent-1.1",
        "info": {"model_stats": {"instance_cost": 0.0, "api_calls": 7}, "exit_status": "Submitted"},
        "messages": seg3_msgs,
        "segments": [seg1, seg2_summary, seg3],
    }


def _write_team_pair(root: Path, *, with_coop_send: bool = False) -> Path:
    """Lay down a full team pair directory on disk and return its path."""
    pair_dir = root / "team" / "acme_widget_task" / "42" / "f1_f3"
    pair_dir.mkdir(parents=True)
    (pair_dir / "result.json").write_text(json.dumps(_result()))
    (pair_dir / "eval.json").write_text(json.dumps(_eval()))
    (pair_dir / "tasks.json").write_text(json.dumps(_tasks()))
    (pair_dir / "task_log.json").write_text(json.dumps(_task_log()))
    (pair_dir / "agent1.patch").write_text("--- lead diff ---\n")
    (pair_dir / "agent3.patch").write_text("--- member diff ---\n")
    (pair_dir / "agent1_full_traj.json").write_text(json.dumps(_full_traj(with_coop_send=with_coop_send)))
    (pair_dir / "agent2_full_traj.json").write_text(json.dumps(_full_traj()))
    # Run-level
    (root / "config.json").write_text(
        json.dumps({"run_name": "src-run", "agent_framework": "mini_swe_agent_v2", "model": "openai/Qwen/Qwen3.5-9B"})
    )
    (root / "summary.json").write_text(json.dumps({"run_name": "src-run", "pass_rate": 1.0}))
    return pair_dir


# ---- pure-builder tests -----------------------------------------------------


def test_agent_index_assigns_lead_to_agent1():
    role = ct.agent_index_by_role(_result())
    assert role == {"agent1": 1, "agent2": 2}


def test_agent_index_falls_back_to_sort_when_no_lead():
    r = _result()
    r["lead_agent"] = None
    role = ct.agent_index_by_role(r)
    assert role == {"agent1": 1, "agent2": 2}


def test_agent_index_returns_empty_for_three_agents():
    r = _result()
    r["agents"]["agent3"] = {"feature_id": 5, "team_role": "member", "status": "Submitted", "steps": 10}
    r["lead_agent"] = None
    assert ct.agent_index_by_role(r) == {}


def test_flatten_messages_concatenates_solver_segments_only():
    msgs = ct.flatten_messages(_full_traj())
    # seg1 has 4 msgs, seg3 (after dropping its system) has 1 → 5 total.
    assert len(msgs) == 5
    assert [m["role"] for m in msgs[:2]] == ["system", "user"]
    # No summarizer system message slipped in.
    assert sum(1 for m in msgs if m["role"] == "system") == 1


def test_flatten_messages_falls_back_when_no_segments():
    plain = {"messages": [{"role": "user", "content": "hi"}]}
    assert ct.flatten_messages(plain) == [{"role": "user", "content": "hi"}]


def test_extract_coop_sends_pulls_messages_from_bash():
    traj = _full_traj(with_coop_send=True)
    sends = ct.extract_coop_sends(traj, from_agent="agent2")
    assert len(sends) == 1
    assert sends[0]["from"] == "agent2"
    assert sends[0]["to"] == "agent1"
    assert sends[0]["message"] == "patch ready"
    assert sends[0]["channel"] == "coop-cli"
    assert sends[0]["kind"] == "send"


def test_extract_coop_sends_empty_when_no_invocations():
    assert ct.extract_coop_sends(_full_traj(), from_agent="agent2") == []


def test_conversation_from_task_log_typed_events():
    role = {"agent1": 1, "agent2": 2}
    convo = ct.conversation_from_task_log(_task_log(), _tasks(), role)
    # 2 creates + 1 claim + 1 update = 4 entries (sorted by caller separately).
    assert len(convo) == 4
    kinds = [c["kind"] for c in convo]
    assert kinds == ["create", "create", "claim", "update"]
    # The member's claim/update target the lead.
    claim = next(c for c in convo if c["kind"] == "claim")
    assert claim["from"] == "agent2" and claim["to"] == "agent1"
    assert "octal_str added" in next(c for c in convo if c["kind"] == "update")["message"]


# ---- end-to-end pair conversion --------------------------------------------


def test_write_pair_emits_coop_layout(tmp_path: Path):
    src_run = tmp_path / "logs" / "src-run"
    src_run.mkdir(parents=True)
    pair_dir = _write_team_pair(src_run, with_coop_send=True)
    out = tmp_path / "out"

    row = ct.write_pair(pair_dir, out, "src-run", source_run_name="src-run")
    assert row is not None
    assert row["eval"] == "pass"

    coop_dir = out / "src-run" / "coop" / "acme_widget_task" / "42" / "f1_f3"
    for name in ("agent1_traj.json", "agent2_traj.json", "agent1.patch", "agent2.patch",
                 "conversation.json", "result.json", "eval.json", "metadata.json"):
        assert (coop_dir / name).exists(), f"missing {name}"

    # Lead → agent1, with the lead's source feature_id (1) preserved on disk.
    a1 = json.loads((coop_dir / "agent1_traj.json").read_text())
    assert a1["agent_id"] == "agent1"
    assert a1["feature_id"] == 1
    assert a1["team"]["team_role"] == "lead"
    assert a1["team"]["source_agent_id"] == "agent1"
    # mini_swe segments preserved losslessly.
    assert a1["mini_swe_segments"] is not None
    assert a1["mini_swe_trajectory_format"] == "mini-swe-agent-1.1"

    # Member's source feature was 3; on disk the patch was agent3.patch.
    assert (coop_dir / "agent2.patch").read_text() == "--- member diff ---\n"
    assert (coop_dir / "agent1.patch").read_text() == "--- lead diff ---\n"

    convo = json.loads((coop_dir / "conversation.json").read_text())
    # 4 task-log events + 1 coop-send extracted from agent1's bash.
    assert len(convo) == 5
    channels = {c["channel"] for c in convo}
    assert channels == {"task-log", "coop-cli"}
    # Sorted by timestamp.
    ts = [c["timestamp"] for c in convo if c["timestamp"]]
    assert ts == sorted(ts)


def test_write_pair_eval_verified_only_on_positive_outcome(tmp_path: Path):
    """``verified: true`` flags a positive outcome — NOT just that tests ran.

    A passing trajectory gets ``verified: true``; a failing trajectory gets
    ``verified: false`` even though cooperbench DID run held-out tests for
    both. Downstream filters then treat verified-positive trajectories as
    the headline-success subset.
    """
    # Passing pair → verified: True.
    pass_run = tmp_path / "pass-run"
    pass_run.mkdir(parents=True)
    pair_dir = _write_team_pair(pass_run)
    ct.write_pair(pair_dir, tmp_path / "pass-out", "pass-run", source_run_name="pass-run")
    ev = json.loads((tmp_path / "pass-out" / "pass-run" / "coop" / "acme_widget_task" / "42" / "f1_f3" / "eval.json").read_text())
    assert ev["verified"] is True
    assert ev["correct"] is True
    assert ev["eval_source"] == "cooperbench_held_out_tests"

    # Failing pair (both_passed=False) → verified: False, eval_source still
    # records the grading method we attempted.
    fail_run = tmp_path / "fail-run"
    fail_run.mkdir(parents=True)
    pair_dir = _write_team_pair(fail_run)
    eval_doc = json.loads((pair_dir / "eval.json").read_text())
    eval_doc["both_passed"] = False
    eval_doc["feature1"]["passed"] = False
    eval_doc["apply_status"] = {"agent1": "applied", "agent2": "failed"}
    (pair_dir / "eval.json").write_text(json.dumps(eval_doc))
    ct.write_pair(pair_dir, tmp_path / "fail-out", "fail-run", source_run_name="fail-run")
    ev = json.loads((tmp_path / "fail-out" / "fail-run" / "coop" / "acme_widget_task" / "42" / "f1_f3" / "eval.json").read_text())
    assert ev["verified"] is False
    assert ev["correct"] is False
    assert ev["eval"] == "fail"
    assert ev["eval_source"] == "cooperbench_held_out_tests"


def test_write_pair_skips_non_two_agent(tmp_path: Path, caplog):
    src_run = tmp_path / "logs" / "src-run"
    src_run.mkdir(parents=True)
    pair_dir = _write_team_pair(src_run)
    # Mutate the on-disk result to look like a 3-agent run.
    r = json.loads((pair_dir / "result.json").read_text())
    r["agents"]["agent3"] = {"feature_id": 5, "team_role": "member", "status": "Submitted", "steps": 5}
    (pair_dir / "result.json").write_text(json.dumps(r))

    with caplog.at_level("WARNING"):
        out = ct.write_pair(pair_dir, tmp_path / "out", "src-run", source_run_name="src-run")
    assert out is None
    assert any("2-agent" in rec.message for rec in caplog.records)


def test_convert_run_writes_run_level_files(tmp_path: Path):
    src_run = tmp_path / "logs" / "src-run"
    src_run.mkdir(parents=True)
    _write_team_pair(src_run)
    out = tmp_path / "out"

    res = ct.convert_run(src_run, out, run_name="renamed-run")
    assert res["pass_rate"] == 1.0
    assert len(res["rows"]) == 1

    cfg = json.loads((out / "renamed-run" / "config.json").read_text())
    assert cfg["setting"] == "coop"
    assert cfg["source"] == "cooperbench-team"
    assert cfg["source_run"] == "src-run"
    assert cfg["total_tasks"] == 1

    summ = json.loads((out / "renamed-run" / "summary.json").read_text())
    assert summ["pass_rate"] == 1.0
    assert summ["completed"] == 1
    assert summ["results"][0]["eval"] == "pass"


def test_output_json_is_strict_valid(tmp_path: Path):
    src_run = tmp_path / "logs" / "src-run"
    src_run.mkdir(parents=True)
    _write_team_pair(src_run, with_coop_send=True)
    out = tmp_path / "out"
    ct.convert_run(src_run, out)

    # Every emitted JSON file must round-trip.
    for p in (out / "src-run").rglob("*.json"):
        json.loads(p.read_text())


def test_convert_run_missing_team_dir_errors(tmp_path: Path):
    src_run = tmp_path / "no-team"
    src_run.mkdir()
    with pytest.raises(SystemExit):
        ct.convert_run(src_run, tmp_path / "out")


def test_multiple_source_pairs_do_not_collide(tmp_path: Path):
    """A single (repo, task_id) can have many feature pairs (f1_f3,
    f1_f4, f2_f3, …) — each must land in its own output dir keyed by
    the SOURCE feature ids. Earlier converter versions hard-coded
    ``f1_f2`` and silently overwrote sibling pairs."""
    src_run = tmp_path / "logs" / "multi-pair"
    src_run.mkdir(parents=True)
    for f_member in (3, 4, 5):  # 3 sibling pairs under the same task_id
        r = _result()
        r["features"] = [1, f_member]
        r["agents"]["agent2"]["feature_id"] = f_member
        pair_dir = src_run / "team" / "acme_widget_task" / "42" / f"f1_f{f_member}"
        pair_dir.mkdir(parents=True)
        (pair_dir / "result.json").write_text(json.dumps(r))
        (pair_dir / "eval.json").write_text(json.dumps(_eval()))
        (pair_dir / "tasks.json").write_text(json.dumps(_tasks()))
        (pair_dir / "task_log.json").write_text(json.dumps(_task_log()))
        (pair_dir / "agent1.patch").write_text(f"lead diff for f1_f{f_member}\n")
        (pair_dir / f"agent{f_member}.patch").write_text(f"member diff for f1_f{f_member}\n")
        (pair_dir / "agent1_full_traj.json").write_text(json.dumps(_full_traj()))
        (pair_dir / "agent2_full_traj.json").write_text(json.dumps(_full_traj()))
    out = tmp_path / "out"
    res = ct.convert_run(src_run, out)
    assert len(res["rows"]) == 3

    coop_root = out / "multi-pair" / "coop" / "acme_widget_task" / "42"
    dirs = sorted(d.name for d in coop_root.iterdir() if d.is_dir())
    assert dirs == ["f1_f3", "f1_f4", "f1_f5"]
    for f_member in (3, 4, 5):
        patch = (coop_root / f"f1_f{f_member}" / "agent2.patch").read_text()
        assert f"f1_f{f_member}" in patch


def test_codex_shape_with_sent_jsonl_and_plain_traj(tmp_path: Path):
    """Codex / claude-code pairs only write ``<agent>_traj.json`` (no
    segmented ``_full_traj``) and route inter-agent messaging through a
    structured ``<agent>_sent.jsonl`` file. The converter must handle
    both: read messages from the plain envelope, and fold sent.jsonl
    lines into the rebuilt conversation with coop-slot ids on both ends.
    """
    src_run = tmp_path / "logs" / "codex-run"
    src_run.mkdir(parents=True)
    pair_dir = src_run / "team" / "acme_widget_task" / "42" / "f1_f3"
    pair_dir.mkdir(parents=True)
    (pair_dir / "result.json").write_text(json.dumps(_result()))
    (pair_dir / "eval.json").write_text(json.dumps(_eval()))
    (pair_dir / "tasks.json").write_text(json.dumps(_tasks()))
    (pair_dir / "task_log.json").write_text(json.dumps(_task_log()))
    (pair_dir / "agent1.patch").write_text("--- lead diff ---\n")
    (pair_dir / "agent3.patch").write_text("--- member diff ---\n")
    # Plain (non-segmented) envelope — what codex actually writes.
    plain_envelope = {
        "repo": "acme_widget_task",
        "task_id": 42,
        "feature_id": 1,
        "agent_id": "agent1",
        "model": "gpt-5.5-hao",
        "status": "Submitted",
        "cost": 0.0,
        "steps": 0,
        "messages": [{"role": "assistant", "content": "agent1 done."}],
    }
    (pair_dir / "agent1_traj.json").write_text(json.dumps(plain_envelope))
    (pair_dir / "agent2_traj.json").write_text(json.dumps({**plain_envelope, "feature_id": 3, "agent_id": "agent2"}))
    # Structured send log: agent2 → agent1 (source-side ids).
    (pair_dir / "agent2_sent.jsonl").write_text(
        json.dumps(
            {
                "from": "agent2",
                "to": "agent1",
                "content": "patch ready at /workspace/shared/agent2.patch",
                "timestamp": 1779800030.0,
                "timestamp_iso": "2026-05-26T20:00:30+00:00",
            }
        )
        + "\n"
    )

    out = tmp_path / "out"
    row = ct.write_pair(pair_dir, out, "codex-run", source_run_name="codex-run")
    assert row is not None

    coop_dir = out / "codex-run" / "coop" / "acme_widget_task" / "42" / "f1_f3"
    a1 = json.loads((coop_dir / "agent1_traj.json").read_text())
    assert a1["messages"] == [{"role": "assistant", "content": "agent1 done."}]
    convo = json.loads((coop_dir / "conversation.json").read_text())
    sent = [c for c in convo if c["channel"] == "sent-log"]
    assert len(sent) == 1
    # source-side "agent2 → agent1" maps to coop "agent2 → agent1"; the
    # mapping happens to be identity here because lead has source-id
    # "agent1" too. Either way the ``to`` field is a coop slot, not a
    # raw source id.
    assert sent[0]["from"] == "agent2"
    assert sent[0]["to"] == "agent1"
    assert "patch ready" in sent[0]["message"]
