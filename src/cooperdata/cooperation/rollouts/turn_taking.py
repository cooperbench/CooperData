"""Generic turn-taking rollout for 2-agent JSON-action tasks.

Most info-asymmetric puzzles fit the same loop:

    repeat:
        agent_i posts a chat message + structured action
        env applies the action, optionally injects feedback
        check the harness-defined done() predicate
    until done() or max_turns exceeded

This helper implements exactly that. The harness customises behaviour
through callbacks (``parse_action``, ``apply_action``, ``done``,
``feedback``) without subclassing.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

import litellm

from cooperdata.cooperation.task import CoopTask
from cooperdata.cooperation.trajectory import Trajectory, Turn

logger = logging.getLogger(__name__)


class ActionParser(Protocol):
    def __call__(self, raw: str) -> tuple[dict[str, Any] | None, str | None]:
        """Parse the assistant text. Returns ``(action, parse_error)``.

        ``action`` is the structured payload (dict) on success;
        ``parse_error`` is a human-readable hint to send back to the
        agent on failure. Exactly one of the two is non-None.
        """


@dataclass
class TurnTakingConfig:
    """Knobs for :func:`run`.

    Attributes:
        max_turns: hard cap on agent messages across both agents.
        temperature: passed to litellm.
        first_speaker: which agent goes first. Defaults to
            ``task.agents[0]``.
        response_format: optional litellm response_format. Default JSON
            object — most action schemas are dict-shaped.
    """

    max_turns: int = 16
    temperature: float = 0.7
    first_speaker: str | None = None
    response_format: dict | None = field(
        default_factory=lambda: {"type": "json_object"}
    )


def run(
    *,
    task: CoopTask,
    models: dict[str, str],
    parse_action: ActionParser,
    apply_action: Callable[[str, dict[str, Any]], None] | None = None,
    done: Callable[[], tuple[bool, Any]],
    feedback: Callable[[str, dict[str, Any] | None, str | None], str] | None = None,
    grader: Callable[[Any], tuple[bool, float]],
    config: TurnTakingConfig | None = None,
) -> Trajectory:
    """Run a turn-taking 2-agent rollout.

    Args:
        task: the instance to play.
        models: ``{agent_id: model_name}`` for litellm.
        parse_action: turn raw assistant text into a structured action
            (or a parse-error message to feed back).
        apply_action: side-effecting hook for the harness to update its
            internal state (e.g. record latest hypothesis). Optional.
        done: zero-arg predicate returning ``(is_done, proposal)``.
            ``proposal`` is what gets passed to ``grader`` when done.
        feedback: optional ``(speaker, action, parse_error) -> str``.
            The string is appended as a ``user`` message to the *next*
            speaker's history. Default: minimal "OK" / parse-error echo.
        grader: ``(proposal) -> (correct, score)``.
        config: knobs (max turns, temperature, first speaker).

    Returns:
        Populated :class:`Trajectory` (with ``correct``/``score`` set).
    """
    cfg = config or TurnTakingConfig()
    if set(models) != set(task.agents):
        raise ValueError(f"models keys {sorted(models)} != task.agents {task.agents}")

    traj = Trajectory.new(
        task_name=task.task_name,
        instance_id=task.instance_id,
        agents=task.agents,
        models=models,
    )

    # Per-agent message history. Each starts with its private system prompt.
    histories: dict[str, list[dict[str, str]]] = {
        a: [{"role": "system", "content": task.system_prompts[a]}] for a in task.agents
    }

    speaker = cfg.first_speaker or task.agents[0]
    if speaker not in task.agents:
        raise ValueError(f"first_speaker {speaker!r} not in agents {task.agents}")
    other = lambda s: task.agents[1 - task.agents.index(s)]  # noqa: E731 — only valid for 2 agents

    if len(task.agents) != 2:
        # turn_taking helper is 2-agent only by design. Multi-agent tasks
        # should write their own rollout loop.
        raise ValueError(
            f"turn_taking.run expects exactly 2 agents, got {task.agents}. "
            "Implement TaskHarness.rollout directly for >2 agents."
        )

    last_proposal: Any = None
    stop_reason = "max_turns"

    for turn_idx in range(cfg.max_turns):
        try:
            resp = litellm.completion(
                model=models[speaker],
                messages=histories[speaker],
                temperature=cfg.temperature,
                response_format=cfg.response_format,
            )
        except Exception as e:
            logger.warning("LLM call failed for %s on turn %d: %s", speaker, turn_idx, e)
            stop_reason = f"llm_error: {e}"
            break

        try:
            cost = float(litellm.completion_cost(completion_response=resp) or 0.0)
        except Exception:
            cost = 0.0
        traj.total_cost_usd += cost

        raw = resp.choices[0].message.content or ""
        action, parse_err = parse_action(raw)

        # Append assistant's own turn to its history (so it sees its prior moves).
        histories[speaker].append({"role": "assistant", "content": raw})

        traj.turns.append(
            Turn(speaker=speaker, content=raw, action=action, cost_usd=cost)
        )

        if action is not None and apply_action is not None:
            try:
                apply_action(speaker, action)
            except Exception as e:
                logger.warning("apply_action failed (%s): %s", speaker, e)
                parse_err = f"action rejected: {e}"

        # Build the feedback the *other* agent will see on its next turn.
        if feedback is not None:
            fb = feedback(speaker, action, parse_err)
        else:
            fb = parse_err or f"{speaker} acted."
        histories[other(speaker)].append({"role": "user", "content": fb})

        # Check terminal condition.
        is_done, proposal = done()
        last_proposal = proposal
        if is_done:
            stop_reason = "solved"
            break

        speaker = other(speaker)

    traj.stop_reason = stop_reason
    traj.proposal = last_proposal
    if last_proposal is not None:
        traj.correct, traj.score = grader(last_proposal)
    else:
        traj.correct, traj.score = False, 0.0
    # Hand each agent's full message history to the writer so it can emit
    # cooperbench-shaped per-agent traj files.
    traj.histories = {a: list(histories[a]) for a in task.agents}
    return traj
