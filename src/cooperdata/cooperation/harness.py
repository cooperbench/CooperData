"""TaskHarness — the plug-in unit for one cooperation data source.

A harness owns three things:

  * **generate** — build :class:`CoopTask` instances from a seed
  * **rollout** — run two (or more) LLM agents on one instance and
    return a :class:`Trajectory`
  * **grade**   — given a final proposal (or the trajectory itself),
    return ``(correct, score)``

Different tasks have different action spaces, turn-taking patterns,
termination rules, and grader semantics — all of that is the harness's
business. The shared layer only guarantees the trajectory format and
the registry plumbing.

Most tasks fit a "two agents alternate JSON tool-calls until done"
pattern; for those, the helper in
:mod:`cooperdata.cooperation.rollouts.turn_taking` does the heavy
lifting and the harness only writes ``generate`` + ``grade``. Weird
tasks (>2 agents, async messaging, multimodal, container-grounded)
override ``rollout`` and call whatever they need.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from cooperdata.cooperation.task import CoopTask
from cooperdata.cooperation.trajectory import Trajectory


class TaskHarness(ABC):
    """Plug-in unit for a cooperation-data task.

    Concrete subclasses are registered via
    :func:`cooperdata.cooperation.registry.register_task`.

    Attributes:
        task_name: must match the registry key. Used for error messages
            and to stamp generated instances.
    """

    task_name: str

    @abstractmethod
    def generate(self, *, seed: int = 0, **cfg: Any) -> CoopTask:
        """Build one instance. Deterministic in ``seed``."""

    @abstractmethod
    def rollout(
        self,
        task: CoopTask,
        *,
        models: dict[str, str],
        max_turns: int = 16,
        **cfg: Any,
    ) -> Trajectory:
        """Run a 2-agent (or more) rollout on ``task``.

        ``models`` maps each ``agent_id`` (from ``task.agents``) to a
        litellm-compatible model name. Implementations must populate
        the returned :class:`Trajectory` with all turns and call
        :meth:`grade` to fill ``correct`` / ``score`` before returning.
        """

    @abstractmethod
    def grade(self, task: CoopTask, proposal: Any) -> tuple[bool, float]:
        """Return ``(is_correct, score in [0, 1])`` for ``proposal``."""
