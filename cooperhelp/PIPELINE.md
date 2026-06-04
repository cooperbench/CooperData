# cooperhelp — pipeline overview

## Intention

Multi-agent coding benchmarks (CooperBench) run two agents on parallel feature branches whose patches must merge cleanly. Some tasks are solved when agents work independently but fail when they try to cooperate — the communication itself introduces errors or conflicts. These *regression cases* are exactly where cooperation needs to improve.

cooperhelp turns those failures into supervised fine-tuning (SFT) training data. For each regression case it:
1. Synthesises a coordination memo that should have been sent between agents.
2. Re-runs the agent with that memo pre-loaded, verifying the task now passes.
3. Exports the successful trajectory + memo as a training example.

The result is a dataset that teaches agents *how* to coordinate on shared codebases.

---

## External dependencies

| Dependency | Role |
|---|---|
| `coopertraj/` | Trajectory archives from previous CooperBench runs (read-only input) |
| `cooperbench/dataset/` | Task descriptions (`feature.md`) and ground-truth patches (`feature.patch`) |
| cooperbench Python package | Agent runner, eval sandbox (`test_merged`), Redis utilities |
| Redis | Pre-seeds inter-agent inbox before agent re-run |
| Docker / Modal / GCP | Sandbox backend for agent execution and test evaluation |

---

## Pipeline stages

```
coopertraj/
    │
    ▼
┌─────────┐   cases.json   ┌──────────┐   memos.json   ┌───────┐   reruns/   ┌────────┐   sft_output/
│ analyze │ ─────────────► │ generate │ ──────────────► │ rerun │ ──────────► │ export │ ────────────►
└─────────┘                └──────────┘                 └───────┘             └────────┘
```

All four stages can be run individually or chained with `cooperhelp pipeline`.

---

### 1 — `analyze`

**Input:** `coopertraj/coop/` and `coopertraj/coop_wo_comm/`  
**Output:** `cases.json`

Scans aggregated result files (`aggregated_results_{model}_k{k}.json`) across both trajectory sets. A *regression case* is a (repo, task, feature-pair, model, k) tuple where:

- **coop** run: all aggregation strategies fail (`naive_ok`, `union_ok`, `llm_ok` all false)
- **coop_wo_comm** run: at least one strategy passes

For each regression case the analyzer also extracts a `FailurePoint` from the cooperative trajectory: the last inter-agent message Agent 1 received and the path of Agent 1's final file edit. This marks the moment where coordination broke down.

---

### 2 — `generate`

**Input:** `cases.json`, `cooperbench/dataset/`  
**Output:** `memos.json`

For each regression case, an LLM generates a synthetic coordination memo *from Agent 2 to Agent 1*. The prompt provides:

- Agent 1's and Agent 2's feature descriptions
- Agent 2's actual patch (from the `coop_wo_comm` run, i.e. what Agent 2 will produce)
- The ground-truth patch for Agent 2's feature (for context)

The generated memo is actionable and technical: it lists which files Agent 2 modifies, which line ranges and symbol names it touches, and what Agent 1 must not duplicate. This is the message Agent 1 *should have received* before starting work.

---

### 3 — `rerun`

**Input:** `memos.json`, `cooperbench/dataset/`  
**Output:** `reruns/{repo}/task{id}/f{n}_f{m}/rerun_result.json`

Re-runs Agent 1 on the original task, but with the synthetic memo pre-seeded into its Redis inbox before execution starts. Agent 1 therefore begins the task having already received Agent 2's coordination message.

Each rerun:
1. Generates a unique `run_id` and a namespaced Redis key (`run:{run_id}:agent1:inbox`).
2. Seeds the memo as a JSON message (`{from, to, content, timestamp}`).
3. Prepends a cooperation-scenario header to the task description.
4. Runs Agent 1 via the cooperbench agent runner inside the repo's Docker image.
5. Saves Agent 1's trajectory to `sft_traj_agent1.json`.

Agent 2's patch is taken directly from the `coop_wo_comm` run (unchanged).

---

### 4 — `export`

**Input:** `reruns/`  
**Output:** `sft_output/{repo}/task{id}/f{n}_f{m}/`

Merges Agent 1's new patch with Agent 2's original patch and runs the full test suite via cooperbench's `test_merged`. If both features pass (`both_passed: true`), the case is exported as:

```
sft_output/
└── {repo}/task{id}/f{n}_f{m}/
    ├── sft_traj_agent1.json   # Agent 1's full trajectory with the memo
    ├── memo.json              # The injected coordination memo
    └── eval.json              # Patch merge + test results
```

Cases where the merged patch still fails are silently dropped — only genuine improvements become training examples.

---

## Running the pipeline

```bash
# Individual stages
uv run python -m cooperhelp analyze  --coopertraj ../coopertraj --output cases.json
uv run python -m cooperhelp generate --cases cases.json --cooperbench-dataset ../cooperbench/dataset \
                                     --model anthropic/claude-sonnet-4-6 --output memos.json
uv run python -m cooperhelp rerun    --memos memos.json --cooperbench-dataset ../cooperbench/dataset \
                                     --agent-model anthropic/claude-sonnet-4-6 --backend docker
uv run python -m cooperhelp export   --reruns ./reruns --output ./sft_output

# All stages in one go
uv run python -m cooperhelp pipeline \
  --coopertraj ../coopertraj \
  --cooperbench-dataset ../cooperbench/dataset \
  --memo-model anthropic/claude-sonnet-4-6 \
  --agent-model anthropic/claude-sonnet-4-6 \
  --output ./sft_output
```

Use `--limit N` on `generate` or `rerun` for quick test runs over a small slice of cases.
