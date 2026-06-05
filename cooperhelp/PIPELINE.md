# cooperhelp — pipeline overview

## Intention

Multi-agent coding benchmarks (CooperBench) run two agents on parallel feature branches whose patches must merge cleanly. Some tasks are solved when agents work independently but fail when they try to cooperate — the communication itself introduces errors or conflicts. These *regression cases* are exactly where cooperation needs to improve.

cooperhelp turns those failures into mid-training data. For each regression case it:
1. Identifies where coordination broke down in the original cooperative trajectory.
2. Synthesises a coordination memo that should have been sent between the agents.
3. Re-runs Agent 1 with that memo pre-loaded at the start of the task.
4. Saves the resulting trajectory as a training example.

The intended result is a dataset that teaches agents how to coordinate on shared codebases — specifically, how to produce and act on concise, file-level coordination messages that prevent merge conflicts.

---

## External dependencies

| Dependency | Role |
|---|---|
| `coopertraj/` | Trajectory archives from previous CooperBench runs (read-only input) |
| `cooperbench/dataset/` | Task descriptions (`feature.md`) and ground-truth patches (`feature.patch`) |
| cooperbench Python package | Agent runner, Redis utilities |
| Redis | Pre-seeds inter-agent inbox before agent re-run |
| Docker | Sandbox backend for agent execution |

---

## Pipeline stages

```
coopertraj/
    │
    ▼
┌─────────┐   cases.json   ┌──────────┐   memos.json   ┌───────┐   reruns/
│ analyze │ ─────────────► │ generate │ ──────────────► │ rerun │ ──────────►
└─────────┘                └──────────┘                 └───────┘
```

All three stages can be run individually or chained with `cooperhelp pipeline`.

---

### 1 — `analyze`

**Input:** `coopertraj/coop/` and `coopertraj/coop_wo_comm/`  
**Output:** `cases.json`

Scans aggregated result files (`aggregated_results_{model}_k{k}.json`) across both trajectory sets. A *regression case* is a (repo, task, feature-pair, model, k) tuple where:

- **coop** run: all aggregation strategies fail (`naive_ok`, `union_ok`, `llm_ok` all false)
- **coop_wo_comm** run: at least one strategy passes

This isolates cases where communication was the causal factor in the failure — the task was solvable in isolation but broke when agents tried to coordinate.

For each regression case the analyzer also extracts a `FailurePoint` from the cooperative trajectory. It does this in two passes:

1. **File-overlap detection (preferred):** uses Agent 2's `coop_wo_comm` patch to determine which files Agent 2 modifies. It then scans Agent 1's trajectory for the first edit to a file that overlaps with Agent 2's changes. The last inter-agent message Agent 1 received *before* that edit is the `FailurePoint`.

2. **Heuristic fallback:** if no file-level overlap is found (semantic conflict, or no patch available), falls back to the last inter-agent message received and the path of Agent 1's final edit.

The `FailurePoint` captures: the last received coordination message, the conflicting file path, and the turn index.

---

### 2 — `generate`

**Input:** `cases.json`, `cooperbench/dataset/`  
**Output:** `memos.json`

For each regression case, an LLM generates a synthetic coordination memo *from Agent 2 to Agent 1*. The prompt provides:

- Agent 1's and Agent 2's feature descriptions (`feature.md`)
- Agent 2's actual patch from the `coop_wo_comm` run (what Agent 2 will produce)
- The ground-truth combined patch for reference

The generated memo is actionable and technical: it identifies which files Agent 2 modifies, which symbols and line ranges it touches, and what Agent 1 must not duplicate or conflict with. It uses structural anchors (method names, class positions) rather than line numbers to remain valid even as the file changes during parallel editing.

An optional `--classify-model` flag enables LLM-based error categorisation of the failure before memo generation, which can be used to stratify or filter the resulting dataset.

---

### 3 — `rerun`

**Input:** `memos.json`, `cooperbench/dataset/`  
**Output:** `reruns/{repo}/task{id}/feature{f1}_feature{f2}/`

Re-runs Agent 1 on the original task with the synthetic memo injected at the start. The memo is both:
- Prepended directly into the task description (so Agent 1 sees it immediately)
- Seeded into Agent 1's Redis inbox (so it appears as a real inter-agent message when Agent 1 polls)

Each rerun produces:
```
reruns/{repo}/task{id}/feature{f1}_feature{f2}/
├── execution_traj_{model}_k{k}_feature{f1}.json   # Agent 1's full trajectory
├── patch_{model}_k{k}_feature{f1}.patch           # Agent 1's resulting patch
└── rerun_meta_{model}_k{k}.json                   # cost, status, memo
```

Agent 2's patch is taken directly from the `coop_wo_comm` run (unchanged). Agent 2 never actually runs — it is simulated by its known-good standalone patch, isolating the effect of giving Agent 1 better coordination information.

---

## Running the pipeline

```bash
# Individual stages
uv run python cooperhelp.py analyze  --output cases.json
uv run python cooperhelp.py generate --cases cases.json --model gemini/gemini-3-flash-preview --output memos.json
uv run python cooperhelp.py rerun    --memos memos.json --agent-model openai/Qwen/Qwen3.5-9B --output ./reruns

# Full pipeline
uv run python cooperhelp.py pipeline \
  --memo-model gemini/gemini-3-flash-preview \
  --agent-model openai/Qwen/Qwen3.5-9B \
  --output ./reruns

# Limit to first N cases for test runs
uv run python cooperhelp.py generate --cases cases.json --model gemini/gemini-3-flash-preview --limit 1
uv run python cooperhelp.py rerun    --memos memos.json --agent-model openai/Qwen/Qwen3.5-9B --limit 1 --force
```

Paths for `coopertraj` and `cooperbench/dataset` are resolved automatically from the workspace root, or can be overridden via `COOPERTRAJ_DIR` and `COOPERBENCH_DATASET_DIR` in `.env`.

---

## Current challenges and known limitations

### 1. Failure point identification is imprecise

The analyzer detects *where* the trajectory went wrong using file-level overlap between Agent 1's edits and Agent 2's patch. This catches explicit merge conflicts but misses semantic conflicts — cases where both agents edit different files or different sections of the same file, yet still produce incompatible implementations (e.g. both add an import for the same symbol, or both define a shared helper with different signatures).

The heuristic fallback (last inter-agent message + final edit) is even weaker: it identifies the last coordination event, not the specific edit that caused the failure. In the original dspy/bypass case, the script correctly identified turn 108 as the last problematic message, but the actual bad edit came at turn 114 — a 6-turn gap during which the damage was done.

### 2. Resolution is still difficult even with a precise starting point

Knowing where coordination broke down does not guarantee the generated memo will fix it. The core failure mode is that agents coordinate using *line numbers* which become stale as both agents edit the same file concurrently. The memo generator addresses this by using structural anchors (method names, class positions) but the agent re-run may still revert to line-number reasoning based on its training distribution.

Additionally, the memo is injected at the start of the task, not at the exact point of failure — meaning Agent 1 must integrate the coordination context across a full implementation session, which is a harder inference problem than a targeted correction.

### 3. Trajectory compaction discards critical context

OpenHands agents periodically compact their context window mid-trajectory, replacing earlier turns with a summary. In cases where the actual conflict occurs *after* a compaction event, the re-run trajectory is missing the detailed tool calls, file reads, and reasoning steps that preceded the restart point. The resulting training example has a structural gap: the agent appears to jump from a summary to a final edit without the intermediate exploration steps.

This is currently unfixed. Trajectories with mid-run compaction events produce incomplete training examples that would teach the wrong behaviour — the agent would learn to act on a summary rather than on full step-by-step reasoning.

### 4. Scale and cost

The dataset has roughly 500–1000 regression cases across models and k-values. A full pipeline run requires:
- One LLM call per case for memo generation (~$0.001–0.01 per case with a flash model)
- One full agent run per case for the rerun (~$0.50–5.00 per case depending on model and task length)

At current scale the rerun cost alone is $250–5000 for a single pass over the full dataset with a frontier model. Parallel execution (high `--concurrency`) is possible but multiplies the infrastructure cost.

### 5. Output quality is insufficient for mid-training

The current pipeline has not yet produced training examples that meet the quality bar required for mid-training. Specific gaps:

- **Trajectory format:** the `mini_swe_agent` runner produces chat-format trajectories (`role`/`content`) rather than the OpenHands execution format (`source`/`action`/`args`) used in the original coopertraj data. Switching to the `openhands_sdk` runner would fix this but requires Modal infrastructure.
- **No test-pass gating:** the export/evaluation step was removed. There is currently no automated verification that the rerun actually produces a correct, conflict-free merge. Training on unverified trajectories risks reinforcing the wrong behaviour.
- **Memo quality is variable:** the flash-model memos are occasionally too vague (no specific file paths), too verbose (restating the entire feature spec), or structurally incorrect (referring to line numbers). Without filtering, low-quality memos produce low-quality training examples.
- **Single-direction coordination:** the current pipeline only injects coordination from Agent 2 to Agent 1. Real cooperative sessions involve bidirectional negotiation. Training only on one-sided memos may teach agents to passively receive instructions rather than to actively coordinate.
