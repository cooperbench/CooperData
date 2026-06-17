# cooperhelp — pipeline overview

## Intention

Multi-agent coding benchmarks (CooperBench) run two agents on parallel feature branches whose patches must merge cleanly. Some tasks are solved when agents work independently but fail when they try to cooperate — the communication itself introduces errors or conflicts. These *regression cases* are exactly where cooperation needs to improve.

cooperhelp turns those failures into SFT training trajectories. For each regression case it:

1. Identifies where coordination broke down in the original cooperative trajectory.
2. Trims the trajectory at that point, discarding the bad edits.
3. Synthesises a bidirectional coordination exchange (memo + acknowledgment).
4. Appends the correct edits derived from the ground-truth patch.
5. Saves the assembled trajectory as a training example in OpenHands format.

The result is a dataset that teaches agents how to send and act on concise coordination messages that prevent merge conflicts — without re-running any agent.

---

## External dependencies

| Dependency | Role |
|---|---|
| `coopertraj/` | Trajectory archives from previous CooperBench runs (read-only input) |
| `cooperbench/dataset/` | Task descriptions (`feature.md`) and ground-truth patches (`feature.patch`) |

No Docker, Redis, or agent execution is required for the synthesis pipeline.

---

## Pipeline stages

```
coopertraj/
    │
    ▼
┌─────────┐   cases.json   ┌─────────────┐   ┌──────────┐   result.json
│ analyze │ ─────────────► │ synthesize  │ ──►│ evaluate │ ─────────────►
└─────────┘                └─────────────┘   └──────────┘
                                 midtraining_output/
```

All three stages can be run individually or chained with `cooperhelp pipeline`.
The evaluate stage requires Docker; use `--skip-evaluate` to run offline only.

---

### Stage 1 — `analyze`

**Input:** `coopertraj/coop/`, `coopertraj/coop_wo_comm/`  
**Output:** `cases.json`

Scans `aggregated_results_{model}_k{k}.json` files across both trajectory sets. A *regression case* is a `(repo, task, feature-pair, model, k)` tuple where:

- **coop** run: all aggregation strategies fail (`naive_ok`, `union_ok`, `llm_ok` all false)
- **coop_wo_comm** run: at least one strategy passes

This isolates cases where communication was the causal factor — the task was solvable in isolation but broke when agents tried to coordinate.

#### Failure point detection

For each regression case the analyzer extracts a `FailurePoint` from Agent 1's cooperative trajectory using two passes:

**1. Diff-based detection (preferred)**

Agent 2's `coop_wo_comm` patch is parsed with `unidiff` to extract the set of files Agent 2 modifies. The trajectory is then scanned for Agent 1's *first edit* to any of those files. The last inter-agent message received *before* that edit becomes the `FailurePoint`. This precisely identifies the edit that creates a merge conflict.

**2. Heuristic fallback**

If no file-level overlap is found (semantic conflict, or no patch available), falls back to: the last inter-agent message received by Agent 1, plus the path of Agent 1's final edit.

`FailurePoint` captures:
- `last_received_message` — the last coordination message Agent 1 saw before the bad edit
- `final_edit_path` — the conflicting file path
- `turn_index` — index into the trajectory where the conflict begins

Models scanned: `claude`, `gpt5`, `minimax`, `qwen_coder`, `qwen` at k ∈ {1, 2, 3}.

---

### Stage 2 — `synthesize`

**Input:** `cases.json`, `cooperbench/dataset/`  
**Output:** `midtraining_output/{repo}/task{id}/feature{f1}_feature{f2}/`

For each regression case, builds a corrected trajectory entirely offline.

#### Sub-steps

**2a. Trim the original trajectory**

The real cooperative trajectory is truncated at `failure_point.turn_index` (exclusive), preserving all exploration, tool calls, and reasoning up to (but not including) the conflicting edit. This keeps the authentic training signal — the agent's real work — while removing the bad outcome.

**2b. Generate coordination memo (Agent 2 → Agent 1)**

An LLM (`--model`) generates a synthetic coordination message from Agent 2 to Agent 1. The prompt provides:

- Agent 1's and Agent 2's feature descriptions (`feature.md`)
- Agent 2's actual patch from the `coop_wo_comm` run (what Agent 2 will concretely produce)
- The ground-truth patch for Agent 2's feature (for reference)
- Any prior inter-agent messages already present in the trimmed trajectory (context-awareness)

The memo uses structural anchors — method names, class names, symbol names — rather than line numbers, which shift as both agents edit. It identifies which files Agent 2 modifies, which symbols it introduces, and what Agent 1 must not duplicate.

**Prompt variants:** when `--classify-model` is passed to the standalone `generate` command, the trajectory is first classified by error type and a targeted prompt is selected:

| Error category | Prompt emphasis |
|---|---|
| `file_management_errors` | Exhaustive symbol-level DO-NOT-DUPLICATE list |
| `misunderstood_intention`, `did_not_follow_instruction`, `insufficient_clarification` | Conceptual alignment + contract/interface Agent 1 must respect |
| `incomplete_implementation`, `insufficient_analysis`, `insufficient_debugging`, `insufficient_testing` | Shared dependencies, integration points, prerequisite logic |
| (default) | File paths + changed sections + concrete placement guidance |

The `synthesize` command always uses the default prompt (no classification). Classification is only available via the standalone `generate` command.

**2c. Generate acknowledgment (Agent 1 → Agent 2)**

A second LLM call generates Agent 1's reply to the memo. The prompt provides Agent 1's feature description, the memo it just received, and the ground-truth patch for Agent 1's feature. The acknowledgment:

- References specific points from the memo that affect Agent 1's work
- States which files and named locations Agent 1 will modify
- Confirms which areas from the memo Agent 1 will not touch
- Flags any remaining ambiguity or overlap

**2d. Build synthetic turns with monotonic timestamps and paired observations**

All synthetic turns are assigned sequential IDs continuing from the last real turn's ID, and monotonic timestamps continuing from the last real turn's timestamp (1-second increments). Every action turn is immediately followed by an observation turn, matching the real OpenHands trajectory format:

| Turn | `source` | `action`/`observation` | Description |
|---|---|---|---|
| Incoming message | `user` | `action: message` | Agent 2 → Agent 1 memo, tagged `[Inter-agent message]` |
| Outgoing message | `agent` | `action: message` | Agent 1 → Agent 2 acknowledgment, tagged `[Inter-agent message]` |
| Edit (×N) | `agent` | `action: edit` | One turn per hunk in `gt_patch_f1` |
| Edit observation (×N) | `agent` | `observation: edit` | Paired result with `cause`, `content` (cat -n snippet), `extras` (diff, old/new content) |
| Submit | `agent` | `action: run` | `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT` |
| Submit observation | `agent` | `observation: run` | Paired result with exit code 0 |

**2e. Convert `gt_patch_f1` to edit turns**

`patch_to_edit_turns()` parses Agent 1's ground-truth feature patch with `unidiff`. Each hunk becomes one OpenHands `edit` action with:
- `args.command = "str_replace"`
- `args.path = "/workspace/" + file_path`
- `args.old_str` — removed + context lines from the hunk
- `args.new_str` — added + context lines from the hunk
- Pure-context hunks (no changes) are skipped

Pure-addition hunks (new files, new functions) have an empty `old_str`.

**2f. Write output**

```
midtraining_output/{repo}/task{task_id}/feature{f1}_feature{f2}/
├── midtraining_traj.json    # assembled OpenHands trajectory
├── memo.json        # {"memo": <content>, "acknowledgment": <content>}
└── meta.json        # case metadata, trim_turn, edit_turns_added, memo_model
```

#### Final trajectory structure

```
[real coop turns 0 … trim_turn-1]
+ [incoming memo turn]
+ [outgoing acknowledgment turn]
+ [edit_1, obs_1, edit_2, obs_2, …, edit_N, obs_N]   ← from gt_patch_f1
+ [submit_turn, submit_obs]
```

---

### Stage 3 — `evaluate`

**Input:** `cases.json`, `midtraining_output/` (from `synthesize`), `cooperbench/dataset/`  
**Output:** `midtraining_output/{repo}/task{id}/feature{f1}_feature{f2}/result.json`

For each synthesized case, runs a Docker-based merge+test evaluation:

1. **Derives a patch** from the synthesized trajectory's edit action turns (`action == "edit"`) by reconstructing a unified diff from `old_str`/`new_str` pairs.
2. **Merges** Agent 1's derived patch with Agent 2's `coop_wo_comm` patch using `merge_and_test()` from `cooperdata.eval.sandbox` — tries naive merge first, falls back to union merge.
3. **Runs both test suites** (`feature{f1}/tests.patch` and `feature{f2}/tests.patch`) against the merged result inside the task's Docker container.

If the task's Docker image is not present locally, it is built automatically from `cooperbench/dataset/{repo}/task{id}/Dockerfile` (pass `--no-auto-build` to disable).

**`result.json` schema:**
```json
{
  "case": {"repo": "...", "task_id": N, "feature1_id": N, "feature2_id": N, "model": "...", "k": N},
  "merge": {"status": "clean|conflict", "strategy": "naive|union", "diff": "..."},
  "feature1": {"passed": true|false, "test_output": "..."},
  "feature2": {"passed": true|false, "test_output": "..."},
  "both_passed": true|false,
  "error": null,
  "patch1_lines": N,
  "patch2_lines": N
}
```

`both_passed: true` means the synthesized trajectory, when its edits are extracted as a patch and merged with Agent 2's patch, produces a clean merge that passes both feature test suites — the gold standard for a correct cooperative outcome.

---

## Running the pipeline

```bash
# Full pipeline (analyze → synthesize → evaluate)
uv run python cooperhelp/run.py pipeline \
  --model gemini/gemini-3-flash-preview \
  --output cooperhelp/midtraining_output \
  --work-dir cooperhelp/work

# Without Docker evaluation
uv run python cooperhelp/run.py pipeline \
  --model gemini/gemini-3-flash-preview \
  --output cooperhelp/midtraining_output \
  --work-dir cooperhelp/work \
  --skip-evaluate

# Individual stages
uv run python cooperhelp/run.py analyze \
  --output cooperhelp/cases.json

uv run python cooperhelp/run.py synthesize \
  --cases cooperhelp/cases.json \
  --model gemini/gemini-3-flash-preview \
  --output cooperhelp/midtraining_output

uv run python cooperhelp/run.py evaluate \
  --cases cooperhelp/cases.json \
  --output cooperhelp/midtraining_output

# Limit to first N cases for test runs
uv run python cooperhelp/run.py synthesize \
  --cases cooperhelp/cases.json \
  --model gemini/gemini-3-flash-preview \
  --output cooperhelp/midtraining_output \
  --limit 5 --force
```

`coopertraj` and `cooperbench/dataset` are resolved automatically from the workspace root, or overridden via `COOPERTRAJ_DIR` and `COOPERBENCH_DATASET_DIR` in `.env`.

---

## Output format

The `midtraining_traj.json` files are OpenHands action/observation trajectories — the same format as `coopertraj/coop/`. Each turn is a JSON object with fields that vary by turn type:

**Action turns:**
```json
{
  "id": 36,
  "timestamp": "2025-10-20T07:31:57.819036",
  "source": "agent",
  "action": "edit",
  "message": "Applying ground-truth changes to dspy/adapters/types/tool.py",
  "args": {"command": "str_replace", "path": "/workspace/...", "old_str": "...", "new_str": "..."}
}
```

**Observation turns:**
```json
{
  "id": 37,
  "timestamp": "2025-10-20T07:31:58.819036",
  "source": "agent",
  "cause": 36,
  "observation": "edit",
  "message": "I edited the file /workspace/...",
  "content": "The file ... has been edited. Here's the result of running `cat -n`...",
  "extras": {"path": "...", "prev_exist": true, "old_content": "...", "new_content": "...", "diff": "..."}
}
```

The synthetic turns lack `tool_call_metadata` and `llm_metrics` (agent runtime fields that cannot be reconstructed offline). All other structural fields match the real trajectory format.

This format is **not** directly compatible with the `coopertrain` SFT pipeline, which expects `mini_swe_agent` chat-format trajectories (`{"messages": [{"role": ..., "content": ...}]}`). A converter from OpenHands action/observation format to `messages` arrays would be needed to use this output with `coopertrain`.

---

## Known limitations

### 1. Failure detection misses non-edit conflicts

`find_failure_point()` only inspects `action == "edit"` turns. Some agents (e.g. `gpt5`) modify files via `action == "run"` with `applypatch` or `sed -i`. These are invisible to the diff-based detector; the heuristic fallback is used instead, which is less precise.

### 2. Pure-deletion hunks produce empty `new_str`

`patch_to_edit_turns()` produces edit turns with `new_str = ""` for hunks that delete lines without adding any. Whether the OpenHands `str_replace` command handles empty `new_str` as a deletion depends on the agent runtime.

### 3. Patch extraction is approximate

`_extract_patch_from_traj()` reconstructs a unified diff from `old_str`/`new_str` pairs in the edit turns. The resulting patch uses line-count headers (`@@ -1,N +1,M @@`) without true line offsets, which is sufficient for `git apply` on a clean repo but may fail if the same file is edited in multiple non-contiguous hunks that git cannot reconcile. Cases where this fails surface as `error` in `result.json`.

### 4. Memo quality is flash-model dependent

The default `gemini-3-flash-preview` model occasionally produces memos that are too vague (missing file paths) or that reference line numbers instead of structural anchors. No filtering or quality gate is applied to the memo before it is injected into the trajectory.

### 5. `synthesize` always uses the default prompt

The optional error-classification-driven prompt selection (targeting `file_management_errors`, intent mismatches, etc.) is only available via the standalone `generate` command with `--classify-model`. The `synthesize` command always uses the generic `MEMO_PROMPT`.

### 6. Training format gap

The output is in OpenHands format, but the `coopertrain` training infrastructure expects a different format (`mini_swe_agent` messages arrays). A conversion layer is needed before this data can be used with `coopertrain`.

---

## Obsolete commands (still present, not used in the main pipeline)

The CLI retains three commands from an earlier architecture that required Docker and Redis:

| Command | Description | Why obsolete |
|---|---|---|
| `generate` | Generates memos to `memos.json` (no trajectory assembly) | Superseded by `synthesize`, which generates the memo and assembles the trajectory in one step. Still useful for memo-only generation with `--classify-model`. |
| `rerun` | Re-runs Agent 1 inside Docker with the memo seeded into Redis | Requires Docker + Redis; hit `LimitsExceeded` on ~50% of cases; costs $0.50–5.00 per case. Replaced by offline synthesis. |
| `export` | Evaluates rerun patches and exports passing cases | Dependent on `rerun` output; no longer part of the pipeline. |
