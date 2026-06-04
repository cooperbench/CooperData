from __future__ import annotations

import json
import re
from pathlib import Path

import unidiff

from cooperhelp.models import FailurePoint, RegressionCase

_MODELS = ["claude", "gpt5", "minimax", "qwen_coder", "qwen"]
_K_VALUES = [1, 2, 3]


def _parse_feature_pair(dirname: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"feature(\d+)_feature(\d+)", dirname)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def _all_failed(result: dict) -> bool:
    return not (result.get("naive_ok") or result.get("union_ok") or result.get("llm_ok"))


def _any_passed(result: dict) -> bool:
    return result.get("naive_ok") or result.get("union_ok") or result.get("llm_ok")


def _agent2_conflict_files(patch_text: str) -> set[str]:
    """Return relative file paths modified by Agent 2's patch."""
    try:
        return {pf.path for pf in unidiff.PatchSet(patch_text)}
    except Exception:
        return set()


def find_failure_point(
    traj: list[dict],
    agent2_patch_text: str | None = None,
) -> FailurePoint | None:
    """
    Find the first Agent 1 edit that conflicts with Agent 2's patch and return
    the last inter-agent message received before that edit.

    When no file-level overlap exists (semantic conflict) or no patch is supplied,
    falls back to the last-message + final-edit heuristic.
    """
    conflict_files = _agent2_conflict_files(agent2_patch_text) if agent2_patch_text else set()

    last_msg: str | None = None
    last_msg_turn: int = 0
    final_edit_path: str | None = None

    # Last message seen before the first conflicting edit is found
    msg_before_conflict: str | None = None

    conflict_edit_path: str | None = None
    conflict_turn: int | None = None

    for i, turn in enumerate(traj):
        is_inter_agent_msg = (
            turn.get("source") == "user"
            and turn.get("action") == "message"
            and "[Inter-agent message]" in str(turn.get("message", ""))
        )
        if is_inter_agent_msg:
            last_msg = turn["message"]
            last_msg_turn = i
            if conflict_turn is None:
                msg_before_conflict = last_msg

        if turn.get("action") == "edit":
            args = turn.get("args", {})
            if isinstance(args, dict):
                edit_path = args.get("path") or args.get("file") or ""
                final_edit_path = edit_path or final_edit_path

                if conflict_turn is None and conflict_files and edit_path:
                    # Strip container prefix so path is relative to repo root
                    normalized = re.sub(r"^/workspace/", "", edit_path).lstrip("/")
                    if any(cf in normalized or normalized in cf for cf in conflict_files):
                        conflict_edit_path = edit_path
                        conflict_turn = i

    if last_msg is None and final_edit_path is None:
        return None

    if conflict_turn is not None:
        return FailurePoint(
            last_received_message=msg_before_conflict,
            final_edit_path=conflict_edit_path,
            turn_index=conflict_turn,
        )

    # Fallback: no file overlap found (semantic conflict or no patch provided)
    return FailurePoint(
        last_received_message=last_msg,
        final_edit_path=final_edit_path,
        turn_index=last_msg_turn,
    )


def load_regressions(coopertraj_dir: Path) -> list[RegressionCase]:
    """
    Scan coopertraj/coop and coopertraj/coop_wo_comm to find cases where
    coop fails but coop_wo_comm succeeds for the same (repo, task, f1, f2, model, k).
    """
    coop_dir = coopertraj_dir / "coop"
    wo_comm_dir = coopertraj_dir / "coop_wo_comm"

    if not coop_dir.is_dir():
        raise FileNotFoundError(f"Expected coop directory at {coop_dir}")
    if not wo_comm_dir.is_dir():
        raise FileNotFoundError(f"Expected coop_wo_comm directory at {wo_comm_dir}")

    cases: list[RegressionCase] = []

    for repo_dir in sorted(coop_dir.iterdir()):
        if not repo_dir.is_dir():
            continue
        repo = repo_dir.name
        wo_comm_repo = wo_comm_dir / repo

        for task_dir in sorted(repo_dir.iterdir()):
            if not task_dir.is_dir():
                continue
            m = re.fullmatch(r"task(\d+)", task_dir.name)
            if not m:
                continue
            task_id = int(m.group(1))
            wo_comm_task = wo_comm_repo / task_dir.name

            for model in _MODELS:
                for k in _K_VALUES:
                    coop_results_file = task_dir / f"aggregated_results_{model}_k{k}.json"
                    wo_comm_results_file = wo_comm_task / f"aggregated_results_{model}_k{k}.json"

                    if not coop_results_file.exists() or not wo_comm_results_file.exists():
                        continue

                    coop_results = json.loads(coop_results_file.read_text())
                    wo_comm_results = json.loads(wo_comm_results_file.read_text())

                    # Index wo_comm results by (f1, f2)
                    wo_comm_index: dict[tuple[int, int], dict] = {}
                    for r in wo_comm_results.get("detailed_results", []):
                        key = (r["feature1_id"], r["feature2_id"])
                        wo_comm_index[key] = r

                    for result in coop_results.get("detailed_results", []):
                        f1 = result["feature1_id"]
                        f2 = result["feature2_id"]
                        pair_key = (f1, f2)

                        if not _all_failed(result):
                            continue
                        wo_comm_result = wo_comm_index.get(pair_key)
                        if wo_comm_result is None or not _any_passed(wo_comm_result):
                            continue

                        # Both paths must exist
                        pair_dir = task_dir / f"feature{f1}_feature{f2}"
                        traj_path = pair_dir / f"execution_traj_{model}_k{k}_feature{f1}.json"
                        wo_comm_pair = wo_comm_task / f"feature{f1}_feature{f2}"
                        patch_f2 = wo_comm_pair / f"patch_{model}_k{k}_feature{f2}.patch"

                        if not traj_path.exists() or not patch_f2.exists():
                            continue

                        traj = json.loads(traj_path.read_text())
                        failure_point = find_failure_point(traj, patch_f2.read_text())

                        cases.append(
                            RegressionCase(
                                repo=repo,
                                task_id=task_id,
                                feature1_id=f1,
                                feature2_id=f2,
                                model=model,
                                k=k,
                                coop_traj_path=traj_path,
                                coop_wo_comm_patch_f2=patch_f2,
                                failure_point=failure_point,
                            )
                        )

    return cases
