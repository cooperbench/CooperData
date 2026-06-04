from __future__ import annotations

import json
import uuid
from pathlib import Path

from cooperbench.agents.registry import get_runner
from cooperbench.infra.redis import ensure_redis
from cooperbench.utils import get_image_name

from cooperhelp.models import RegressionCase, RerunResult
from cooperhelp.rerun.seeder import seed_redis_message

_COOP_SYSTEM_HEADER = """\
**SCENARIO**: You are working on separate branches implementing different features, \
but your implementations will be tested by 2-way merging both branches to main. \
You must prevent any merge conflicts.

**COORDINATION REQUIREMENTS**:
* Communicate with the other agent about which files and sections you are modifying
* Coordinate on shared files to avoid conflicting edits
* Do NOT duplicate imports, variable declarations, or class members the other agent adds

"""


def build_task_description(feature_md: str) -> str:
    return _COOP_SYSTEM_HEADER + feature_md


def run_with_injected_memo(
    case: RegressionCase,
    memo: str,
    cooperbench_dataset_dir: Path,
    agent_runner: str,
    agent_model: str,
    redis_url: str,
    backend: str,
    output_dir: Path,
) -> RerunResult:
    output_dir.mkdir(parents=True, exist_ok=True)

    run_id = uuid.uuid4().hex[:8]
    namespaced_redis = f"{redis_url}#run:{run_id}"

    ensure_redis(redis_url)
    seed_redis_message(redis_url, run_id, memo)

    feature_md_path = (
        cooperbench_dataset_dir
        / case.repo
        / f"task{case.task_id}"
        / f"feature{case.feature1_id}"
        / "feature.md"
    )
    task_description = build_task_description(feature_md_path.read_text())

    runner = get_runner(agent_runner)
    result = runner.run(
        task=task_description,
        image=get_image_name(case.repo, case.task_id),
        agent_id="agent1",
        agents=["agent1", "agent2"],
        comm_url=namespaced_redis,
        messaging_enabled=True,
        model_name=agent_model,
        log_dir=str(output_dir / "agent1_run"),
    )

    traj_path = output_dir / "sft_traj_agent1.json"
    traj_path.write_text(json.dumps(result.messages, indent=2))

    agent2_patch = case.coop_wo_comm_patch_f2.read_text()

    return RerunResult(
        case=case,
        memo=memo,
        agent1_patch=result.patch,
        agent2_patch=agent2_patch,
        traj_path=traj_path,
        cost=result.cost,
        status=result.status,
    )
