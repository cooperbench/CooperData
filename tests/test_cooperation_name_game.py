"""Tests for the Name-game cooperation task.

Mirrors the structure of test_cooperation_asym_grid.py: unit tests for
generation/grading/parsing/round-trip, then one real-LLM rollout that
asserts the cooperbench-coop-shaped artifacts land on disk.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

from cooperdata.cooperation import CoopTask, get_task_harness, list_tasks
from cooperdata.cooperation.tasks.name_game import (
    NameGameHarness,
    _parse_action,
)


# ---- registry ---------------------------------------------------------------

def test_name_game_is_registered():
    assert "name_game" in list_tasks()
    h = get_task_harness("name_game")
    assert isinstance(h, NameGameHarness)
    assert h.task_name == "name_game"


# ---- generation -------------------------------------------------------------

def test_generate_is_deterministic_in_seed():
    h = NameGameHarness(k=6)
    a = h.generate(seed=11)
    b = h.generate(seed=11)
    assert a.solution == b.solution
    assert a.system_prompts == b.system_prompts


def test_generate_databases_share_exactly_one_record():
    """Core invariant: |alice_db ∩ bob_db| == 1, and the shared record
    is the recorded solution."""
    h = NameGameHarness(k=8)
    for seed in range(10):
        task = h.generate(seed=seed)
        # Recover each DB from its system prompt.
        alice_db = _extract_db(task.system_prompts["alice"])
        bob_db = _extract_db(task.system_prompts["bob"])
        # Compare records as frozensets of items (dicts aren't hashable).
        alice_keys = {tuple(sorted(r.items())) for r in alice_db}
        bob_keys = {tuple(sorted(r.items())) for r in bob_db}
        shared = alice_keys & bob_keys
        assert len(shared) == 1, f"seed={seed}: expected 1 shared record, got {len(shared)}"
        shared_record = dict(next(iter(shared)))
        assert shared_record == task.solution


def test_generate_db_size_matches_k():
    h = NameGameHarness(k=5)
    task = h.generate(seed=0)
    alice_db = _extract_db(task.system_prompts["alice"])
    bob_db = _extract_db(task.system_prompts["bob"])
    assert len(alice_db) == 5
    assert len(bob_db) == 5


def test_k_too_large_rejected():
    # With 24 names available, k=13 → 2k-1 = 25 > 24, should reject.
    with pytest.raises(ValueError):
        NameGameHarness(k=13)


def _extract_db(prompt: str) -> list[dict]:
    """Pull the JSON array out of a Name-game system prompt."""
    start = prompt.index("[")
    end = prompt.index("]", start) + 1
    return json.loads(prompt[start:end])


# ---- grading ----------------------------------------------------------------

def test_grade_correct_name():
    h = NameGameHarness(k=6)
    task = h.generate(seed=3)
    correct, score = h.grade(task, task.solution["name"])
    assert correct is True
    assert score == 1.0


def test_grade_wrong_name():
    h = NameGameHarness(k=6)
    task = h.generate(seed=3)
    correct, score = h.grade(task, "definitely-not-the-shared-name")
    assert correct is False
    assert score == 0.0


def test_grade_handles_whitespace():
    h = NameGameHarness(k=6)
    task = h.generate(seed=3)
    correct, _ = h.grade(task, f"  {task.solution['name']}  ")
    assert correct is True


def test_grade_rejects_non_string():
    h = NameGameHarness(k=6)
    task = h.generate(seed=3)
    correct, score = h.grade(task, {"name": task.solution["name"]})
    assert correct is False
    assert score == 0.0


# ---- action parsing ---------------------------------------------------------

def test_parse_action_with_guess():
    raw = json.dumps({"message": "I have someone from Lisbon", "guess": "Mira"})
    action, err = _parse_action(raw)
    assert err is None
    assert action == {"message": "I have someone from Lisbon", "guess": "Mira"}


def test_parse_action_null_guess():
    raw = json.dumps({"message": "thinking", "guess": None})
    action, err = _parse_action(raw)
    assert err is None
    assert action["guess"] is None


def test_parse_action_rejects_bad_guess_type():
    raw = json.dumps({"message": "x", "guess": 42})
    action, err = _parse_action(raw)
    assert action is None
    assert err and "must be a string" in err


def test_parse_action_rejects_invalid_json():
    action, err = _parse_action("not json")
    assert action is None
    assert err and "not valid JSON" in err


# ---- on-disk format ---------------------------------------------------------

def test_task_roundtrip(tmp_path: Path):
    h = NameGameHarness(k=6)
    task = h.generate(seed=5)
    out = task.to_dir(tmp_path)
    loaded = CoopTask.from_dir(out)
    assert loaded.solution == task.solution
    assert loaded.system_prompts == task.system_prompts
    assert loaded.task_name == "name_game"


# ---- live rollout -----------------------------------------------------------

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

LIVE_LLM_AVAILABLE = bool(os.getenv("OPENAI_API_KEY"))
LIVE_MODEL = os.getenv("COOP_TEST_MODEL", "gpt-4o-mini")

LIVE_OUT_ROOT = Path(__file__).resolve().parent.parent / "logs" / "name_game"
LIVE_K = 6
LIVE_MAX_TURNS = 16


@pytest.mark.skipif(not LIVE_LLM_AVAILABLE, reason="OPENAI_API_KEY not set")
def test_live_rollout_solves_k6_and_emits_cooperbench_format():
    """Real OpenAI rollout on Name-game with k=6.

    With 6 records each, naive "list all my names and intersect" works
    in two turns (the paper's non-interactive baseline). We assert the
    rollout solves it and writes cooperbench-shaped artifacts.

    Output lands at logs/name_game/<instance>/<run_id>/ for inspection.
    """
    h = NameGameHarness(k=LIVE_K)
    task = h.generate(seed=0, instance_id=f"instance_seed0_k{LIVE_K}")
    LIVE_OUT_ROOT.mkdir(parents=True, exist_ok=True)
    instance_dir = task.to_dir(LIVE_OUT_ROOT)

    loaded = CoopTask.from_dir(instance_dir)
    traj = h.rollout(
        loaded,
        models={"alice": LIVE_MODEL, "bob": LIVE_MODEL},
        max_turns=LIVE_MAX_TURNS,
    )

    # ---- in-memory Trajectory contract ------------------------------------
    assert traj.task_name == "name_game"
    assert traj.instance_id == task.instance_id
    assert len(traj.turns) >= 2, "real cooperation needs at least 2 turns"
    for i in range(1, len(traj.turns)):
        assert traj.turns[i].speaker != traj.turns[i - 1].speaker
    assert traj.stop_reason == "solved", (
        f"gpt-4o-mini failed to solve name_game k={LIVE_K} "
        f"(stop_reason={traj.stop_reason!r}, score={traj.score})."
    )
    assert traj.score == 1.0
    assert traj.proposal == task.solution["name"]

    # ---- on-disk: cooperbench coop layout ---------------------------------
    run_dir = traj.to_dir(instance_dir)
    for f in ("agent1_traj.json", "agent2_traj.json", "result.json"):
        assert (run_dir / f).exists()

    result = json.loads((run_dir / "result.json").read_text())
    assert result["setting"] == "coop"
    assert result["task_name"] == "name_game"
    assert result["status"] == "solved"
    assert result["correct"] is True
    assert result["proposal"] == task.solution["name"]

    a1 = json.loads((run_dir / "agent1_traj.json").read_text())
    assert a1["agent_id"] == "agent1"
    assert a1["role"] == "alice"
    assert a1["model"] == LIVE_MODEL
    assert isinstance(a1["messages"], list) and a1["messages"][0]["role"] == "system"
