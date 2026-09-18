# `cooperdata.cooperation`

Pluggable framework for collecting **2-agent cooperation trajectories**.

Two LLM agents are given asymmetric private information and must
exchange messages to solve a shared task. We capture the dialogue +
actions + final reward and write them to disk for downstream training.

This is a parallel track to `cooperdata.generation` (which produces
*coding* tasks from real GitHub PRs). They share nothing.

---

## Layout

```
cooperation/
├── task.py                # CoopTask  — pure-data instance (serialisable)
├── harness.py             # TaskHarness ABC — the plug-in unit
├── trajectory.py          # Trajectory + Turn — output format
├── registry.py            # @register_task, get_task_harness, list_tasks
├── rollouts/
│   └── turn_taking.py     # shared 2-agent JSON-action loop helper
├── tasks/
│   ├── asym_grid.py       # AsymPuzl reimpl   (Cadet et al. 2025)
│   └── name_game.py       # MT-PingEval Name-game reimpl (Eisenstein et al. 2026)
└── cli.py                 # `python -m cooperdata.cooperation.cli ...`
```

Output written to:

```
logs/<task_name>/instance_NNNN/
    spec.json          # per-agent system prompts + public obs + metadata
    solution.json      # ground truth (held back from agents at runtime)
    trajectories/
        <run_id>.json  # one rollout
```

---

## Quick start

Generate 50 instances of the built-in `asym_grid` task:

```bash
python -m cooperdata.cooperation.cli generate asym_grid -n 50
```

Run two agents on every instance:

```bash
python -m cooperdata.cooperation.cli rollout asym_grid \
    --models alice=gpt-4o,bob=gpt-4o \
    --max-turns 12
```

Each rollout writes a JSON trajectory under
`dataset/cooperation/asym_grid/instance_*/trajectories/`.

---

## What the shared layer guarantees (and what it doesn't)

**Shared layer guarantees:**
- `CoopTask` shape (per-agent system prompts, public obs, solution, metadata)
- `Trajectory` shape (turns, proposal, correct/score, cost, stop reason)
- On-disk paths (`spec.json` / `solution.json` / `trajectories/<id>.json`)
- Registry plumbing (`@register_task`, autoload, `COOPERDATA_EXTERNAL_TASKS`)

**Shared layer does NOT assume:**
- A specific action space — your task picks (free text, JSON tool calls,
  multimodal, code blocks, anything).
- A turn-taking pattern — strict alternation, leader/follower, free-for-all,
  async messaging.
- A termination rule — N turns, both-agree, one-proposes, reach-state-X.
- A grader — exact match, partial, LLM judge, container test run.
- The number of agents — `turn_taking` helper is 2-agent only, but
  `TaskHarness.rollout()` can do whatever it wants.

If your task fits "2 agents alternating JSON tool calls", reuse the
`rollouts.turn_taking.run` helper. If not, write your own loop.

---

## Ingesting recorded sessions (not a rollout)

Some sources are **already-recorded** trajectories — there's nothing to
roll out. Those live under [`ingest/`](ingest/) and reuse the `CoopTask`
+ `Trajectory` dataclasses to emit format-identical output, without
pretending to be a live `TaskHarness`.

[`ingest/convert_swechat.py`](ingest/convert_swechat.py) converts
[SWE-chat](https://huggingface.co/datasets/SALT-NLP/SWE-chat) (real
human↔AI coding sessions) into **cooperbench coop run logs**:
`agent1 = human` (holds the task intent), `agent2 = assistant` (has the
tools). The two talk via cooperbench's message convention — human
prompts are injected as `[Message from human]: …`, assistant replies are
received as `[Message from assistant]: …` — and the assistant's tool
calls / thinking become standard litellm `assistant`/`tool` messages
(its private work between messages). Grading uses SWE-chat's
`session_success` annotation (a soft label; the dataset has no held-out
tests, so `eval.json` is marked `verified: false`).

Output mirrors the cooperbench runner layout (under `./data` by default):

```
data/<run_name>/coop/<owner_repo>_task/<task_id>/f1_f2/
    agent1_traj.json   agent1.patch      # human  (feature 1)
    agent2_traj.json   agent2.patch      # assistant, litellm message log
    conversation.json  result.json
    eval.json          metadata.json     # + full SWE-chat session metadata
data/<run_name>/config.json   summary.json
```

Three things are read from the dataset rather than guessed: the agent's
genuine questions (response ends in `?`), what each human reply *is*
(SWE-chat's `prompt_intent`/`prompt_pushback`), and system-injected
pseudo-prompts (slash expansions, `<task-notification>`, interrupts),
which are dropped from the dialogue.

```bash
# Needs HF_TOKEN in .env (SWE-chat is gated). Reads parquet over hf://,
# or pass --data-dir <dir> with locally-downloaded tables (much faster).
python -m cooperdata.cooperation.ingest.convert_swechat \
    --agent "Claude Code" --min-success 70 --limit 20
```

[`ingest/convert_team.py`](ingest/convert_team.py) converts cooperbench
**team-harness** runs (`--setting team` — a lead + one member sharing a
Redis-backed task list, scratchpad volume, and MCP) into the same coop
layout. The lead becomes `agent1` (asymmetric: holds integration
responsibility), the member becomes `agent2`; the team's `task_log.json`
(create/claim/update events) becomes the inter-agent
`conversation.json`, augmented with any `coop-send`/`coop-broadcast`
invocations extracted from bash tool calls. `eval.json` carries
`verified: true` — cooperbench DOES run held-out tests (unlike SWE-chat,
this isn't a soft label). Each agent trajectory preserves the raw
mini_swe segments under `mini_swe_segments` so the original is
recoverable.

```bash
# No network — purely reshapes an on-disk team run.
python -m cooperdata.cooperation.ingest.convert_team \
    path/to/logs/<team-run> --out data
```

## How to add a new task

A task is one file under `tasks/`. It subclasses `TaskHarness` and
implements three methods.

### 1. Skeleton

```python
# src/cooperdata/cooperation/tasks/my_task.py
from cooperdata.cooperation.harness import TaskHarness
from cooperdata.cooperation.registry import register_task
from cooperdata.cooperation.task import CoopTask
from cooperdata.cooperation.trajectory import Trajectory


@register_task("my_task")
class MyTaskHarness(TaskHarness):
    def __init__(self, difficulty: str = "easy") -> None:
        self.difficulty = difficulty

    def generate(self, *, seed: int = 0, instance_id: str | None = None, **cfg) -> CoopTask:
        # Build per-agent system prompts that embed the asymmetry.
        # Set `solution` to whatever your grader compares against.
        ...

    def grade(self, task: CoopTask, proposal) -> tuple[bool, float]:
        # (is_correct, score in [0, 1]). Pure function. No side effects.
        ...

    def rollout(self, task: CoopTask, *, models: dict[str, str],
                max_turns: int = 16, **cfg) -> Trajectory:
        # Run the agents. Return a populated Trajectory (with correct/score set).
        # See "Reusing turn_taking" below for the common shortcut.
        ...
```

### 2. Register the auto-import

Edit `registry.py` so the autoloader picks up the new module:

```python
# in registry.py, _autoload()
for mod in (
    "cooperdata.cooperation.tasks.asym_grid",
    "cooperdata.cooperation.tasks.my_task",   # ← add this
):
    ...
```

(External packages can skip this step and use the
`COOPERDATA_EXTERNAL_TASKS=my_pkg.my_task` env var instead.)

### 3. Reuse `turn_taking` (optional but usually right)

If your task is "2 agents alternate JSON tool calls until done":

```python
from cooperdata.cooperation.rollouts import turn_taking

def rollout(self, task, *, models, max_turns=16, **_):
    state = {...}  # whatever mutable state you need across turns

    def parse_action(raw):
        # raw is the assistant's text. Return (action_dict, parse_error_str).
        # Exactly one is non-None.
        ...

    def apply_action(speaker, action):
        # mutate `state` based on the parsed action
        ...

    def done():
        # return (is_done, current_proposal). Called after every turn.
        ...

    def feedback(speaker, action, parse_err):
        # what the *other* agent sees as a user message next turn
        ...

    return turn_taking.run(
        task=task, models=models,
        parse_action=parse_action,
        apply_action=apply_action,
        done=done,
        feedback=feedback,
        grader=lambda prop: self.grade(task, prop),
        config=turn_taking.TurnTakingConfig(max_turns=max_turns),
    )
```

For a worked example, read
[`tasks/asym_grid.py`](tasks/asym_grid.py) — ~170 lines with prompts.

### 4. Write tests

Mirror `tests/test_cooperation_asym_grid.py`:

- Generation is deterministic in `seed`
- Generated instances satisfy your task's invariants
- `grade()` handles full-correct, partial, and malformed proposals
- Round-trip: `task.to_dir(...)` → `CoopTask.from_dir(...)` is identity
- Action parser tolerates expected variations and reports useful errors
- **A real rollout** with a small `n` and a cheap model — gated on
  `OPENAI_API_KEY` (or whichever provider key your test uses) being
  present. No mocks, no monkey-patching: if litellm or your action
  schema regress, the test catches it.

---

## Conventions

- **Asymmetry lives in `system_prompts`**, one per agent. Don't duplicate
  shared rules into both prompts; put them in `public_obs` and template
  them in.
- **Solutions never reach agents.** They're loaded by the harness only.
- **`metadata["seed"]`** must be set so instances are reproducible.
- **Generators are pure**: same seed → same instance. RNG is constructed
  per call from the seed; no module-level state.
- **`task_name`** on the harness is set by `@register_task` — don't
  hard-code it in subclasses.
- **Costs** flow into `Trajectory.total_cost_usd` via
  `litellm.completion_cost`. If you skip litellm, set them yourself.
- **No prints** in harness code; use `logging`. The CLI handles user-
  facing output.

---

## Naming

`asym_grid` is the in-tree name for what the AsymPuzl paper calls a
position-shape-color matching puzzle. We rename to keep the directory
neutral; the paper is cited in the module docstring.
