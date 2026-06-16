# cooperhelp — pipeline overview

## Intention

Multi-agent coding benchmarks (CooperBench) run two agents on parallel feature branches whose patches must merge cleanly. Some tasks are solved when agents work independently but fail when they try to cooperate — the communication itself introduces errors or conflicts. These *regression cases* are exactly where cooperation needs to improve.

cooperhelp turns those failures into SFT training trajectories. For each regression case it:

1. Identifies where coordination broke down in the original cooperative trajectory.
2. Trims the trajectory at that point, discarding the bad edits.
3. Synthesises a bidirectional coordination exchange (memo + acknowledgment) via LLM.
4. Appends the correct edits derived from the ground-truth patch.
5. Saves the assembled trajectory in mini-swe-agent chat format — one from Agent 1's perspective, one from Agent 2's.

The result is a dataset that teaches agents both how to *send* and how to *receive* concise coordination messages that prevent merge conflicts — without re-running any agent.

---

## External dependencies

| Dependency | Role |
|---|---|
| `datasets/{run}/coop/` | Coop trajectory run directory (e.g. `datasets/qwen9b-coop-mini-swe-agent/coop/`) |
| `cooperbench/dataset/` | Task descriptions (`feature.md`) and ground-truth patches (`feature.patch`) |

No Docker, Redis, or agent execution is required for the synthesis pipeline.
Docker is only needed for the optional `evaluate` stage.

---

## Pipeline stages

```
datasets/{run}/coop/
    │
    ▼
┌─────────┐   cases.json   ┌─────────────┐   ┌──────────┐   result.json
│ analyze │ ─────────────► │ synthesize  │ ──►│ evaluate │ ─────────────►
└─────────┘                └─────────────┘   └──────────┘
                                 {output}/
```

All three stages can be run individually or chained with `cooperhelp pipeline`.
The evaluate stage requires Docker; use `--skip-evaluate` to run offline only.

---

### Stage 1 — `analyze`

**Input:** `datasets/{run}/coop/`  
**Output:** `cases.json`

Scans `eval.json` files in the coop run directory. A *regression case* is a pair directory where:

- `eval.json` has `both_passed: false`
- `conversation.json` is non-empty (agents actually sent messages)

This isolates cases where communication was the causal factor — the agents tried to coordinate but the outcome was worse than if they hadn't.

#### Failure point detection

For each regression case the analyzer extracts a `FailurePoint` from Agent 1's trajectory:

**1. Diff-based detection (preferred)**

Agent 2's patch (`agent{f2}.patch`) is parsed with `unidiff` to extract the set of files Agent 2 modifies. The trajectory messages are scanned for Agent 1's first bash command that touches any of those files. The last `[Message from agent2]` received *before* that command becomes the `FailurePoint`.

**2. Heuristic fallback**

If no file-level overlap is found, falls back to the index of the last received or sent inter-agent message.

`FailurePoint` captures:
- `last_received_message` — the last coordination message Agent 1 saw before the bad edit
- `final_edit_path` — the conflicting file path (if detected)
- `turn_index` — message index where the conflict begins

For Agent 2, the symmetric `agent2_failure_point` is detected using Agent 1's patch as the conflict file set. Currently uses the heuristic fallback for all cases since the coop run's Agent 1 patch is not always available separately.

---

### Stage 2 — `synthesize`

**Input:** `cases.json`, `cooperbench/dataset/`  
**Output:** `{output}/{repo}/task{id}/feature{f1}_feature{f2}/`

For each regression case, builds two corrected trajectories entirely offline — one from each agent's perspective.

#### Sub-steps

**2a. Trim the original trajectory**

Agent 1's real cooperative trajectory is truncated at `failure_point.turn_index` (exclusive), preserving all exploration, tool calls, and reasoning up to (but not including) the conflicting edit.

**2b. Generate coordination memo (Agent 2 → Agent 1)**

One LLM call generates a synthetic coordination message from Agent 2 to Agent 1. The prompt provides:

- Agent 1's and Agent 2's feature descriptions (`feature.md`)
- Agent 2's actual patch (what Agent 2 concretely produces)
- The ground-truth patch for Agent 2's feature (for reference)
- Any prior inter-agent messages already present in the trimmed trajectory

**2c. Generate acknowledgment (Agent 1 → Agent 2)**

A second LLM call generates Agent 1's reply: which files it will modify, which areas it won't touch, any remaining ambiguity.

Both the memo and acknowledgment are written to `memo.json` and reused for Agent 2's trajectory — no additional LLM calls needed for Agent 2.

**2d. Build synthetic messages in mini-swe-agent chat format**

The output format is identical to the source trajectories: a `messages` array with `role/content/tool_calls`. Synthetic turns appended to Agent 1's trajectory:

| Role | Content | Description |
|---|---|---|
| `user` | `[Message from agent2]: {memo}` | Agent 1 receives the memo |
| `assistant` | tool_call: `send_message agent2 <<'MSG'\n{ack}\nMSG` | Agent 1 sends acknowledgment |
| `tool` | `{"returncode": 0, "output": "Message sent to agent2"}` | Tool result |
| `assistant` | tool_call: `bash` applying each hunk from `gt_patch_f1` | Edit turns (one per hunk) |
| `tool` | bash output | Observation per edit |
| `assistant` | tool_call: `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT` | Submit |
| `tool` | submit output | Final observation |

**2e. Agent 2's perspective (symmetric)**

`synthesize_agent2_case()` reads the already-written `memo.json` and builds Agent 2's trajectory from `agent{f2}_traj.json`. No additional LLM calls. The coordination is symmetric:

- Agent 2 *sends* the memo: `send_message agent1 <<'MSG'\n{memo}\nMSG`
- Agent 2 *receives* the acknowledgment: `[Message from agent1]: {ack}`
- Ground-truth edits appended from `gt_patch_f2`

**2f. Write output**

```
{output}/{repo}/task{task_id}/feature{f1}_feature{f2}/
├── agent1_traj.json   # Agent 1: receives memo, sends ack, applies gt_patch_f1
├── agent2_traj.json   # Agent 2: sends memo, receives ack, applies gt_patch_f2
├── memo.json          # {"memo": <content>, "acknowledgment": <content>}
└── meta.json          # trim_turn, edit_messages_added, prior_messages_count, memo_model
```

#### Final trajectory structure

```
Agent 1:
  [real coop messages 0 … trim_turn-1]
  + [user: incoming memo]
  + [assistant: send_message ack → tool result]
  + [assistant: bash edit_1 → tool result, …, assistant: bash edit_N → tool result]
  + [assistant: submit → tool result]

Agent 2:
  [real coop messages 0 … agent2_trim_turn-1]
  + [assistant: send_message memo → tool result]
  + [user: incoming ack]
  + [assistant: bash edit_1 → tool result, …, assistant: bash edit_N → tool result]
  + [assistant: submit → tool result]
```

---

### Stage 3 — `evaluate`

**Input:** `cases.json`, `{output}/` (from `synthesize`), `cooperbench/dataset/`  
**Output:** `{output}/{repo}/task{id}/feature{f1}_feature{f2}/result.json`

For each synthesized case, runs a Docker-based merge+test evaluation using the ground-truth patches directly:

1. Loads `gt_patch_f1` and `gt_patch_f2` from `cooperbench/dataset/`
2. **Merges** them using `merge_and_test()` from `cooperdata.eval.sandbox` — tries naive merge first, falls back to union merge
3. **Runs both test suites** against the merged result inside the task's Docker container

If the task's Docker image is not present locally, it is built automatically from `cooperbench/dataset/{repo}/task{id}/Dockerfile`.

**`result.json` schema:**
```json
{
  "case": {"repo": "...", "task_id": N, "feature1_id": N, "feature2_id": N, "model": "...", "run_name": "..."},
  "merge": {"status": "clean|conflict", "strategy": "naive|union", "diff": "..."},
  "feature1": {"passed": true|false, "tests_passed": N, "tests_failed": N, "test_output": "..."},
  "feature2": {"passed": true|false, "tests_passed": N, "tests_failed": N, "test_output": "..."},
  "both_passed": true|false,
  "error": null,
  "patch1_lines": N,
  "patch2_lines": N,
  "agent1_approx_tokens": N,
  "agent2_approx_tokens": N,
  "total_approx_tokens": N
}
```

`both_passed: true` means the ground-truth patches merge cleanly and both feature test suites pass — confirming the task pair is a valid regression case where coordination failure (not task difficulty) caused the original coop run to fail.

---

## Running the pipeline

```bash
# Full pipeline (analyze → synthesize → evaluate)
uv run python cooperhelp/run.py pipeline \
  --model gemini/gemini-2.5-flash \
  --output cooperhelp/midtraining_output \
  --work-dir cooperhelp/work

# Without Docker evaluation
uv run python cooperhelp/run.py pipeline \
  --model gemini/gemini-2.5-flash \
  --output cooperhelp/midtraining_output \
  --work-dir cooperhelp/work \
  --skip-evaluate

# Individual stages
uv run python cooperhelp/run.py analyze \
  --output cooperhelp/work/cases.json

uv run python cooperhelp/run.py synthesize \
  --cases cooperhelp/work/cases.json \
  --model gemini/gemini-2.5-flash \
  --output cooperhelp/midtraining_output

uv run python cooperhelp/run.py evaluate \
  --cases cooperhelp/work/cases.json \
  --output cooperhelp/midtraining_output

# Limit to first N cases for test runs
uv run python cooperhelp/run.py synthesize \
  --cases cooperhelp/work/cases.json \
  --model gemini/gemini-2.5-flash \
  --output cooperhelp/midtraining_output \
  --limit 5 --force
```

`--coop-dir` defaults to `datasets/qwen9b-coop-mini-swe-agent/coop` and `cooperbench/dataset` is resolved from the workspace root. Both can be overridden via `COOP_DIR` and `COOPERBENCH_DATASET_DIR` in `.env`.

---

## Output format

`agent1_traj.json` and `agent2_traj.json` are in mini-swe-agent-1.1 chat format — identical to the source trajectory files and directly usable with the `coopertrain` SFT pipeline:

```json
{
  "repo": "click_task",
  "task_id": 3299,
  "feature_id": 2,
  "agent_id": "agent1",
  "model": "openai/Qwen/Qwen3.5-9B",
  "run_name": "qwen9b-coop-mini-swe",
  "status": "Submitted",
  "steps": 45,
  "messages": [
    {"role": "system",    "content": "..."},
    {"role": "user",      "content": "## Your Task\n..."},
    {"role": "assistant", "content": "...", "tool_calls": [{"function": {"name": "bash", "arguments": "{\"command\": \"...\"}"}}]},
    {"role": "tool",      "content": "{\"returncode\": 0, \"output\": \"...\"}"},
    {"role": "user",      "content": "[Message from agent2]: ..."},
    {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "bash", "arguments": "{\"command\": \"send_message agent2 <<'MSG'\\n...\\nMSG\"}"}}]},
    {"role": "tool",      "content": "{\"returncode\": 0, \"output\": \"Message sent to agent2\"}"}
  ]
}
```

---

## Known limitations

### 1. Failure detection misses file modifications via complex bash

`find_failure_point()` scans tool call `command` strings for file path patterns. Agents that modify files via multi-step bash pipelines or unusual patterns may not be detected; the heuristic fallback is used instead.

### 2. Agent 2 trim point uses heuristic fallback

`agent2_failure_point` detection uses Agent 1's patch as the conflict file set. Since the Agent 1 coop patch is not always separately available, detection currently falls back to the last inter-agent message index for all cases.

### 3. Evaluation uses ground-truth patches, not trajectory edits

`evaluate` merges `gt_patch_f1` + `gt_patch_f2` directly — it measures whether the task pair is structurally compatible, not whether the specific edits in the synthesized trajectory would produce a passing merge. `both_passed: true` validates the task pair, not the memo content.

### 4. Memo quality is model-dependent

No filtering or quality gate is applied to the generated memo. Flash-class models occasionally produce memos that reference line numbers (which shift) or omit key file paths.

### 5. `synthesize` always uses the default prompt

Error-classification-driven prompt variants are only available via the standalone `generate` command with `--classify-model`. The `synthesize` command always uses the generic `MEMO_PROMPT`.

---

## Obsolete commands (still present, not used in the main pipeline)

| Command | Description | Why obsolete |
|---|---|---|
| `generate` | Generates memos to `memos.json` (no trajectory assembly) | Superseded by `synthesize`. Still useful for memo-only generation with `--classify-model`. |
| `rerun` | Re-runs Agent 1 inside Docker with the memo seeded into Redis | Requires Docker + Redis; replaced by offline synthesis. |
| `export` | Evaluates rerun patches and exports passing cases | Dependent on `rerun` output; no longer part of the pipeline. |
