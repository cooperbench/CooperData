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
import litellm
from litellm.utils import trim_messages
print(sys.path)
sys.path.append(str(Path(__file__).parent / "marble_utils"))
from marble.configs.config import Config
from marble.engine.engine import Engine
import copy

TASK_DIR = Path(__file__).parent / "marble_utils" / "database_configs"
TASKS = sorted(TASK_DIR.glob("gpt-3.5-turbo*"))
print(len(TASKS))

@register_task("marble_db")
class MarbleDBHarness(TaskHarness):

    def __init__(self) -> None:
        pass

    def generate(self, *, seed: int = 0, instance_id: str | None = None, **_: Any) -> CoopTask:
        task_path = TASKS[seed % len(TASKS)]
        return CoopTask(
            instance_id=instance_id or f"instance_{seed:04d}",
            task_name=self.task_name,
            agents=["model", "judge"],
            system_prompts={
                "model": "",
                "judge": ""
            },
            public_obs={
                "config_path": str(task_path)
            },
            solution={},
            metadata={},
        )

    def grade(self, task: CoopTask, proposal: Any) -> tuple[bool, float]:

        # Validate required fields
        if "planning_scores" not in proposal or "communication_scores" not in proposal:
            return 0, 0

        if "task_evaluation" not in proposal or not proposal["task_evaluation"]:
            return 0, 0

        # Calculate collaboration score
        # planning_scores = proposal["planning_scores"]
        # communication_scores = proposal["communication_scores"]
        # planning_avg = sum(planning_scores) / len(planning_scores)
        # communication_avg = sum(communication_scores) / len(communication_scores)
        # collaboration_score = (planning_avg + communication_avg) / 2

        # Process task evaluation
        task_eval = proposal["task_evaluation"]
        gold_labels = task_eval.get("root_cause", [])

        predicted_labels = [label.strip() for label in proposal["response"].split("\n")]

        # Compare predictions with the gold label
        match_count = sum(g in predicted_labels for g in gold_labels)

        return match_count == len(gold_labels), match_count / len(gold_labels) if gold_labels else 0

    def rollout(
        self,
        task: CoopTask,
        *,
        models: dict[str, str],
        max_turns: int = 16,
        **_: Any,
    ) -> Trajectory:

        config = Config.load(task.public_obs["config_path"])
        config.llm = models["model"]

        engine = Engine(config)
        engine.start()
        
        proposal = copy.deepcopy(engine.summary_data)
        save_dir = f"logs/marble_db/{task.instance_id}"
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)
        filename = f"{save_dir}/original.json"
        with open(filename, "w") as jsonl_file:
            json.dump(proposal, jsonl_file, indent=4)

        predicted = proposal["task_evaluation"].get("predicted", "")
        prompt = (
            f"{predicted}\n\n"
            f"From the text above, please identify the two predicted root causes of the issue.\n\n"
            f"Please print each of them in the form they appear in two separate lines."
            f"I have a very rudimentary system, so if it is not in the exact form, it will crash."
        )
        messages = [{"role": "user", "content": prompt}]
        completion = litellm.completion(
            model=models["judge"],
            messages=trim_messages(
                messages, model=models["judge"], max_tokens=int(16384 * 0.6)
            ),
            max_tokens=512,
            temperature=0.0,
        )
        response = completion.choices[0].message.content.strip()
        proposal["response"] = response

        agents = [agent.agent_id for agent in engine.agents]
        traj = Trajectory.new(
            task_name=task.task_name,
            instance_id=task.instance_id,
            agents=agents,
            models=models,
        )
        all_turns = []
        for agent in engine.agents:
            all_turns.extend(agent.histories)
        # sort agent_histories by timestamp
        all_turns.sort(key=lambda x: x.get("timestamp", 0))
        for turn in all_turns:
            traj.turns.append(Turn(speaker=turn["agent_id"], content=turn["response"], action=turn["tool_call"], cost_usd=turn["cost"]))
            traj.total_cost_usd += turn["cost"]

        traj.stop_reason = "solved"
        traj.correct, traj.score = self.grade(task, proposal)
        
        traj.histories = {}
        for agent in engine.agents:
            traj.histories[agent.agent_id] = copy.deepcopy(agent.histories)
        return traj

