from __future__ import annotations

import json
from pathlib import Path

from cooperbench.eval.sandbox import test_merged

from cooperhelp.models import RerunResult


def evaluate_and_export(
    rerun: RerunResult,
    output_dir: Path,
    backend: str = "docker",
    timeout: int = 600,
) -> bool:
    """
    Test the merged patch and export SFT data to output_dir if both features pass.
    Returns True if exported, False otherwise.
    """
    case = rerun.case
    result = test_merged(
        repo_name=case.repo,
        task_id=case.task_id,
        feature1_id=case.feature1_id,
        feature2_id=case.feature2_id,
        patch1=rerun.agent1_patch,
        patch2=rerun.agent2_patch,
        timeout=timeout,
        backend=backend,
    )

    if not result.get("both_passed"):
        return False

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "midtraining_traj_agent1.json").write_text(rerun.traj_path.read_text())
    (output_dir / "memo.json").write_text(json.dumps({"memo": rerun.memo}, indent=2))
    (output_dir / "eval.json").write_text(json.dumps(result, indent=2))
    return True
