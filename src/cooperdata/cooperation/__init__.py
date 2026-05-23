"""2-agent cooperation trajectories.

Produces dialogue + action + reward trajectories from two LLMs talking
to each other under information asymmetry.

End-to-end pipeline::

    harness.generate(seed)  →  harness.rollout(task)  →  Trajectory

A *task* plugs in by subclassing :class:`TaskHarness` and registering
itself via :func:`register_task`. The harness owns generation, rollout,
and grading — different tasks can have different action spaces, turn
patterns, and graders, without touching shared code.

Shared layer:

  * :class:`CoopTask` — pure-data instance (serialisable to ``spec.json``)
  * :class:`Trajectory` — output format (dialogue + reward, per rollout)
  * helpers in :mod:`cooperdata.cooperation.rollouts` for common
    rollout patterns (turn-taking 2-agent JSON tool calls, etc.)

The first concrete task is
:mod:`cooperdata.cooperation.tasks.asym_grid` — a faithful reimpl of
the AsymPuzl puzzle (Cadet et al., 2025).

Output layout::

    dataset/cooperation/<task_name>/instance_NNNN/
        spec.json
        solution.json
        trajectories/
            <run_id>.json
"""

from cooperdata.cooperation.harness import TaskHarness
from cooperdata.cooperation.registry import (
    get_task_harness,
    list_tasks,
    register_task,
)
from cooperdata.cooperation.task import CoopTask
from cooperdata.cooperation.trajectory import Trajectory, Turn

__all__ = [
    "CoopTask",
    "TaskHarness",
    "Trajectory",
    "Turn",
    "get_task_harness",
    "list_tasks",
    "register_task",
]
