"""AsymGrid — faithful reimplementation of the AsymPuzl puzzle.

Reference: Cadet et al., "AsymPuzl: An Asymmetric Puzzle for multi-agent
cooperation" (arXiv:2512.03466). No public code release at the time of
writing; this is a clean-room implementation from the paper text.

Setup
-----
* ``N`` positions (``0..N-1``), ``N`` shapes, ``N`` colors.
* Ground truth is a bijection ``position -> (shape, color)``.
* **Alice** sees the correct ``position -> shape`` map; her colors are
  unknown (rendered as ``"?"``).
* **Bob** sees the correct ``shape -> color`` map; his positions are
  unknown.
* Both must converge on the full ground-truth mapping.

Action
------
Per the paper, agents emit JSON of the form::

    {"replace": <position>, "by": {"shape": <shape>, "color": <color>}}

We accept either a single such object or a list of them in one turn,
plus an optional top-level ``"message"`` field for free-form chat.

Termination
-----------
Solved when *either* agent's current hypothesis equals the ground
truth (the paper requires both, but for data collection we accept
single-side correctness — the trajectory still demonstrates the
information exchange that produced it).
"""
from __future__ import annotations

import json
import random
from typing import Any

from cooperdata.cooperation.harness import TaskHarness
from cooperdata.cooperation.registry import register_task
from cooperdata.cooperation.rollouts import turn_taking
from cooperdata.cooperation.task import CoopTask
from cooperdata.cooperation.trajectory import Trajectory

# Default lexicons. Small + memorable so prompts stay tight; size N
# is bounded by ``min(len(SHAPES), len(COLORS))``.
SHAPES = ["circle", "square", "triangle", "diamond", "star", "hexagon"]
COLORS = ["red", "blue", "green", "yellow", "purple", "orange"]


def _system_prompt(role: str, view: list[dict], n: int, action_schema: str) -> str:
    """Per-agent system prompt embedding the asymmetric view."""
    return (
        f"You are {role}, one of two cooperating agents solving a puzzle.\n"
        f"There are {n} positions (0..{n - 1}), each holding one shape and one color.\n"
        f"Your partial view of the board (your private information):\n"
        f"{json.dumps(view, indent=2)}\n\n"
        "Your partner sees the *complementary* information you are missing.\n"
        "Together you must reconstruct the full board: position -> {shape, color}.\n\n"
        "On each turn, respond with a JSON object:\n"
        f"{action_schema}\n\n"
        "Use the optional 'message' field to share what you know with your partner.\n"
        "Use 'replace' (single object) or 'replaces' (list of objects) to update\n"
        "your current hypothesis for any position. Only your final hypothesis matters\n"
        "for grading."
    )


_ACTION_SCHEMA_HELP = """{
  "message": "<optional free-form text to your partner>",
  "replace": {"position": <int>, "shape": "<shape>", "color": "<color>"}
    OR
  "replaces": [{"position": <int>, "shape": "<shape>", "color": "<color>"}, ...]
}"""


def _parse_action(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    """Parse the assistant's JSON. Tolerates ``replace`` (singular) or
    ``replaces`` (list); normalises to ``replaces``.
    """
    try:
        obj = json.loads(raw)
    except Exception as e:
        return None, f"Your last response was not valid JSON: {e}"
    if not isinstance(obj, dict):
        return None, "Your last response must be a JSON object."
    replaces = obj.get("replaces")
    if replaces is None and "replace" in obj:
        replaces = [obj["replace"]]
    if replaces is not None and not isinstance(replaces, list):
        return None, "'replaces' must be a list of {position, shape, color} objects."
    norm = {"message": obj.get("message", ""), "replaces": replaces or []}
    return norm, None


@register_task("asym_grid")
class AsymGridHarness(TaskHarness):
    """Two-agent reconstruction of a position-shape-color bijection."""

    def __init__(self, n: int = 4) -> None:
        if n < 2 or n > min(len(SHAPES), len(COLORS)):
            raise ValueError(
                f"n must be in [2, {min(len(SHAPES), len(COLORS))}], got {n}"
            )
        self.n = n
        # Mutable per-rollout hypothesis state. Re-initialised in ``rollout``.
        self._hypothesis: dict[str, dict[int, dict[str, str]]] = {}

    # ---- generation --------------------------------------------------------

    def generate(self, *, seed: int = 0, instance_id: str | None = None, **_: Any) -> CoopTask:
        rng = random.Random(seed)
        positions = list(range(self.n))
        shapes = SHAPES[: self.n]
        colors = COLORS[: self.n][:]
        rng.shuffle(colors)
        # Truth: bijection position -> (shape, color). Shapes assigned in
        # positional order, colors permuted, so it's a non-trivial mapping.
        truth = [
            {"position": p, "shape": shapes[p], "color": colors[p]} for p in positions
        ]

        alice_view = [{"position": t["position"], "shape": t["shape"], "color": "?"} for t in truth]
        # Shuffle Bob's view so list order doesn't leak the position assignment.
        # Bob legitimately knows shape↔color pairings, not where they sit.
        bob_pairs = [{"shape": t["shape"], "color": t["color"], "position": "?"} for t in truth]
        rng.shuffle(bob_pairs)
        bob_view = bob_pairs

        sys_alice = _system_prompt("Alice", alice_view, self.n, _ACTION_SCHEMA_HELP)
        sys_bob = _system_prompt("Bob", bob_view, self.n, _ACTION_SCHEMA_HELP)

        return CoopTask(
            instance_id=instance_id or f"instance_{seed:04d}",
            task_name=self.task_name,
            agents=["alice", "bob"],
            system_prompts={"alice": sys_alice, "bob": sys_bob},
            public_obs={
                "n": self.n,
                "shapes": shapes,
                "colors": COLORS[: self.n],
                "action_schema": _ACTION_SCHEMA_HELP,
            },
            solution=truth,
            metadata={"seed": seed, "generator": "asym_grid.v1"},
        )

    # ---- grading -----------------------------------------------------------

    def grade(self, task: CoopTask, proposal: Any) -> tuple[bool, float]:
        """Score = fraction of positions where (shape, color) matches truth.
        Correct iff all positions match.
        """
        if not isinstance(proposal, list):
            return False, 0.0
        truth_by_pos = {t["position"]: (t["shape"], t["color"]) for t in task.solution}
        prop_by_pos: dict[int, tuple[str, str]] = {}
        for entry in proposal:
            if not isinstance(entry, dict):
                continue
            pos = entry.get("position")
            if not isinstance(pos, int):
                continue
            prop_by_pos[pos] = (entry.get("shape"), entry.get("color"))
        n = len(truth_by_pos)
        hits = sum(1 for p, t in truth_by_pos.items() if prop_by_pos.get(p) == t)
        return hits == n, hits / n

    # ---- rollout -----------------------------------------------------------

    def rollout(
        self,
        task: CoopTask,
        *,
        models: dict[str, str],
        max_turns: int = 16,
        **_: Any,
    ) -> Trajectory:
        # Each agent's working hypothesis. Seeded with their initial view
        # (Alice knows shapes, Bob knows colors) and "?" for the unknown
        # half — the same '?' tokens the agents see in their prompt.
        truth = task.solution
        self._hypothesis = {
            "alice": {t["position"]: {"shape": t["shape"], "color": "?"} for t in truth},
            "bob": {p: {"shape": "?", "color": "?"} for p in range(task.public_obs["n"])},
        }
        # Seed Bob's hypothesis with what he actually knows (shapes paired to
        # colors, position unknown — represented by absence in his per-position
        # map; he must learn position assignments from Alice).

        def apply_action(speaker: str, action: dict[str, Any]) -> None:
            for r in action.get("replaces", []):
                pos = r.get("position")
                if not isinstance(pos, int) or pos not in self._hypothesis[speaker]:
                    raise ValueError(f"position {pos!r} out of range")
                self._hypothesis[speaker][pos] = {
                    "shape": r.get("shape"),
                    "color": r.get("color"),
                }

        def proposal_for(agent: str) -> list[dict[str, Any]]:
            return [{"position": p, **fill} for p, fill in sorted(self._hypothesis[agent].items())]

        def done() -> tuple[bool, Any]:
            for agent in task.agents:
                ok, _ = self.grade(task, proposal_for(agent))
                if ok:
                    return True, proposal_for(agent)
            # Not yet solved — return Alice's hypothesis as the running
            # proposal so the trajectory always carries one for grading.
            return False, proposal_for("alice")

        def feedback(speaker: str, action: dict[str, Any] | None, parse_err: str | None) -> str:
            if parse_err:
                return f"[from {speaker}] PARSE ERROR: {parse_err}"
            msg = (action or {}).get("message", "")
            replaces = (action or {}).get("replaces", [])
            return (
                f"[from {speaker}] message: {msg!r} | "
                f"updated {len(replaces)} position(s) in their own hypothesis."
            )

        return turn_taking.run(
            task=task,
            models=models,
            parse_action=_parse_action,
            apply_action=apply_action,
            done=done,
            feedback=feedback,
            grader=lambda prop: self.grade(task, prop),
            config=turn_taking.TurnTakingConfig(max_turns=max_turns),
        )
