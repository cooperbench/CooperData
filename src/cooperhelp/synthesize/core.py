from __future__ import annotations

import json
from pathlib import Path

from cooperhelp.generate.memo import generate_memo
from cooperhelp.models import RegressionCase, SynthesisResult
from cooperhelp.synthesize.edit_turns import patch_to_edit_turns

_INTER_AGENT_PREFIX = "[Inter-agent message] From agent_2 at start\n\n"


def _build_message_turn(memo_text: str, turn_id: int) -> dict:
    content = _INTER_AGENT_PREFIX + memo_text
    return {
        "id": turn_id,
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


def _build_submit_turn(turn_id: int) -> dict:
    return {
        "id": turn_id,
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

    # 2. Generate coordination message
    memo = generate_memo(
        case=case,
        agent2_patch=agent2_patch,
        gt_patch_f2=gt_patch_f2,
        feature1_md=feature1_md,
        feature2_md=feature2_md,
        model=memo_model,
    )

    # 3. Inject inter-agent message turn
    next_id = (trimmed[-1].get("id", len(trimmed) - 1) + 1) if trimmed else 0
    msg_turn = _build_message_turn(memo.content, next_id)
    next_id += 1

    # 4. Convert gt_patch_f1 to edit turns
    edit_turns = patch_to_edit_turns(gt_patch_f1, start_id=next_id)
    next_id += len(edit_turns)

    # 5. Submit turn
    submit_turn = _build_submit_turn(next_id)

    # 6. Assemble
    final_traj = trimmed + [msg_turn] + edit_turns + [submit_turn]

    traj_path = output_dir / "sft_traj.json"
    traj_path.write_text(json.dumps(final_traj, indent=2))
    (output_dir / "memo.json").write_text(json.dumps({"memo": memo.content}, indent=2))
    (output_dir / "meta.json").write_text(json.dumps({
        "case": case.model_dump(mode="json"),
        "trim_turn": trim_turn,
        "edit_turns_added": len(edit_turns),
        "memo_model": memo_model,
    }, indent=2))

    return SynthesisResult(
        case=case,
        memo=memo.content,
        traj_path=traj_path,
        trim_turn=trim_turn,
        edit_turns_added=len(edit_turns),
        status="ok",
    )
