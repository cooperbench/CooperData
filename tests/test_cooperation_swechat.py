"""Tests for the SWE-chat → cooperbench coop-run converter.

No network: we feed synthetic ``sessions`` + ``conversations`` rows (the
same dict shape duckdb returns) to the pure builders and assert the run
encodes the human↔AI messaging model and writes the cooperbench coop
layout. A network-gated test at the bottom converts one real session
when HF_TOKEN is present.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

from cooperdata.cooperation.ingest import convert_swechat as cs
from cooperdata.cooperation.task import CoopTask

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


# ---- fixtures ----------------------------------------------------------------

def _session(**over):
    base = {
        "session_id": "sess-abc-123",
        "repo_id": "acme/widget",
        "branch": "main",
        "agent": "Claude Code",
        "model": "claude-opus-4-6",
        "strategy": "manual-commit",
        "cli_version": "2.1.79",
        "files_touched": ["a.py", "b.py"],
        "files_touched_count": 2,
        "turn_count": 4,
        "prompt_count": 2,
        "tool_call_count": 3,
        "agent_percentage": 88.0,
        "session_success": 95.0,
        "user_persona": "Vague Requester",
        "input_tokens": 1000,
        "output_tokens": 500,
        "duration_seconds": 120.0,
        "created_at": "2026-03-02T20:40:02",
        "canonical_checkpoint_pk": "acme/widget#deadbeef",
    }
    base.update(over)
    return base


def _turn(n, turn_type, role, content="", **over):
    row = {c: None for c in cs._TURN_COLS}
    row.update(
        turn_number=n, turn_type=turn_type, role=role, content=content,
        is_conversational=turn_type in ("user_prompt", "assistant_response"),
        timestamp=f"2026-03-02T20:{40 + n:02d}:00",
    )
    row.update(over)
    return row


def _session_turns():
    """human asks → AI thinks/tools → AI replies → human asks again → AI replies."""
    return [
        _turn(0, "file_snapshot", "metadata", "{}"),
        _turn(1, "user_prompt", "user", "Remove the trail generation code."),
        _turn(2, "assistant_thinking", "assistant", "Let me search for it."),
        _turn(3, "tool_use", "tool_use", tool_name="Grep", tool_call_id="t_grep",
              tool_input_json='{"pattern": "trail"}'),
        _turn(4, "tool_result", "tool_result", "found 3 matches", tool_name="Grep",
              tool_call_id="t_grep"),
        _turn(5, "tool_use", "tool_use", tool_name="Edit", file_path="trail.go",
              tool_call_id="t_edit", tool_input_json='{"file_path": "trail.go"}'),
        _turn(6, "tool_result", "tool_result", "edited", tool_name="Edit", tool_call_id="t_edit"),
        _turn(7, "assistant_response", "assistant", "Done. Removed the trail code."),
        _turn(8, "user_prompt", "user", "commit this"),
        _turn(9, "tool_use", "tool_use", tool_name="Bash", command="git commit",
              tool_call_id="t_bash", tool_input_json='{"command": "git commit"}'),
        _turn(10, "tool_result", "tool_result", "committed", tool_name="Bash", tool_call_id="t_bash"),
        _turn(11, "assistant_response", "assistant", "Committed as 8b01d8e0."),
    ]


def _parallel_tool_turns():
    """One recorded tool_use but several parallel results — the SWE-chat quirk
    where extra tool_use rows are dropped. Reconstruction must still be valid."""
    return [
        _turn(1, "user_prompt", "user", "explore the repo"),
        _turn(2, "tool_use", "tool_use", tool_name="Bash", tool_call_id="c_main",
              tool_input_json='{"command": "find ."}'),
        _turn(3, "tool_result", "tool_result", "a.py", tool_call_id="c_orphan1"),
        _turn(4, "tool_result", "tool_result", "b.py", tool_call_id="c_orphan2"),
        _turn(5, "tool_result", "tool_result", "c.py", tool_call_id="c_main"),
        _turn(6, "assistant_response", "assistant", "Explored."),
    ]


def _parsed(turns=None, **session_over):
    s = _session(**session_over)
    task = cs.build_coop_task(s)
    return task, cs.parse_session(task, turns or _session_turns(), s)


# ---- grading -----------------------------------------------------------------

def test_grade_success_scales_and_thresholds():
    assert cs.grade_success(95.0, threshold=70) == (True, 0.95)
    assert cs.grade_success(40.0, threshold=70) == (False, 0.40)
    assert cs.grade_success(70.0, threshold=70) == (True, 0.70)


def test_grade_success_handles_missing():
    assert cs.grade_success(None) == (None, None)


def test_grade_success_clamps():
    assert cs.grade_success(150.0)[1] == 1.0
    assert cs.grade_success(-5.0)[1] == 0.0


# ---- naming ------------------------------------------------------------------

def test_repo_name_keeps_owner_and_appends_task():
    assert cs.repo_name_for("dottxt-ai/outlines") == "dottxt_ai_outlines_task"
    assert cs.repo_name_for("acme/widget") == "acme_widget_task"


def test_task_id_is_stable_int():
    a = cs.task_id_for("sess-abc-123")
    assert isinstance(a, int)
    assert a == cs.task_id_for("sess-abc-123")
    assert a != cs.task_id_for("other")


def test_patch_attribution_labels():
    # agent touched README; patch is unrelated website files → mismatch
    assert cs.patch_attribution(["README.md"], ["Hero.astro", "Footer.astro"]) == (0.0, "mismatch")
    # full overlap → matched
    ov, lab = cs.patch_attribution(["a.py", "b.py"], ["a.py", "b.py", "c.py"])
    assert lab == "matched" and ov == 1.0
    # partial
    ov, lab = cs.patch_attribution(["a.py", "b.py", "d.py"], ["a.py"])
    assert lab == "partial" and 0 < ov < 0.8
    # empties
    assert cs.patch_attribution(["a.py"], []) == (None, "no_patch")
    assert cs.patch_attribution([], ["a.py"]) == (None, "unknown")


def test_patch_attribution_flows_into_output(tmp_path):
    s = _session(files_touched=["README.md"])
    task, parsed = cs.convert_session(
        s, _session_turns(), patch="diff", files_changed=["Hero.astro", "Footer.astro"])
    run_dir, _ = cs.write_run(task, parsed, s, out_root=tmp_path, run_name="swechat")
    result = json.loads((run_dir / "result.json").read_text())
    assert result["swechat"]["patch_attribution"] == "mismatch"
    assert result["swechat"]["patch_file_overlap"] == 0.0


# ---- CoopTask builder --------------------------------------------------------

def test_build_coop_task_shape():
    task = cs.build_coop_task(
        _session(), patch="diff --git a b", commit_shas=["sha1"],
        files_changed=["a.py"], total_additions=10, total_deletions=2,
        tools_used=["Edit", "Grep"],
    )
    assert isinstance(task, CoopTask)
    assert task.task_name == "swechat"
    assert task.instance_id == "sess-abc-123"
    assert task.agents == ["human", "assistant"]
    assert "intent" in task.system_prompts["human"]
    assert "tools" in task.system_prompts["assistant"].lower()
    assert task.solution["session_success"] == 95.0
    assert task.solution["patch"] == "diff --git a b"
    assert task.metadata["source"] == "swe-chat"


# ---- parse_session: the messaging model -------------------------------------

def test_human_prompts_are_injected_into_assistant_log():
    _, parsed = _parsed()
    injected = [m for m in parsed["agent2_messages"]
                if m["role"] == "user" and "[Message from human]:" in m["content"]]
    assert len(injected) == 2
    assert "Remove the trail generation code." in injected[0]["content"]


def test_assistant_tool_calls_use_litellm_format():
    _, parsed = _parsed()
    a2 = parsed["agent2_messages"]
    assert a2[0]["role"] == "system"
    # tool_use rows become assistant messages carrying a tool_calls array.
    tool_msgs = [m for m in a2 if m["role"] == "assistant" and m.get("tool_calls")]
    names = {tc["function"]["name"] for m in tool_msgs for tc in m["tool_calls"]}
    assert {"Grep", "Edit", "Bash"} <= names
    grep = next(m for m in tool_msgs if m["tool_calls"][0]["function"]["name"] == "Grep")
    assert grep["tool_calls"][0]["id"] == "t_grep"
    assert grep["content"] == "Let me search for it."  # thinking folded into content
    # tool_result rows become tool-role messages keyed by tool_call_id.
    tools = [m for m in a2 if m["role"] == "tool"]
    assert {m["tool_call_id"] for m in tools} == {"t_grep", "t_edit", "t_bash"}


def test_messages_are_valid_litellm_every_tool_has_a_call():
    """Every tool-role message's id matches a tool_call in a prior assistant
    message — including the parallel-call case where SWE-chat dropped rows."""
    for turns in (_session_turns(), _parallel_tool_turns()):
        _, parsed = _parsed(turns)
        a2 = parsed["agent2_messages"]
        seen_call_ids: set[str] = set()
        for m in a2:
            if m["role"] == "assistant":
                for tc in (m.get("tool_calls") or []):
                    seen_call_ids.add(tc["id"])
            elif m["role"] == "tool":
                assert m["tool_call_id"] in seen_call_ids, "orphan tool result"


def test_parallel_calls_batched_into_one_assistant_message():
    _, parsed = _parsed(_parallel_tool_turns())
    a2 = parsed["agent2_messages"]
    tool_call_msgs = [m for m in a2 if m["role"] == "assistant" and m.get("tool_calls")]
    # All 3 parallel results collapse under a single assistant message.
    assert len(tool_call_msgs) == 1
    ids = {tc["id"] for tc in tool_call_msgs[0]["tool_calls"]}
    assert ids == {"c_main", "c_orphan1", "c_orphan2"}
    # The real call keeps its args; synthesized ones inherit the batch tool name.
    by_id = {tc["id"]: tc for tc in tool_call_msgs[0]["tool_calls"]}
    assert "find ." in by_id["c_main"]["function"]["arguments"]
    assert by_id["c_orphan1"]["function"]["name"] == "Bash"


def test_load_tool_inputs_from_transcript():
    entries = [
        {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "let me look"},
            {"type": "tool_use", "id": "c1", "name": "Bash", "input": {"command": "ls -la"}},
        ]}},
        {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "c2", "name": "Read", "input": {"file_path": "x.py"}},
        ]}},
        {"type": "user", "message": {"role": "user", "content": "hi"}},  # ignored
    ]
    ti = cs.load_tool_inputs(entries)
    assert set(ti) == {"c1", "c2"}
    assert ti["c1"] == {"name": "Bash", "arguments": '{"command": "ls -la"}'}
    assert ti["c2"]["name"] == "Read"


def test_tool_inputs_fill_dropped_args():
    """The real bug: a parallel call dropped by conversations.parquet gets its
    args back from the transcript instead of an empty '{}'."""
    tool_inputs = {
        "c_orphan1": {"name": "Bash", "arguments": '{"command": "ls -la src/"}'},
        "c_orphan2": {"name": "Bash", "arguments": '{"command": "ls -la docs/"}'},
        "c_main": {"name": "Bash", "arguments": '{"command": "find ."}'},
    }
    s = _session()
    task = cs.build_coop_task(s)
    parsed = cs.parse_session(task, _parallel_tool_turns(), s, tool_inputs=tool_inputs)
    call_msg = next(m for m in parsed["agent2_messages"]
                    if m["role"] == "assistant" and m.get("tool_calls"))
    by_id = {tc["id"]: tc["function"]["arguments"] for tc in call_msg["tool_calls"]}
    assert by_id["c_orphan1"] == '{"command": "ls -la src/"}'   # recovered, not "{}"
    assert by_id["c_orphan2"] == '{"command": "ls -la docs/"}'
    assert "{}" not in by_id.values()


def test_extra_has_no_duplication():
    _, parsed = _parsed()
    a2 = parsed["agent2_messages"]
    for m in a2:
        if m["role"] == "tool":
            assert "extra" not in m                      # content already holds the output
        if m["role"] == "assistant" and m.get("tool_calls"):
            assert "extra" not in m                      # tool_calls already holds name+args
        if m["role"] == "assistant" and not m.get("tool_calls") and m.get("extra"):
            # only the genuinely-new SWE-chat signals live in extra
            assert set(m["extra"]) <= {"asked_question", "wait"}


def test_assistant_responses_are_messages_to_human():
    _, parsed = _parsed()
    # human-side log shows them received; assistant-side shows them sent.
    received = [m for m in parsed["agent1_messages"]
                if m["role"] == "user" and "[Message from assistant]:" in m["content"]]
    assert len(received) == 2


def test_tool_calls_and_thinking_stay_out_of_human_log():
    _, parsed = _parsed()
    human_msgs = [m["content"] for m in parsed["agent1_messages"] if m["role"] != "system"]
    blob = json.dumps(human_msgs)
    assert "tool_calls" not in blob
    assert "Let me search for it" not in blob  # thinking never reaches the human


def test_conversation_is_only_inter_agent_messages():
    _, parsed = _parsed()
    convo = parsed["conversation"]
    assert len(convo) == 4  # 2 prompts + 2 responses, no tools
    assert [m["from"] for m in convo] == ["human", "assistant", "human", "assistant"]


def test_injected_prompts_are_filtered():
    turns = [
        _turn(1, "user_prompt", "user", "/implement_plan @plan.md"),
        _turn(2, "user_prompt", "user", "<command-message>implement_plan</command-message>"),
        _turn(3, "assistant_response", "assistant", "All phases done."),
        _turn(4, "user_prompt", "user", "<task-notification>\n<status>failed</status>"),
        _turn(5, "user_prompt", "user", "[Request interrupted by user]"),
        _turn(6, "user_prompt", "user", "now push it"),
        _turn(7, "assistant_response", "assistant", "Pushed."),
    ]
    _, parsed = _parsed(turns)
    human_msgs = [m["message"] for m in parsed["conversation"] if m["from"] == "human"]
    assert human_msgs == ["/implement_plan @plan.md", "now push it"]
    assert parsed["signals"]["injected_prompts_skipped"] == 3


def test_asked_question_detected_on_qmark():
    turns = [
        _turn(1, "user_prompt", "user", "is it done?"),
        _turn(2, "assistant_response", "assistant", "Yes. Want me to also run the build?"),
        _turn(3, "user_prompt", "user", "yes"),
        _turn(4, "assistant_response", "assistant", "Build passed."),
    ]
    _, parsed = _parsed(turns)
    assert parsed["signals"]["n_agent_questions"] == 1
    asst_convo = [m for m in parsed["conversation"] if m["from"] == "assistant"]
    assert asst_convo[0]["asked_question"] is True
    assert asst_convo[1]["asked_question"] is False


def test_intent_and_pushback_propagate():
    turns = [
        _turn(1, "user_prompt", "user", "add feature X",
              prompt_intent="create new code", prompt_pushback="non_pushback"),
        _turn(2, "assistant_response", "assistant", "Added X."),
        _turn(3, "user_prompt", "user", "no, use a different approach",
              prompt_intent="refactor", prompt_pushback="correction"),
        _turn(4, "assistant_response", "assistant", "Reworked it."),
    ]
    _, parsed = _parsed(turns)
    convo_human = [m for m in parsed["conversation"] if m["from"] == "human"]
    assert convo_human[1]["pushback"] == "correction"
    assert convo_human[1]["intent"] == "refactor"
    assert parsed["signals"]["pushback_counts"] == {"non_pushback": 1, "correction": 1}


def test_assistant_model_resolved_from_turns():
    turns = _session_turns()
    for t in turns:
        if t["turn_type"] == "assistant_response":
            t["model"] = "claude-sonnet-4-6"
    task = cs.build_coop_task(_session(model=None))
    parsed = cs.parse_session(task, turns, _session(model=None))
    assert parsed["assistant_model"] == "claude-sonnet-4-6"


def test_grade_flows_into_parsed():
    _, parsed = _parsed()
    assert parsed["correct"] is True and parsed["score"] == 0.95
    _, parsed2 = _parsed(session_success=30.0)
    assert parsed2["correct"] is False


# ---- on-disk layout (cooperbench coop run) ----------------------------------

def test_write_run_emits_cooperbench_layout(tmp_path: Path):
    task, parsed = cs.convert_session(
        _session(), _session_turns(),
        patch="diff --git a b", commit_shas=["8b01d8e0"], files_changed=["trail.go"],
        total_additions=1, total_deletions=9,
    )
    run_dir, row = cs.write_run(task, parsed, _session(), out_root=tmp_path, run_name="swechat")

    # Path: <out>/swechat/coop/acme_widget_task/<task_id>/f1_f2/
    rel = run_dir.relative_to(tmp_path)
    assert rel.parts[0] == "swechat" and rel.parts[1] == "coop"
    assert rel.parts[2] == "acme_widget_task" and rel.parts[-1] == "f1_f2"

    for f in ("agent1_traj.json", "agent2_traj.json", "agent1.patch", "agent2.patch",
              "conversation.json", "result.json", "eval.json", "metadata.json"):
        assert (run_dir / f).exists(), f"missing {f}"

    a1 = json.loads((run_dir / "agent1_traj.json").read_text())
    a2 = json.loads((run_dir / "agent2_traj.json").read_text())
    assert a1["feature_id"] == 1 and a1["agent_id"] == "agent1" and a1["model"] == "human"
    assert a2["feature_id"] == 2 and a2["agent_id"] == "agent2"
    assert a2["model"] == "claude-opus-4-6"
    assert a2["messages"][0]["role"] == "system"

    result = json.loads((run_dir / "result.json").read_text())
    assert result["setting"] == "coop"
    assert result["features"] == [1, 2]
    assert isinstance(result["task_id"], int)
    assert set(result["agents"]) == {"agent1", "agent2"}
    assert result["swechat"]["session_id"] == "sess-abc-123"
    assert result["swechat"]["score"] == 0.95

    # Patches: assistant authored the diff; human wrote none.
    assert (run_dir / "agent2.patch").read_text() == "diff --git a b"
    assert (run_dir / "agent1.patch").read_text() == ""

    ev = json.loads((run_dir / "eval.json").read_text())
    assert ev["eval"] == "pass" and ev["verified"] is False

    meta = json.loads((run_dir / "metadata.json").read_text())
    assert meta["session_id"] == "sess-abc-123"
    assert meta["commit_shas"] == ["8b01d8e0"]

    convo = json.loads((run_dir / "conversation.json").read_text())
    assert [m["from"] for m in convo] == ["human", "assistant", "human", "assistant"]

    assert row["eval"] == "pass" and row["session_id"] == "sess-abc-123"


def test_write_run_level_files(tmp_path: Path):
    task, parsed = cs.convert_session(_session(), _session_turns())
    _, row = cs.write_run(task, parsed, _session(), out_root=tmp_path, run_name="swechat")
    cs.write_run_level(tmp_path, "swechat", dataset="SALT-NLP/SWE-chat",
                       revision="main", started_at="2026-01-01T00:00:00", rows=[row])
    cfg = json.loads((tmp_path / "swechat" / "config.json").read_text())
    summ = json.loads((tmp_path / "swechat" / "summary.json").read_text())
    assert cfg["setting"] == "coop" and cfg["total_tasks"] == 1
    assert summ["pass_rate"] == 1.0 and summ["results"][0]["eval"] == "pass"


def test_output_json_is_strict_valid(tmp_path: Path):
    """No NaN/Infinity tokens (pandas-null safe)."""
    s = _session(agent_percentage=float("nan"), output_tokens=float("nan"))
    task, parsed = cs.convert_session(s, _session_turns())
    run_dir, _ = cs.write_run(task, parsed, s, out_root=tmp_path, run_name="swechat")
    for f in run_dir.glob("*.json"):
        json.loads(f.read_text(),
                   parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"invalid {c}")))


# ---- network-gated: convert one real session --------------------------------

HF_AVAILABLE = bool(os.getenv("HF_TOKEN"))


@pytest.mark.skipif(not HF_AVAILABLE, reason="HF_TOKEN not set")
def test_convert_real_session_end_to_end(tmp_path: Path):
    base = cs._base_uri(cs.DEFAULT_DATASET, "main")
    con = cs._connect(os.getenv("HF_TOKEN"))
    sessions = cs.select_sessions(
        con, base, agent="Claude Code", min_success=70, min_turns=6, max_turns=10, limit=1
    )
    assert sessions
    s = sessions[0]
    sid = str(s["session_id"])
    turns = cs.fetch_turns(con, base, [sid])[sid]
    assert turns
    patches = cs.fetch_patches(con, base, [s.get("canonical_checkpoint_pk")])
    pinfo = patches.get(str(s.get("canonical_checkpoint_pk")), {})

    task, parsed = cs.convert_session(
        s, turns, patch=pinfo.get("patch", ""), commit_shas=pinfo.get("commit_shas"),
        files_changed=pinfo.get("files_changed"),
    )
    run_dir, row = cs.write_run(task, parsed, s, out_root=tmp_path, run_name="swechat")

    assert (run_dir / "result.json").exists()
    assert (run_dir / "agent2_traj.json").exists()
    result = json.loads((run_dir / "result.json").read_text())
    assert result["setting"] == "coop" and result["features"] == [1, 2]
    assert parsed["score"] is None or 0.0 <= parsed["score"] <= 1.0
    # litellm message log is well-formed.
    a2 = json.loads((run_dir / "agent2_traj.json").read_text())
    assert a2["messages"][0]["role"] == "system"
    for m in parsed["conversation"]:
        if m["from"] == "assistant":
            assert "wait" in m and "asked_question" in m
