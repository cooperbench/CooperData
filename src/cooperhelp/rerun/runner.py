from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from cooperbench.agents.registry import get_runner
from cooperbench.utils import get_image_name

from cooperhelp.models import RegressionCase, RerunResult

_COOP_SYSTEM_HEADER = """\
**SCENARIO**: You are working on separate branches implementing different features, \
but your implementations will be tested by 2-way merging both branches to main. \
You must prevent any merge conflicts.

**COORDINATION REQUIREMENTS**:
* Communicate with the other agent about which files and sections you are modifying
* Coordinate on shared files to avoid conflicting edits
* Do NOT duplicate imports, variable declarations, or class members the other agent adds

"""

_MEMO_SECTION = """\

---
**MESSAGE FROM AGENT2 (received before you started)**:

{memo}

---

"""


def build_task_description(feature_md: str, memo: str | None = None) -> str:
    desc = _COOP_SYSTEM_HEADER
    if memo:
        desc += _MEMO_SECTION.format(memo=memo)
    return desc + feature_md


def _model_config_override() -> dict | None:
    """Return config override to wire up OPENAI_API_BASE/KEY when set in env."""
    api_base = os.environ.get("OPENAI_API_BASE")
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_base:
        return None
    extra_kwargs: dict = {"api_base": api_base}
    if api_key:
        extra_kwargs["api_key"] = api_key
    return {"model": {"model_kwargs": {"drop_params": True, **extra_kwargs}}}


def run_with_injected_memo(
    case: RegressionCase,
    memo: str,
    cooperbench_dataset_dir: Path,
    agent_runner: str,
    agent_model: str,
    redis_url: str,
    output_dir: Path,
) -> RerunResult:
    output_dir.mkdir(parents=True, exist_ok=True)

    run_id = uuid.uuid4().hex[:8]

    feature_md_path = (
        cooperbench_dataset_dir
        / case.repo
        / f"task{case.task_id}"
        / f"feature{case.feature1_id}"
        / "feature.md"
    )
    task_description = build_task_description(feature_md_path.read_text(), memo)

    runner = get_runner(agent_runner)
    result = runner.run(
        task=task_description,
        image=get_image_name(case.repo, case.task_id),
        agent_id="agent1",
        agents=["agent1", "agent2"],
        comm_url=f"{redis_url}#run:{run_id}",
        messaging_enabled=True,
        model_name=agent_model,
        config=_model_config_override(),
        log_dir=str(output_dir / "agent1_run"),
    )

    traj_path = output_dir / "midtraining_traj_agent1.json"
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

