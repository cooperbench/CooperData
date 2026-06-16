from __future__ import annotations

import json
from pathlib import Path

from cooperhelp.analyze.regressions import _extract_prior_messages
from cooperhelp.generate.memo import generate_acknowledgment, generate_memo
from cooperhelp.models import RegressionCase, SynthesisResult
from cooperhelp.synthesize.edit_turns import patch_to_chat_messages

_TOOL_CALL_ID_PREFIX = "synth"


def _make_tool_call(call_id: str, command: str) -> dict:
    return {
        "id": call_id,
        "type": "function",
        "function": {
            "name": "bash",
            "arguments": json.dumps({"command": command}),
        },
    }


def _make_tool_result(call_id: str, output: str) -> dict:
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "content": json.dumps({"returncode": 0, "output": output}),
    }


def _build_incoming_message(memo_text: str) -> dict:
    return {
        "role": "user",
        "content": f"[Message from agent2]: {memo_text}",
    }


def _build_outgoing_message(ack_text: str) -> list[dict]:
    """Return [assistant tool_call, tool result] for the send_message ack."""
    call_id = f"{_TOOL_CALL_ID_PREFIX}-ack"
    command = f"send_message agent2 <<'MSG'\n{ack_text}\nMSG"
    return [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [_make_tool_call(call_id, command)],
        },
        _make_tool_result(call_id, "Message sent to agent2"),
    ]


def _build_submit_messages() -> list[dict]:
    call_id = f"{_TOOL_CALL_ID_PREFIX}-submit"
    command = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
    return [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [_make_tool_call(call_id, command)],
        },
        _make_tool_result(call_id, "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"),
    ]


def _build_outgoing_memo_message(memo_text: str) -> list[dict]:
    """Agent 2 sends the memo to Agent 1 (outgoing from Agent 2's perspective)."""
    call_id = f"{_TOOL_CALL_ID_PREFIX}-memo"
    command = f"send_message agent1 <<'MSG'\n{memo_text}\nMSG"
    return [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [_make_tool_call(call_id, command)],
        },
        _make_tool_result(call_id, "Message sent to agent1"),
    ]


def _build_incoming_ack_message(ack_text: str) -> dict:
    """Agent 2 receives Agent 1's acknowledgment."""
    return {
        "role": "user",
        "content": f"[Message from agent1]: {ack_text}",
    }


def synthesize_agent2_case(
    case: RegressionCase,
    dataset_dir: Path,
    memo_model: str,
    output_dir: Path,
) -> SynthesisResult | None:
    """Build a corrected SFT trajectory from Agent 2's perspective.

    Symmetric to synthesize_case: Agent 2 sends the memo and receives the
    acknowledgment. Reads memo/ack from the already-written memo.json so no
    additional LLM calls are made.
    """
    if case.agent2_traj_path is None or not case.agent2_traj_path.exists():
        return None

    memo_path = output_dir / "memo.json"
    if not memo_path.exists():
        return None

    memo_data = json.loads(memo_path.read_text())
    memo_text = memo_data["memo"]
    ack_text = memo_data["acknowledgment"]

    f2_dir = dataset_dir / case.repo / f"task{case.task_id}" / f"feature{case.feature2_id}"
    gt_patch_f2 = (f2_dir / "feature.patch").read_text()

    # Trim Agent 2's trajectory at its failure point
    traj_data = json.loads(case.agent2_traj_path.read_text())
    messages: list[dict] = traj_data.get("messages", [])
    trim_turn = case.agent2_failure_point.turn_index if case.agent2_failure_point else len(messages)
    trimmed = messages[:trim_turn]

    # Build synthetic messages — outgoing memo + incoming ack + gt_patch_f2 edits + submit
    outgoing_memo = _build_outgoing_memo_message(memo_text)
    incoming_ack = _build_incoming_ack_message(ack_text)
    edit_messages = patch_to_chat_messages(gt_patch_f2)
    submit_messages = _build_submit_messages()

    final_messages = (
        trimmed
        + outgoing_memo
        + [incoming_ack]
        + edit_messages
        + submit_messages
    )

    output = {
        "repo": case.repo,
        "task_id": case.task_id,
        "feature_id": case.feature2_id,
        "agent_id": "agent2",
        "model": traj_data.get("model", case.model),
        "run_name": traj_data.get("run_name", case.run_name),
        "status": "Submitted",
        "cost": 0.0,
        "steps": len(final_messages),
        "messages": final_messages,
    }

    traj_path = output_dir / "agent2_traj.json"
    traj_path.write_text(json.dumps(output, indent=2))

    return SynthesisResult(
        case=case,
        memo=memo_text,
        traj_path=traj_path,
        trim_turn=trim_turn,
        edit_turns_added=len(edit_messages) // 2,
        status="ok",
    )


def synthesize_case(
    case: RegressionCase,
    dataset_dir: Path,
    memo_model: str,
    output_dir: Path,
) -> SynthesisResult:
    """Build a corrected SFT trajectory for a regression case without re-running the agent."""
    output_dir.mkdir(parents=True, exist_ok=True)

    f1_dir = dataset_dir / case.repo / f"task{case.task_id}" / f"feature{case.feature1_id}"
    f2_dir = dataset_dir / case.repo / f"task{case.task_id}" / f"feature{case.feature2_id}"

    gt_patch_f1 = (f1_dir / "feature.patch").read_text()
    gt_patch_f2 = (f2_dir / "feature.patch").read_text()
    feature1_md = (f1_dir / "feature.md").read_text()
    feature2_md = (f2_dir / "feature.md").read_text()
    agent2_patch = case.agent2_patch_path.read_text()

    # 1. Load and trim the original trajectory
    traj_data = json.loads(case.agent1_traj_path.read_text())
    messages: list[dict] = traj_data.get("messages", [])
    trim_turn = case.failure_point.turn_index if case.failure_point else len(messages)
    trimmed = messages[:trim_turn]

    # 2. Extract real inter-agent messages already present — context for memo generation
    prior_messages = _extract_prior_messages(trimmed)

    # 3. Generate coordination memo (Agent 2 → Agent 1)
    memo = generate_memo(
        case=case,
        agent2_patch=agent2_patch,
        gt_patch_f2=gt_patch_f2,
        feature1_md=feature1_md,
        feature2_md=feature2_md,
        model=memo_model,
        prior_messages=prior_messages,
    )

    # 4. Generate Agent 1's acknowledgment reply
    ack_text = generate_acknowledgment(
        memo=memo.content,
        gt_patch_f1=gt_patch_f1,
        feature1_md=feature1_md,
        model=memo_model,
    )

    # 5. Build synthetic messages
    incoming = _build_incoming_message(memo.content)
    outgoing = _build_outgoing_message(ack_text)
    edit_messages = patch_to_chat_messages(gt_patch_f1)
    submit_messages = _build_submit_messages()

    # 6. Assemble final messages list
    final_messages = (
        trimmed
        + [incoming]
        + outgoing
        + edit_messages
        + submit_messages
    )

    # 7. Write output in the same schema as the source agent1_traj.json
    output = {
        "repo": case.repo,
        "task_id": case.task_id,
        "feature_id": case.feature1_id,
        "agent_id": "agent1",
        "model": case.model,
        "run_name": case.run_name,
        "status": "Submitted",
        "cost": 0.0,
        "steps": len(final_messages),
        "messages": final_messages,
    }

    traj_path = output_dir / "agent1_traj.json"
    traj_path.write_text(json.dumps(output, indent=2))
    (output_dir / "memo.json").write_text(json.dumps({
        "memo": memo.content,
        "acknowledgment": ack_text,
    }, indent=2))
    (output_dir / "meta.json").write_text(json.dumps({
        "case": case.model_dump(mode="json"),
        "trim_turn": trim_turn,
        "prior_messages_count": len(prior_messages),
        "edit_messages_added": len(edit_messages) // 2,
        "memo_model": memo_model,
    }, indent=2))

    return SynthesisResult(
        case=case,
        memo=memo.content,
        traj_path=traj_path,
        trim_turn=trim_turn,
        edit_turns_added=len(edit_messages) // 2,
        status="ok",
    )
