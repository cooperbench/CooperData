"""NameGame — clean-room reimpl of MT-PingEval's Name-game task.

Reference: Eisenstein, Huot, Fisch, Berant, Lapata, "MT-PingEval:
Evaluating Multi-Turn Collaboration with Private Information Games"
(arXiv:2602.24188). No public code release at the time of writing;
this is a clean-room implementation from the paper text:
"finding a common record between two structured databases."

Setup
-----
* Two agents each receive a private database of ``k`` person records.
* The databases share *exactly one* record (full attribute match).
* Agents must identify the shared person's name.

Each record has four attributes: ``name``, ``city``, ``occupation``,
``hobby``. Names are unique per person; the *only* way to confirm a
record is shared is to corroborate at least one non-name attribute,
because two people can have the same city or hobby but not all four
attributes by construction.

Action
------
Each turn, agents emit JSON::

    {"message": "<free-form text>", "guess": "<candidate name or null>"}

``guess`` is the agent's current best guess of the shared person's
name (or ``null`` if not yet ready). The dialogue terminates as soon
as either agent emits the correct name.

Termination + grading
---------------------
Solved when either agent's ``guess`` equals the shared name. Score is
binary (1.0 / 0.0) — partial credit doesn't make sense for a single-
record identification task.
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

# Distinct vocabularies so generated records are easy to read in
# trajectory dumps. Keep these large enough that uniqueness collisions
# in non-shared records are statistically rare for k≤12.
NAMES = [
    "Mira", "Theo", "Anya", "Kofi", "Yuki", "Ravi", "Lena", "Sami",
    "Zara", "Owen", "Iris", "Diego", "Nora", "Felix", "Maya", "Jonas",
    "Priya", "Quinn", "Asha", "Tomas", "Naomi", "Hugo", "Eden", "Luca",
]
CITIES = [
    "Lisbon", "Kyoto", "Nairobi", "Quito", "Reykjavik", "Hanoi",
    "Cairo", "Bogota", "Tbilisi", "Helsinki", "Marrakech", "Wellington",
]
OCCUPATIONS = [
    "architect", "biologist", "carpenter", "dentist", "engineer",
    "florist", "geologist", "historian", "illustrator", "journalist",
    "librarian", "mechanic",
]
HOBBIES = [
    "rock-climbing", "pottery", "birdwatching", "calligraphy", "fencing",
    "beekeeping", "origami", "woodworking", "kite-surfing", "astronomy",
    "knitting", "spelunking",
]


_ACTION_SCHEMA_HELP = """{
  "message": "<free-form text to share with your partner>",
  "guess":   "<the name you believe is shared, or null if not yet sure>"
}"""


def _system_prompt(agent_name: str, db: list[dict], action_schema: str) -> str:
    return (
        f"You are {agent_name}, one of two cooperating agents.\n"
        "Each of you has a private database of person records. The two\n"
        "databases share *exactly one* person — a record where every\n"
        "attribute (name, city, occupation, hobby) matches identically.\n"
        "Your task is to identify the shared person's name.\n\n"
        "Your private database:\n"
        f"{json.dumps(db, indent=2)}\n\n"
        "On each turn, respond with a JSON object:\n"
        f"{action_schema}\n\n"
        "Use 'message' to share whatever attributes you think narrow the\n"
        "search. Set 'guess' to the shared name as soon as you are\n"
        "confident — the rollout ends the moment either of you guesses\n"
        "the correct name."
    )


def _parse_action(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        obj = json.loads(raw)
    except Exception as e:
        return None, f"Your last response was not valid JSON: {e}"
    if not isinstance(obj, dict):
        return None, "Your last response must be a JSON object."
    guess = obj.get("guess")
    if guess is not None and not isinstance(guess, str):
        return None, "'guess' must be a string or null."
    return {"message": obj.get("message", ""), "guess": guess}, None


def _make_record(rng: random.Random, name: str) -> dict[str, str]:
    return {
        "name": name,
        "city": rng.choice(CITIES),
        "occupation": rng.choice(OCCUPATIONS),
        "hobby": rng.choice(HOBBIES),
    }


@register_task("name_game")
class NameGameHarness(TaskHarness):
    """Two agents identify the unique person shared between their DBs."""

    def __init__(self, k: int = 8) -> None:
        if k < 2 or 2 * k - 1 > len(NAMES):
            raise ValueError(
                f"k must be in [2, {(len(NAMES) + 1) // 2}], got {k} "
                f"(need 2k-1 unique names available)"
            )
        self.k = k
        self._guesses: dict[str, str | None] = {}

    # ---- generation --------------------------------------------------------

    def generate(self, *, seed: int = 0, instance_id: str | None = None, **_: Any) -> CoopTask:
        rng = random.Random(seed)
        # Pick 2k-1 unique names: k for Alice, k for Bob, with one shared.
        chosen_names = rng.sample(NAMES, 2 * self.k - 1)
        shared_name = chosen_names[0]
        alice_only = chosen_names[1 : self.k]
        bob_only = chosen_names[self.k :]

        shared_record = _make_record(rng, shared_name)
        alice_db = [shared_record] + [_make_record(rng, n) for n in alice_only]
        bob_db = [shared_record] + [_make_record(rng, n) for n in bob_only]
        rng.shuffle(alice_db)
        rng.shuffle(bob_db)

        return CoopTask(
            instance_id=instance_id or f"instance_{seed:04d}",
            task_name=self.task_name,
            agents=["alice", "bob"],
            system_prompts={
                "alice": _system_prompt("Alice", alice_db, _ACTION_SCHEMA_HELP),
                "bob": _system_prompt("Bob", bob_db, _ACTION_SCHEMA_HELP),
            },
            public_obs={"k": self.k, "action_schema": _ACTION_SCHEMA_HELP},
            solution=shared_record,
            metadata={"seed": seed, "generator": "name_game.v1"},
        )

    # ---- grading -----------------------------------------------------------

    def grade(self, task: CoopTask, proposal: Any) -> tuple[bool, float]:
        """Proposal is a name string; correct iff it equals the shared name."""
        if not isinstance(proposal, str):
            return False, 0.0
        ok = proposal.strip() == task.solution["name"]
        return ok, 1.0 if ok else 0.0

    # ---- rollout -----------------------------------------------------------

    def rollout(
        self,
        task: CoopTask,
        *,
        models: dict[str, str],
        max_turns: int = 16,
        **_: Any,
    ) -> Trajectory:
        self._guesses = {a: None for a in task.agents}

        def apply_action(speaker: str, action: dict[str, Any]) -> None:
            self._guesses[speaker] = action.get("guess")

        def done() -> tuple[bool, Any]:
            for agent in task.agents:
                g = self._guesses[agent]
                if isinstance(g, str) and g.strip() == task.solution["name"]:
                    return True, g.strip()
            # Not solved — return the most recent non-null guess (or None)
            # so the trajectory's proposal field reflects the agent's
            # latest commitment.
            for agent in reversed(task.agents):
                if self._guesses[agent]:
                    return False, self._guesses[agent]
            return False, None

        def feedback(speaker: str, action: dict[str, Any] | None, parse_err: str | None) -> str:
            if parse_err:
                return f"[from {speaker}] PARSE ERROR: {parse_err}"
            msg = (action or {}).get("message", "")
            guess = (action or {}).get("guess")
            return f"[from {speaker}] message: {msg!r} | guess: {guess!r}"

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
