from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cooperhelp.generate.memo import generate_acknowledgment, generate_memo
from cooperhelp.models import RegressionCase, SynthesisResult
from cooperhelp.synthesize.edit_turns import patch_to_edit_turns

_INTER_AGENT_TAG = "[Inter-agent message]"
_TS_FMT = "%Y-%m-%dT%H:%M:%S.%f"


def _extract_prior_messages(traj: list[dict]) -> list[str]:
    """Return the text of all real inter-agent messages in the trajectory."""
    return [
        t["message"]
        for t in traj
        if t.get("source") == "user"
        and t.get("action") == "message"
        and _INTER_AGENT_TAG in str(t.get("message", ""))
    ]


def _last_timestamp(traj: list[dict]) -> datetime:
    """Return the timestamp of the last turn that has one, or a fixed fallback."""
    for t in reversed(traj):
        ts = t.get("timestamp")
        if ts:
            try:
                return datetime.strptime(ts, _TS_FMT).replace(tzinfo=timezone.utc)
            except ValueError:
                pass
    return datetime.now(tz=timezone.utc)


def _ts(dt: datetime) -> str:
    return dt.strftime(_TS_FMT)


def _build_incoming_turn(text: str, turn_id: int, ts: str, sender: str = "agent_2") -> dict:
    content = f"{_INTER_AGENT_TAG} From {sender} at start\n\n{text}"
    return {
        "id": turn_id,
        "timestamp": ts,
        "source": "user",
        "action": "message",
        "message": content,
        "args": {
            "content": content,
            "file_urls": None,
            "image_urls": None,
            "wait_for_response": False,
        },
    }


def _build_outgoing_turn(text: str, turn_id: int, ts: str, recipient: str = "agent_2") -> dict:
    content = f"{_INTER_AGENT_TAG} To {recipient}\n\n{text}"
    return {
        "id": turn_id,
        "timestamp": ts,
        "source": "agent",
        "action": "message",
        "message": content,
        "args": {
            "content": content,
            "wait_for_response": False,
        },
    }


def _build_edit_obs(action_turn: dict, obs_id: int, ts: str) -> dict:
    """Observation turn that follows a synthetic edit action — mirrors the real format."""
    path = action_turn["args"]["path"]
    new_str = action_turn["args"]["new_str"]
    old_str = action_turn["args"]["old_str"]

    # Build a minimal unified diff string for the extras field
    diff_lines = [f"--- {path}", f"+++ {path}"]
    for line in old_str.splitlines():
        diff_lines.append(f"-{line}")
    for line in new_str.splitlines():
        diff_lines.append(f"+{line}")
    diff_text = "\n".join(diff_lines)

    # Mimic the cat -n snippet shown in real observations
    snippet_lines = []
    for i, line in enumerate(new_str.splitlines()[:12], start=1):
        snippet_lines.append(f"{i:6d}\t{line}")
    snippet = "\n".join(snippet_lines)
    content = (
        f"The file {path} has been edited. "
        f"Here's the result of running `cat -n` on a snippet of the edited file:\n"
        f"{snippet}\n\n"
        "Review the changes and make sure they are as expected "
        "(correct indentation, no duplicate lines, etc). "
        "Edit the file again if necessary."
    )

    return {
        "id": obs_id,
        "timestamp": ts,
        "source": "agent",
        "cause": action_turn["id"],
        "observation": "edit",
        "message": f"I edited the file {path}.",
        "content": content,
        "extras": {
            "path": path,
            "prev_exist": True,
            "old_content": old_str,
            "new_content": new_str,
            "impl_source": "oh_aci",
            "diff": diff_text,
            "_diff_cache": None,
        },
    }


def _build_run_obs(action_turn: dict, obs_id: int, ts: str, output: str) -> dict:
    """Observation turn that follows a synthetic run action — mirrors the real format."""
    command = action_turn["args"]["command"]
    return {
        "id": obs_id,
        "timestamp": ts,
        "source": "agent",
        "cause": action_turn["id"],
        "observation": "run",
        "message": f"Command `{command}` executed with exit code 0.",
        "content": output,
        "extras": {
            "command": command,
            "returncode": 0,
            "exit_code": 0,
        },
    }


def _build_submit_turn(turn_id: int, ts: str) -> dict:
    return {
        "id": turn_id,
        "timestamp": ts,
        "source": "agent",
        "action": "run",
        "message": "Submitting final implementation",
        "args": {
            "command": "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT",
            "thought": "All changes applied correctly without conflicting with agent_2",
            "blocking": True,
            "hidden": False,
        },
    }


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
    agent2_patch = case.coop_wo_comm_patch_f2.read_text()

    # 1. Trim original trajectory at the failure point
    full_traj: list[dict] = json.loads(case.coop_traj_path.read_text())
    trim_turn = case.failure_point.turn_index if case.failure_point else len(full_traj)
    trimmed = full_traj[:trim_turn]

    # 2. Extract real inter-agent messages already present — context for memo generation
    prior_messages = _extract_prior_messages(trimmed)

    # 3. Generate context-aware coordination memo (Agent 2 → Agent 1)
    memo = generate_memo(
        case=case,
        agent2_patch=agent2_patch,
        gt_patch_f2=gt_patch_f2,
        feature1_md=feature1_md,
        feature2_md=feature2_md,
        model=memo_model,
        prior_messages=prior_messages,
    )

    # 4. Generate Agent 1's acknowledgment reply (Agent 1 → Agent 2)
    ack_text = generate_acknowledgment(
        memo=memo.content,
        gt_patch_f1=gt_patch_f1,
        feature1_md=feature1_md,
        model=memo_model,
    )

    # 5. Build all synthetic turns with sequential IDs and monotonic timestamps
    base_dt = _last_timestamp(trimmed)
    next_id = (trimmed[-1].get("id", len(trimmed) - 1) + 1) if trimmed else 0
    tick = timedelta(seconds=1)

    def alloc(offset_ticks: int) -> tuple[int, str]:
        """Return (next_id, timestamp_str) and advance both counters."""
        nonlocal next_id
        tid = next_id
        ts = _ts(base_dt + tick * offset_ticks)
        next_id += 1
        return tid, ts

    counter = 0  # tick offset

    incoming_id, incoming_ts = alloc(counter); counter += 1
    incoming_turn = _build_incoming_turn(memo.content, incoming_id, incoming_ts)

    outgoing_id, outgoing_ts = alloc(counter); counter += 1
    outgoing_turn = _build_outgoing_turn(ack_text, outgoing_id, outgoing_ts)

    # 6. Convert gt_patch_f1 to edit turns (get IDs separately so we can pair observations)
    raw_edit_turns = patch_to_edit_turns(gt_patch_f1, start_id=next_id)

    edit_and_obs: list[dict] = []
    for raw_edit in raw_edit_turns:
        edit_id, edit_ts = alloc(counter); counter += 1
        raw_edit["id"] = edit_id
        raw_edit["timestamp"] = edit_ts

        obs_id, obs_ts = alloc(counter); counter += 1
        obs_turn = _build_edit_obs(raw_edit, obs_id, obs_ts)

        edit_and_obs.append(raw_edit)
        edit_and_obs.append(obs_turn)

    # 7. Submit + its run observation
    submit_id, submit_ts = alloc(counter); counter += 1
    submit_turn = _build_submit_turn(submit_id, submit_ts)

    submit_obs_id, submit_obs_ts = alloc(counter)
    submit_obs = _build_run_obs(
        submit_turn, submit_obs_id, submit_obs_ts,
        "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT\n",
    )

    # 8. Assemble final trajectory
    final_traj = (
        trimmed
        + [incoming_turn, outgoing_turn]
        + edit_and_obs
        + [submit_turn, submit_obs]
    )

    traj_path = output_dir / "midtraining_traj.json"
    traj_path.write_text(json.dumps(final_traj, indent=2))
    (output_dir / "memo.json").write_text(json.dumps({
        "memo": memo.content,
        "acknowledgment": ack_text,
    }, indent=2))
    (output_dir / "meta.json").write_text(json.dumps({
        "case": case.model_dump(mode="json"),
        "trim_turn": trim_turn,
        "prior_messages_count": len(prior_messages),
        "edit_turns_added": len(raw_edit_turns),
        "memo_model": memo_model,
    }, indent=2))

    return SynthesisResult(
        case=case,
        memo=memo.content,
        traj_path=traj_path,
        trim_turn=trim_turn,
        edit_turns_added=len(raw_edit_turns),
        status="ok",
    )
