from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from cooperhelp.models import RegressionCase

logger = logging.getLogger(__name__)


def _get_image_name(repo: str, task_id: int) -> str:
    repo_clean = repo.replace("_task", "").replace("_", "-")
    return f"akhatua/cooperbench-{repo_clean}:task{task_id}"


def _image_exists(image: str) -> bool:
    return subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0


def _build_image(repo: str, task_id: int, dataset_dir: Path) -> tuple[bool, str]:
    from cooperdata.generation.ingest.onboard import build_task_image
    return build_task_image(repo, task_id, dataset_dir=dataset_dir)


def _approx_tokens(traj_path: Path) -> int:
    """Approximate token count from agent1_traj.json message lengths (chars / 4)."""
    try:
        traj = json.loads(traj_path.read_text())
        total_chars = sum(len(str(m.get("content", ""))) for m in traj.get("messages", []))
        return total_chars // 4
    except Exception:
        return 0


def evaluate_case(
    case: RegressionCase,
    output_dir: Path,
    dataset_dir: Path,
    backend: str = "docker",
    auto_build: bool = True,
    timeout: int = 600,
) -> dict:
    """Run merge+test evaluation for a synthesized case.

    Uses the ground-truth feature patch (gt_patch_f1) as Agent 1's patch —
    this is the validated correct implementation from cooperbench/dataset/.
    Merges it with Agent 2's coop_wo_comm patch and runs both test suites.

    Writes result.json to output_dir and returns the result dict.
    """
    result_path = output_dir / "result.json"

    if not (output_dir / "agent1_traj.json").exists():
        result = _error_result("agent1_traj.json not found — run synthesize first")
        result_path.write_text(json.dumps(result, indent=2))
        return result

    # Use the ground-truth patch directly — it is validated correct by construction
    task_dir = dataset_dir / case.repo / f"task{case.task_id}"
    gt_patch_f1_path = task_dir / f"feature{case.feature1_id}" / "feature.patch"
    if not gt_patch_f1_path.exists():
        result = _error_result(f"Ground-truth patch not found: {gt_patch_f1_path}")
        result_path.write_text(json.dumps(result, indent=2))
        return result

    patch1 = gt_patch_f1_path.read_text()

    gt_patch_f2_path = task_dir / f"feature{case.feature2_id}" / "feature.patch"
    if not gt_patch_f2_path.exists():
        result = _error_result(f"Ground-truth patch not found: {gt_patch_f2_path}")
        result_path.write_text(json.dumps(result, indent=2))
        return result
    patch2 = gt_patch_f2_path.read_text()

    combined_path = task_dir / "combined.patch"
    if combined_path.exists():
        from cooperhelp.synthesize.split_patch import split_combined_patch
        patch1, patch2 = split_combined_patch(
            combined_patch=combined_path.read_text(),
            feature1_patch=patch1,
            feature2_patch=patch2,
        )

    # Ensure Docker image exists
    image = _get_image_name(case.repo, case.task_id)
    if not _image_exists(image):
        if not auto_build:
            result = _error_result(f"Docker image not found: {image}. Pass auto_build=True to build it.")
            result_path.write_text(json.dumps(result, indent=2))
            return result
        logger.info("Building missing image %s …", image)
        ok, err = _build_image(case.repo, case.task_id, dataset_dir)
        if not ok:
            result = _error_result(f"Docker build failed for {image}: {err}")
            result_path.write_text(json.dumps(result, indent=2))
            return result

    # Load test patches directly from dataset_dir (bypasses cooperdata's DEFAULT_DATASET_DIR)
    task_dir = dataset_dir / case.repo / f"task{case.task_id}"
    tests1_path = task_dir / f"feature{case.feature1_id}" / "tests.patch"
    tests2_path = task_dir / f"feature{case.feature2_id}" / "tests.patch"
    if not tests1_path.exists():
        result = _error_result(f"Tests patch not found: {tests1_path}")
        result_path.write_text(json.dumps(result, indent=2))
        return result
    if not tests2_path.exists():
        result = _error_result(f"Tests patch not found: {tests2_path}")
        result_path.write_text(json.dumps(result, indent=2))
        return result

    from cooperdata.eval.backends import get_backend
    from cooperdata.eval.sandbox import merge_and_test

    eval_backend = get_backend(backend)
    sb = eval_backend.create_sandbox(image, timeout)
    try:
        eval_result = merge_and_test(
            sb=sb,
            patch1_content=patch1,
            patch2_content=patch2,
            tests1_content=tests1_path.read_text(),
            tests2_content=tests2_path.read_text(),
        )
    finally:
        sb.terminate()

    result = {
        "case": {
            "repo": case.repo,
            "task_id": case.task_id,
            "feature1_id": case.feature1_id,
            "feature2_id": case.feature2_id,
            "model": case.model,
            "run_name": case.run_name,
        },
        "merge": eval_result.get("merge"),
        "feature1": eval_result.get("feature1"),
        "feature2": eval_result.get("feature2"),
        "both_passed": eval_result.get("both_passed", False),
        "error": eval_result.get("error"),
        "patch1_lines": len(patch1.splitlines()),
        "patch2_lines": len(patch2.splitlines()),
        "approx_tokens": _approx_tokens(output_dir / "agent1_traj.json"),
    }

    result_path.write_text(json.dumps(result, indent=2))
    return result


def _error_result(msg: str) -> dict:
    return {
        "merge": None,
        "feature1": None,
        "feature2": None,
        "both_passed": False,
        "error": msg,
    }
