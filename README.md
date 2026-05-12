# CooperData

Data generation pipeline for [CooperBench](https://pypi.org/project/cooperbench/) benchmark tasks. Builds tasks consisting of multiple synthetic features that pairwise conflict under `git merge`, each carrying a runnable test suite, from any GitHub repository backed by a [SWE-smith](https://github.com/SWE-smith/SWE-smith) Docker image.

## Prerequisites

- Docker running locally.
- **SWE-smith** cloned and its path exported:
  ```bash
  git clone https://github.com/SWE-smith/SWE-smith.git ~/SWE-smith
  export SWESMITH_PATH=~/SWE-smith   # add to ~/.bashrc or ~/.zshrc to persist
  ```
- `.env` populated — `cp .env.example .env` and fill in:
  - `GITHUB_TOKEN` (classic PAT with `public_repo` scope)
  - One LLM key (`GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`)
  - `BASELINE_URL`, `BASELINE_MODEL`, `BASELINE_API_KEY` (stage 6)

## 1. Deploy the baseline model (once)

Stage 6 scores every candidate task against an OpenAI-compatible endpoint. The default setup serves Qwen3.5-9B on Modal with vLLM (single H100, 32K context):

```bash
uv run modal deploy src/cooperdata/eval/serve/qwen_modal.py
```

Copy the printed URL + `/v1` into `.env` as `BASELINE_URL`.

## 2. Build the per-repo base image (once per repo)

```bash
uv run python -m cooperdata.generation.ingest.convert_swesmith base --repo spf13/cobra
```

Everything past `--repo` is auto-resolved from the SWE-smith profile (image hash, clone URL, runner kind, install command). Add `--push` to upload to Docker Hub.

## 3. Run the generation pipeline

```bash
uv run python -m cooperdata.generation.pipeline \
    --repo spf13/cobra \
    --max-pulls 1000 \
    --max-tasks 10 \
    --target-features 3 \
    --max-features 4 \
    --concurrency 10
```

Stages run in order: `collect → filter → seed → generate → combine → validate`. Each writes to `logs/pipeline_runs/<repo>_task/stageN_<name>/`; per-task artifacts land in `dataset_unverified/<repo>_task/taskN/`.

Re-run a single stage with `--stage <name>` (useful for `validate` after `combine`).

## 4. Promote verified tasks via PR

```bash
# Preview
uv run python scripts/promote_tasks.py --dry-run

# Open one PR per viable task
uv run python scripts/promote_tasks.py
```

A task is viable when `verification.json` reports `all_features_valid`, `all_pairs_conflict`, and `combined_verified`. The PR body shows the verification results and — if `baseline.json` is present — the per-pair pass@N table from stage 6. Baseline scores are informational, not a promotion gate. Requires `gh` CLI and a clean working tree.

## Verifying an individual task

```bash
# One task
uv run python scripts/verify_task.py dataset/flask_task/task5797

# Every task under a root
uv run python scripts/verify_task.py --all dataset/ --concurrency 2
```

## Running an agent against a task

```bash
uv run cooperbench run \
    -r cobra_task -t 2231 \
    --setting solo --backend docker \
    -a mini_swe_agent_v2 \
    -m "$BASELINE_MODEL" \
    --dataset-dir dataset_unverified \
    -n solo-qwen-2231
```

Results under `logs/solo-qwen-2231/solo/<repo>/<task>/<features>/` (`result.json`, `solo.patch`, `solo_traj.json`, `eval.json`).
