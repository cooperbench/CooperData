"""Smoke tests for the cooperation track + AsymGrid harness.

No LLM calls — we drive the harness's hypothesis state and grader
directly to confirm the plumbing is correct end-to-end.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cooperdata.cooperation import (
    CoopTask,
    Trajectory,
    Turn,
    get_task_harness,
    list_tasks,
    register_task,
)
from cooperdata.cooperation.harness import TaskHarness
from cooperdata.cooperation.tasks.asym_grid import (
    AsymGridHarness,
    _parse_action,
)


# ---- registry ---------------------------------------------------------------

def test_asym_grid_is_registered():
    assert "asym_grid" in list_tasks()
    h = get_task_harness("asym_grid")
    assert isinstance(h, AsymGridHarness)
    assert h.task_name == "asym_grid"


def test_register_task_rejects_non_harness():
    with pytest.raises(TypeError):
        register_task("nope")(object)  # type: ignore[arg-type]


def test_register_task_rejects_duplicates():
    with pytest.raises(ValueError):
        register_task("asym_grid")(AsymGridHarness)


# ---- generation -------------------------------------------------------------

def test_generate_is_deterministic_in_seed():
    h = AsymGridHarness(n=4)
    a = h.generate(seed=7)
    b = h.generate(seed=7)
    assert a.solution == b.solution
    assert a.system_prompts == b.system_prompts


def test_generate_solution_is_a_bijection():
    h = AsymGridHarness(n=4)
    task = h.generate(seed=0)
    positions = [t["position"] for t in task.solution]
    shapes = [t["shape"] for t in task.solution]
    colors = [t["color"] for t in task.solution]
    assert sorted(positions) == [0, 1, 2, 3]
    assert len(set(shapes)) == 4
    assert len(set(colors)) == 4


def test_generated_views_are_complementary():
    """Alice should know shapes (not colors), Bob should know colors (not positions)."""
    h = AsymGridHarness(n=4)
    task = h.generate(seed=42)
    alice_prompt = task.system_prompts["alice"]
    bob_prompt = task.system_prompts["bob"]
    # Alice's view contains "?" only in color slots.
    assert '"color": "?"' in alice_prompt
    assert '"shape": "?"' not in alice_prompt
    # Bob's view contains "?" only in position slots.
    assert '"position": "?"' in bob_prompt
    assert '"color": "?"' not in bob_prompt


def test_bob_view_order_is_shuffled():
    """Bob's view list order must NOT match Alice's, otherwise the list
    index leaks the position assignment Bob is supposed to deduce."""
    # Try several seeds; at least one must produce a non-identity shuffle.
    h = AsymGridHarness(n=5)
    differs = False
    for seed in range(20):
        task = h.generate(seed=seed)
        truth_shapes = [t["shape"] for t in task.solution]
        # Pull Bob's view back from the prompt by parsing the JSON block.
        bob_prompt = task.system_prompts["bob"]
        # The view is the JSON array between the first '[' and matching ']'.
        start = bob_prompt.index("[")
        end = bob_prompt.index("]", start) + 1
        bob_view = json.loads(bob_prompt[start:end])
        bob_shapes = [e["shape"] for e in bob_view]
        if bob_shapes != truth_shapes:
            differs = True
            break
    assert differs, "Bob's view never differs from positional order — leak!"


# ---- grading ----------------------------------------------------------------

def test_grade_full_correct():
    h = AsymGridHarness(n=4)
    task = h.generate(seed=1)
    correct, score = h.grade(task, task.solution)
    assert correct is True
    assert score == 1.0


def test_grade_partial_credit():
    h = AsymGridHarness(n=4)
    task = h.generate(seed=1)
    # Corrupt one entry's color.
    bad = [dict(t) for t in task.solution]
    bad[0]["color"] = "not-a-real-color"
    correct, score = h.grade(task, bad)
    assert correct is False
    assert score == pytest.approx(3 / 4)


def test_grade_rejects_non_list():
    h = AsymGridHarness(n=4)
    task = h.generate(seed=1)
    correct, score = h.grade(task, {"not": "a list"})
    assert correct is False
    assert score == 0.0


# ---- action parsing ---------------------------------------------------------

def test_parse_action_handles_singular_replace():
    raw = json.dumps({"replace": {"position": 0, "shape": "circle", "color": "red"}})
    action, err = _parse_action(raw)
    assert err is None
    assert action == {"message": "", "replaces": [{"position": 0, "shape": "circle", "color": "red"}]}


def test_parse_action_handles_plural_replaces_and_message():
    raw = json.dumps(
        {
            "message": "trying these",
            "replaces": [
                {"position": 0, "shape": "circle", "color": "red"},
                {"position": 1, "shape": "square", "color": "blue"},
            ],
        }
    )
    action, err = _parse_action(raw)
    assert err is None
    assert action["message"] == "trying these"
    assert len(action["replaces"]) == 2


def test_parse_action_reports_invalid_json():
    action, err = _parse_action("not json at all")
    assert action is None
    assert err and "not valid JSON" in err


def test_parse_action_rejects_non_object():
    action, err = _parse_action("[1, 2, 3]")
    assert action is None
    assert err and "must be a JSON object" in err


# ---- on-disk format ---------------------------------------------------------

def test_task_roundtrip(tmp_path: Path):
    h = AsymGridHarness(n=4)
    task = h.generate(seed=11)
    out = task.to_dir(tmp_path)
    assert (out / "spec.json").exists()
    assert (out / "solution.json").exists()
    loaded = CoopTask.from_dir(out)
    assert loaded.solution == task.solution
    assert loaded.system_prompts == task.system_prompts
    assert loaded.task_name == "asym_grid"


def test_trajectory_writer_emits_cooperbench_shape(tmp_path: Path):
    h = AsymGridHarness(n=3)
    task = h.generate(seed=2)
    instance_dir = task.to_dir(tmp_path)
    traj = Trajectory.new(
        task_name=task.task_name,
        instance_id=task.instance_id,
        agents=task.agents,
        models={"alice": "fake/m", "bob": "fake/m"},
    )
    traj.turns.append(Turn(speaker="alice", content="hi", action={"message": "hi", "replaces": []}, cost_usd=0.001))
    traj.histories = {
        "alice": [
            {"role": "system", "content": "you are alice"},
            {"role": "assistant", "content": "hi"},
        ],
        "bob": [
            {"role": "system", "content": "you are bob"},
            {"role": "user", "content": "[from alice] message: 'hi'"},
        ],
    }
    traj.proposal = task.solution
    traj.correct, traj.score = h.grade(task, traj.proposal)
    traj.stop_reason = "solved"
    traj.total_cost_usd = 0.001

    run_dir = traj.to_dir(instance_dir)
    assert run_dir.is_dir()
    assert run_dir.name == traj.run_id

    # Per-agent traj files (cooperbench shape).
    a1 = json.loads((run_dir / "agent1_traj.json").read_text())
    a2 = json.loads((run_dir / "agent2_traj.json").read_text())
    assert a1["agent_id"] == "agent1" and a1["role"] == "alice"
    assert a2["agent_id"] == "agent2" and a2["role"] == "bob"
    assert a1["feature_id"] == 1 and a2["feature_id"] == 2
    assert a1["model"] == "fake/m"
    assert a1["status"] == "solved"
    assert a1["steps"] == 1 and a2["steps"] == 0
    assert a1["cost"] == pytest.approx(0.001)
    assert isinstance(a1["messages"], list) and a1["messages"][0]["role"] == "system"
    assert a1["action"] == {"message": "hi", "replaces": []}

    # Run summary.
    result = json.loads((run_dir / "result.json").read_text())
    assert result["setting"] == "coop"
    assert result["task_name"] == "asym_grid"
    assert result["instance_id"] == task.instance_id
    assert result["correct"] is True
    assert result["score"] == 1.0
    assert result["status"] == "solved"
    assert set(result["agents"]) == {"agent1", "agent2"}
    assert result["total_cost"] == pytest.approx(0.001)
    assert result["total_steps"] == 1


# ---- harness contract -------------------------------------------------------

def test_harness_subclass_must_implement_all_abstracts():
    """Sanity: ABCs aren't instantiable without all three methods."""

    class Incomplete(TaskHarness):
        pass

    with pytest.raises(TypeError):
        Incomplete()  # type: ignore[abstract]


# ---- live rollout (real LLM, gated on OPENAI_API_KEY) ----------------------
#
# Real end-to-end test: actually call OpenAI via litellm and run a tiny
# AsymGrid rollout. No mocks, no monkey-patching. Skips cleanly when
# the key isn't present (CI without secrets, contributor laptops).

import os

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

LIVE_LLM_AVAILABLE = bool(os.getenv("OPENAI_API_KEY"))
LIVE_MODEL = os.getenv("COOP_TEST_MODEL", "gpt-4o-mini")


LIVE_OUT_ROOT = Path(__file__).resolve().parent.parent / "logs" / "asym_grid"
LIVE_N = 5
LIVE_MAX_TURNS = 16


@pytest.mark.skipif(not LIVE_LLM_AVAILABLE, reason="OPENAI_API_KEY not set")
def test_live_rollout_solves_n5_and_emits_cooperbench_format():
    """End-to-end: real OpenAI rollout on a non-trivial AsymGrid (n=5).

    n=5 has a 5! × 5! = 14,400 search space — large enough that the
    agents must actually exchange information. The paper's central
    finding is that a competent model dumps its full view in turn 1 and
    the partner closes in turn 2; we assert that this strategy actually
    works (score == 1.0) and that the on-disk artifact is cooperbench
    coop-shaped.

    Output lands at logs/asym_grid/<instance>/<run_id>/ so the
    trajectory is inspectable after the test exits.
    """
    h = AsymGridHarness(n=LIVE_N)
    task = h.generate(seed=0, instance_id=f"instance_seed0_n{LIVE_N}")
    LIVE_OUT_ROOT.mkdir(parents=True, exist_ok=True)
    instance_dir = task.to_dir(LIVE_OUT_ROOT)

    # Round-trip through disk so we exercise the same path the CLI uses.
    loaded = CoopTask.from_dir(instance_dir)
    traj = h.rollout(
        loaded,
        models={"alice": LIVE_MODEL, "bob": LIVE_MODEL},
        max_turns=LIVE_MAX_TURNS,
    )

    # ---- in-memory Trajectory contract ------------------------------------
    assert traj.run_id and len(traj.run_id) >= 8
    assert traj.task_name == "asym_grid"
    assert traj.instance_id == task.instance_id
    assert traj.agents == ["alice", "bob"]
    assert set(traj.models) == {"alice", "bob"}
    assert len(traj.turns) >= 2, "real cooperation needs at least 2 turns"
    assert traj.turns[0].speaker == "alice"
    for i in range(1, len(traj.turns)):
        assert traj.turns[i].speaker != traj.turns[i - 1].speaker, "speakers must alternate"
    assert traj.stop_reason == "solved", (
        f"gpt-4o-mini failed to solve n={LIVE_N} in {LIVE_MAX_TURNS} turns "
        f"(got stop_reason={traj.stop_reason!r}, score={traj.score}). "
        "Either the prompt regressed or the model has gotten worse."
    )
    assert traj.score == 1.0
    assert traj.correct is True
    assert traj.total_cost_usd > 0.0

    # ---- per-agent histories must be the chat as each agent saw it --------
    for role in task.agents:
        hist = traj.histories[role]
        assert hist[0]["role"] == "system"
        # At least one assistant turn for each speaker by termination.
        assert any(m["role"] == "assistant" for m in hist), f"{role} never spoke"

    # ---- on-disk: cooperbench coop layout ---------------------------------
    run_dir = traj.to_dir(instance_dir)
    assert run_dir.parent == instance_dir
    assert run_dir.name == traj.run_id
    for f in ("agent1_traj.json", "agent2_traj.json", "result.json"):
        assert (run_dir / f).exists(), f"missing {f}"

    result = json.loads((run_dir / "result.json").read_text())
    assert result["setting"] == "coop"
    assert result["task_name"] == "asym_grid"
    assert result["instance_id"] == task.instance_id
    assert result["status"] == "solved"
    assert result["correct"] is True
    assert result["score"] == 1.0
    assert set(result["agents"]) == {"agent1", "agent2"}
    assert result["total_cost"] == pytest.approx(traj.total_cost_usd)
    assert result["total_steps"] == len(traj.turns)

    a1 = json.loads((run_dir / "agent1_traj.json").read_text())
    a2 = json.loads((run_dir / "agent2_traj.json").read_text())
    assert (a1["agent_id"], a1["role"], a1["feature_id"]) == ("agent1", "alice", 1)
    assert (a2["agent_id"], a2["role"], a2["feature_id"]) == ("agent2", "bob", 2)
    assert a1["model"] == LIVE_MODEL
    assert a1["status"] == "solved"
    assert a1["messages"][0]["role"] == "system"
    assert a1["action"] is not None and "replaces" in a1["action"]
