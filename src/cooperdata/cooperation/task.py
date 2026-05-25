"""CoopTask — pure data describing one info-asymmetric instance.

The *behavior* (how to roll it out, how to grade) lives on the
:class:`~cooperdata.cooperation.harness.TaskHarness`. This split keeps
the on-disk spec a serialisable dataclass with no Python callables to
worry about, and lets each task swap in its own harness/grader without
touching shared code.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class CoopTask:
    """One asymmetric-info instance. Pure data — no callables.

    Attributes:
        instance_id: e.g. ``"instance_0042"``.
        task_name: registry key, e.g. ``"asym_grid"``. Used to rehydrate
            the right Harness when loading from disk.
        agents: ordered list of agent IDs participating.
        system_prompts: ``{agent_id: prompt}``. Asymmetry lives here:
            each prompt embeds that agent's private observation.
        public_obs: shared context (action schema, shared rules,
            scratch state for the harness to render mid-rollout).
        solution: ground truth held by the runtime. Never sent to
            agents; only the harness's grader sees it.
        metadata: free-form (seed, difficulty, generator version, tags).
    """

    instance_id: str
    task_name: str
    agents: list[str]
    system_prompts: dict[str, str]
    public_obs: dict[str, Any]
    solution: Any
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        missing = [a for a in self.agents if a not in self.system_prompts]
        if missing:
            raise ValueError(f"system_prompts missing for agents {missing}")

    # ---- on-disk format ----------------------------------------------------
    #
    # spec.json + solution.json are split so loaders serving instances to
    # agents can omit the solution.

    def to_dir(self, root: Path) -> Path:
        out = root / self.instance_id
        out.mkdir(parents=True, exist_ok=True)
        spec = {
            "instance_id": self.instance_id,
            "task_name": self.task_name,
            "agents": self.agents,
            "system_prompts": self.system_prompts,
            "public_obs": self.public_obs,
            "metadata": self.metadata,
        }
        (out / "spec.json").write_text(json.dumps(spec, indent=2, sort_keys=True))
        (out / "solution.json").write_text(json.dumps({"solution": self.solution}, indent=2, sort_keys=True))
        return out

    @classmethod
    def from_dir(cls, instance_dir: Path) -> CoopTask:
        spec = json.loads((instance_dir / "spec.json").read_text())
        sol = json.loads((instance_dir / "solution.json").read_text())["solution"]
        return cls(
            instance_id=spec["instance_id"],
            task_name=spec["task_name"],
            agents=spec["agents"],
            system_prompts=spec["system_prompts"],
            public_obs=spec["public_obs"],
            solution=sol,
            metadata=spec.get("metadata", {}),
        )
