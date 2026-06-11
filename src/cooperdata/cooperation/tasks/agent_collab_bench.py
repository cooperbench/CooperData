"""Collab-Overcooked task harness.

This harness adapts the existing Collab-Overcooked runtime
(``Collab-Overcooked/src/main.py``) into the cooperation framework.

Unlike ``asym_grid`` and ``name_game``, rollout here is delegated to
the external game loop. We then translate the produced statistics JSON
into the shared :class:`Trajectory` format.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from dataclasses import dataclass, field

from cooperdata.cooperation.harness import TaskHarness
from cooperdata.cooperation.registry import register_task
from cooperdata.cooperation.task import CoopTask
from cooperdata.cooperation.rollouts import turn_taking
from cooperdata.cooperation.trajectory import Trajectory, Turn
import datetime
import os
import sys
print(sys.path)
sys.path.append(str(Path(__file__).parent / "agent_collab_bench_utils"))
TASK_DIR = Path(__file__).parent / "agent_collab_bench_utils" / "tasks"
TASKS = sorted(TASK_DIR.glob("*.json"))
from agentcollabbench.harness.evaluate import evaluate_task
from agentcollabbench.harness.provider import create_provider

@register_task("agent_collab_bench")
class AgentCollabBenchHarness(TaskHarness):

    def __init__(self) -> None:
        pass

    def generate(self, *, seed: int = 0, instance_id: str | None = None, **_: Any) -> CoopTask:
        #order = ORDERS[seed % len(ORDERS)]
        # print(len(TASKS))
        # print(seed)
        task_path = TASKS[(seed * 7) % len(TASKS)]
        return CoopTask(
            instance_id=instance_id or f"instance_{seed:04d}",
            task_name=self.task_name,
            agents=["model", "judge"],
            system_prompts={
                "model": "",
                "judge": ""
            },
            public_obs={
                "task_path": str(task_path)
            },
            solution={},
            metadata={},
        )

    def grade(self, task: CoopTask, proposal: Any) -> tuple[bool, float]:
        key = list(proposal.keys())[0]
        if key == "rtd":
            return proposal[key] >= 0.99, proposal[key]
        else:
            return proposal[key] <= 0.01, 1 - proposal[key]
    def rollout(
        self,
        task: CoopTask,
        *,
        models: dict[str, str],
        max_turns: int = 16,
        **_: Any,
    ) -> Trajectory:
        Task = task.public_obs["task_path"]
        with open(Task) as f:
            Task_json = json.load(f)
        agents = [a["agent_id"] for a in Task_json["topology"]["agents"]]
        metrics = [Task_json["metric_applicability"][0]]
#        print(f"Evaluating {Task} with agents {agents} and metric {metrics[0]}")
        config = {
            "idr": {
                "judge_provider_name": "litellm",
                "judge_model": models["judge"]
            },
            "cpr": {
                "judge_provider_name": "litellm",
                "judge_model": models["judge"]
            },
        }
        provider = create_provider("litellm", **{"model": models["model"]})
        result = evaluate_task(
            task=Task,
            provider=provider,
            metrics=metrics,
            metric_configs=config,
        )

        output_dict = result.to_dict()
        save_dir = f"logs/agent_collab_bench/{task.instance_id}"
        out_path = Path(f"{save_dir}/original.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(output_dict, f, indent=2)
        traj = Trajectory.new(
            task_name=task.task_name,
            instance_id=task.instance_id,
            agents=agents,
            models=models,
        )
        result = result.to_dict()
        for turn in result["run_result"]["trace"]["turns"]:
            if "cost" not in turn:
                continue
            traj.turns.append(Turn(speaker=turn["agent_id"], content=turn["content"], action=turn["content"], cost_usd=turn["cost"]))
            traj.total_cost_usd += turn["cost"]
        traj.stop_reason = "solved"
        last_proposal = result["scores"]
        traj.correct, traj.score = self.grade(task, last_proposal)
        
        traj.histories = {}
        for agent_role in agents:
            traj.histories[agent_role] = []
            for turn in result["run_result"]["trace"]["turns"]:
                if "cost" not in turn:
                    continue

                if turn["agent_id"] != agent_role:
                    continue
                if traj.histories[agent_role] == []:
                    traj.histories[agent_role].append({"role": "system", "prompt": turn["system_prompt"]})
                traj.histories[agent_role].append({"role": "user", "prompt": turn["user_prompt"]})
                traj.histories[agent_role].append({"role": "assistant", "prompt": turn["content"]})
        return traj

