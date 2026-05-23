"""Trajectory format — cooperbench-coop-compatible per-agent layout.

A rollout produces:

    logs/<task_name>/<instance_id>/<run_id>/
        agent1_traj.json       # one file per agent, cooperbench shape
        agent2_traj.json
        result.json            # run summary (totals, duration, status)

Per-agent ``agent{i}_traj.json``::

    {
        "task_name":   <str>,           # e.g. "asym_grid"
        "instance_id": <str>,           # e.g. "instance_0007"
        "feature_id":  <int>,           # 1-based agent index — matches
                                        # cooperbench's per-feature convention
        "agent_id":    <str>,           # "agent1", "agent2", ...
        "role":        <str>,           # original role from task.agents (e.g. "alice")
        "model":       <str>,
        "status":      "solved" | "max_turns" | "llm_error" | ...,
        "cost":        <float>,         # USD, this agent's share
        "steps":       <int>,           # number of assistant turns by this agent
        "messages":    [ {role, content}, ... ],   # full chat as the agent saw it
        "action":      <dict | None>,   # final structured action, if any
    }

Run-level ``result.json``::

    {
        "task_name":     <str>,
        "instance_id":   <str>,
        "run_id":        <str>,
        "setting":       "coop",
        "started_at":    <iso8601>,
        "ended_at":      <iso8601>,
        "duration_seconds": <float>,
        "status":        "solved" | "max_turns" | "llm_error",
        "correct":       <bool>,
        "score":         <float>,
        "proposal":      <task-defined>,
        "agents": {
            "agent1": {feature_id, role, model, cost, steps, status},
            ...
        },
        "total_cost":    <float>,
        "total_steps":   <int>,
    }
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class Turn:
    """One agent's chat turn, plus a parsed structured action if any.

    Kept as an in-memory record so harness rollout logic has structured
    access to actions; the on-disk per-agent ``messages`` array is
    derived from these (plus the system prompt and per-turn feedback).
    """

    speaker: str
    content: str
    action: dict[str, Any] | None = None
    timestamp: float = field(default_factory=time.time)
    cost_usd: float = 0.0


@dataclass
class Trajectory:
    """One full rollout. Holds per-agent message histories so the writer
    can emit cooperbench-shaped per-agent traj files.
    """

    run_id: str
    task_name: str
    instance_id: str
    agents: list[str]                              # original role names, e.g. ["alice","bob"]
    models: dict[str, str]                         # {role: model_name}
    histories: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    turns: list[Turn] = field(default_factory=list)
    proposal: Any = None
    correct: bool | None = None
    score: float | None = None
    stop_reason: str = ""
    total_cost_usd: float = 0.0
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    ended_at: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def new(
        cls,
        *,
        task_name: str,
        instance_id: str,
        agents: list[str],
        models: dict[str, str],
    ) -> Trajectory:
        return cls(
            run_id=uuid.uuid4().hex[:12],
            task_name=task_name,
            instance_id=instance_id,
            agents=agents,
            models=dict(models),
        )

    # ---- on-disk format ----------------------------------------------------

    def to_dir(self, instance_dir: Path) -> Path:
        """Write ``<instance_dir>/<run_id>/{agent{i}_traj.json, result.json}``.

        Returns the run directory.
        """
        if not self.ended_at:
            self.ended_at = datetime.now().isoformat()

        run_dir = instance_dir / self.run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        # Per-agent cost = sum of cost_usd over that agent's turns. Final
        # action (last assistant turn's action) goes into the per-agent
        # file so downstream tooling can read it without parsing messages.
        per_agent_cost: dict[str, float] = {a: 0.0 for a in self.agents}
        per_agent_steps: dict[str, int] = {a: 0 for a in self.agents}
        per_agent_last_action: dict[str, dict | None] = {a: None for a in self.agents}
        for t in self.turns:
            per_agent_cost[t.speaker] += t.cost_usd
            per_agent_steps[t.speaker] += 1
            if t.action is not None:
                per_agent_last_action[t.speaker] = t.action

        agents_summary = {}
        for idx, role in enumerate(self.agents, start=1):
            agent_id = f"agent{idx}"
            traj = {
                "task_name": self.task_name,
                "instance_id": self.instance_id,
                "feature_id": idx,
                "agent_id": agent_id,
                "role": role,
                "model": self.models.get(role, ""),
                "status": self.stop_reason,
                "cost": per_agent_cost[role],
                "steps": per_agent_steps[role],
                "messages": self.histories.get(role, []),
                "action": per_agent_last_action[role],
            }
            (run_dir / f"{agent_id}_traj.json").write_text(json.dumps(traj, indent=2, default=str))
            agents_summary[agent_id] = {
                "feature_id": idx,
                "role": role,
                "model": self.models.get(role, ""),
                "cost": per_agent_cost[role],
                "steps": per_agent_steps[role],
                "status": self.stop_reason,
            }

        try:
            duration = (
                datetime.fromisoformat(self.ended_at) - datetime.fromisoformat(self.started_at)
            ).total_seconds()
        except Exception:
            duration = 0.0

        result = {
            "task_name": self.task_name,
            "instance_id": self.instance_id,
            "run_id": self.run_id,
            "setting": "coop",
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_seconds": duration,
            "status": self.stop_reason,
            "correct": self.correct,
            "score": self.score,
            "proposal": self.proposal,
            "agents": agents_summary,
            "total_cost": self.total_cost_usd,
            "total_steps": sum(per_agent_steps.values()),
            "metadata": self.metadata,
        }
        (run_dir / "result.json").write_text(json.dumps(result, indent=2, default=str))
        return run_dir
