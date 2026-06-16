from __future__ import annotations

import json
import re
from pathlib import Path

import unidiff

from cooperhelp.models import FailurePoint, RegressionCase

_AGENT2_MSG_PREFIX = "[Message from agent2]:"


def _agent2_conflict_files(patch_text: str) -> set[str]:
    try:
        return {pf.path for pf in unidiff.PatchSet(patch_text)}
    except Exception:
        return set()


def _parse_bash_command(tool_calls: list[dict]) -> str | None:
    """Extract the bash command string from a list of tool_calls, if any."""
    for tc in tool_calls or []:
        fn = tc.get("function", {})
        if fn.get("name") == "bash":
            try:
                args = json.loads(fn.get("arguments", "{}"))
                return args.get("command", "")
            except (json.JSONDecodeError, TypeError):
                return fn.get("arguments", "")
    return None


def _command_touches_file(command: str, conflict_files: set[str]) -> bool:
    """Return True if the bash command appears to write to any conflict file."""
    if not command or not conflict_files:
        return False
    for cf in conflict_files:
        if cf in command or cf.split("/")[-1] in command:
            return True
    return False


def find_failure_point(
    messages: list[dict],
    conversation: list[dict],
    agent2_patch_text: str | None = None,
) -> FailurePoint | None:
    """
    Find where Agent 1 first makes an edit that conflicts with Agent 2's patch.

    Scans the mini_swe_agent messages array (role/content/tool_calls format).
    Falls back to the last send_message index if no file-level overlap is found.
    """
    conflict_files = _agent2_conflict_files(agent2_patch_text) if agent2_patch_text else set()

    last_received_msg: str | None = None
    last_received_idx: int = 0
    last_send_msg_idx: int | None = None

    msg_before_conflict: str | None = None
    conflict_turn: int | None = None
    conflict_path: str | None = None

    for i, m in enumerate(messages):
        role = m.get("role", "")
        content = str(m.get("content") or "")

        # Incoming message from agent2
        if role == "user" and content.startswith(_AGENT2_MSG_PREFIX):
            last_received_msg = content
            last_received_idx = i
            if conflict_turn is None:
                msg_before_conflict = last_received_msg

        if role == "assistant":
            command = _parse_bash_command(m.get("tool_calls", []))
            if command is None:
                continue

            # Track last send_message call (used as fallback trim point)
            if "send_message" in command:
                last_send_msg_idx = i

            # Detect first write to a conflict file
            if conflict_turn is None and conflict_files and _command_touches_file(command, conflict_files):
                for cf in conflict_files:
                    if cf in command or cf.split("/")[-1] in command:
                        conflict_path = cf
                        break
                conflict_turn = i

    if last_received_msg is None and last_send_msg_idx is None:
        return None

    if conflict_turn is not None:
        return FailurePoint(
            last_received_message=msg_before_conflict,
            final_edit_path=conflict_path,
            turn_index=conflict_turn,
        )

    # Fallback: no file-level overlap — trim at last send_message
    fallback_idx = last_send_msg_idx if last_send_msg_idx is not None else last_received_idx
    return FailurePoint(
        last_received_message=last_received_msg,
        final_edit_path=None,
        turn_index=fallback_idx,
    )


def _extract_prior_messages(messages: list[dict]) -> list[str]:
    """Return the text of all [Message from agent2] entries in the trajectory."""
    return [
        str(m.get("content", ""))
        for m in messages
        if m.get("role") == "user"
        and str(m.get("content", "")).startswith(_AGENT2_MSG_PREFIX)
    ]


def load_regressions(coop_dir: Path) -> list[RegressionCase]:
    """
    Scan a cooperbench coop run directory for regression cases:
    - both_passed = false in eval.json
    - conversation.json is non-empty (agents actually communicated)
    """
    if not coop_dir.is_dir():
        raise FileNotFoundError(f"Expected coop directory at {coop_dir}")

    cases: list[RegressionCase] = []

    for eval_path in sorted(coop_dir.rglob("eval.json")):
        pair_dir = eval_path.parent

        try:
            eval_data = json.loads(eval_path.read_text())
        except Exception:
            continue

        if eval_data.get("both_passed"):
            continue

        result_path = pair_dir / "result.json"
        try:
            result_data = json.loads(result_path.read_text()) if result_path.exists() else {}
        except Exception:
            result_data = {}

        conv_path = pair_dir / "conversation.json"
        try:
            conversation = json.loads(conv_path.read_text()) if conv_path.exists() else []
        except Exception:
            conversation = []

        if not conversation:
            continue

        # Parse repo/task_id/features from path: .../coop/{repo}/{task_id}/f{N}_f{M}/
        parts = pair_dir.parts
        features_str = parts[-1]   # e.g. "f2_f3"
        task_id_str = parts[-2]    # e.g. "3299"
        repo = parts[-3]           # e.g. "click_task"

        m = re.fullmatch(r"f(\d+)_f(\d+)", features_str)
        if not m:
            continue
        f1, f2 = int(m.group(1)), int(m.group(2))

        try:
            task_id = int(task_id_str)
        except ValueError:
            continue

        agent1_traj_path = pair_dir / "agent1_traj.json"
        if not agent1_traj_path.exists():
            agent1_traj_path = pair_dir / "agent1_full_traj.json"
        agent2_patch_path = pair_dir / f"agent{f2}.patch"

        if not agent1_traj_path.exists() or not agent2_patch_path.exists():
            continue

        # Agent 2's trajectory — needed for symmetric synthesis
        agent2_traj_path: Path | None = pair_dir / f"agent{f2}_traj.json"
        if not agent2_traj_path.exists():
            agent2_traj_path = pair_dir / f"agent{f2}_full_traj.json"
        if not agent2_traj_path.exists():
            agent2_traj_path = None

        try:
            traj_data = json.loads(agent1_traj_path.read_text())
            messages = traj_data.get("messages", [])
            info = traj_data.get("info", {})
            model = traj_data.get("model") or result_data.get("model", "unknown")
            run_name = traj_data.get("run_name") or result_data.get("run_name", "unknown")
        except Exception:
            continue

        agent2_patch_text = agent2_patch_path.read_text()
        failure_point = find_failure_point(messages, conversation, agent2_patch_text)

        # Agent 2's failure point — use gt_patch_f1 as the conflict file set
        agent2_failure_point = None
        if agent2_traj_path is not None:
            try:
                agent1_patch_path = pair_dir / f"agent{f1}.patch"
                agent1_patch_text = agent1_patch_path.read_text() if agent1_patch_path.exists() else None
                a2_traj_data = json.loads(agent2_traj_path.read_text())
                a2_messages = a2_traj_data.get("messages", [])
                agent2_failure_point = find_failure_point(a2_messages, conversation, agent1_patch_text)
            except Exception:
                pass

        cases.append(
            RegressionCase(
                repo=repo,
                task_id=task_id,
                feature1_id=f1,
                feature2_id=f2,
                model=model,
                run_name=run_name,
                agent1_traj_path=agent1_traj_path,
                agent2_patch_path=agent2_patch_path,
                failure_point=failure_point,
                agent2_traj_path=agent2_traj_path,
                agent2_failure_point=agent2_failure_point,
            )
        )

    return cases
