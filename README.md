# CooperData

Data generation pipeline for CooperBench benchmark tasks. Builds tasks consisting of multiple synthetic features that pairwise conflict under `git merge`, each carrying a runnable test suite, from any GitHub repository backed by a [SWE-smith](https://github.com/SWE-smith/SWE-smith) Docker image.

## Overview

A benchmark **task** is a frozen codebase snapshot (at a PR's base commit) plus two or more **features**, where:

- Each feature is a pair of patches: `feature.patch` (implementation) and `tests.patch` (tests that pass only when the feature is applied).
- Every pair of features conflicts under `git merge --no-ff` (conflict markers appear).
- A single `combined.patch` implements all features and independently passes every feature's tests.

The pipeline has two phases: a **one-time image conversion** (per repo) and a **five-stage generation pipeline** (per run).

```
SWE-smith image ──► Base image  ──►  collect ──► filter ──► seed ──► generate ──► combine
                    (per repo)
```

### Per-repo Docker images

- **Base image** (`akhatua2/cooperdata-<repo>:base`, built once): a SWE-smith image plus a full `git clone` of the real repo and a language-aware `runner.sh` baked in.
- **Task image** (`akhatua2/cooperdata-<repo>:task<N>`, built per task in ~5 s): base image with `git checkout <base_commit>` and the per-language install step.

## Prerequisites

- Docker running locally.
- A [GitHub token](https://github.com/settings/tokens) with `public_repo` scope (`GITHUB_TOKEN` in `.env`).
- One LLM key (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY`).
- Optional: `docker login` if you want to push base images to Docker Hub.

Copy `.env.example` → `.env` and fill in the keys you need.

## Step 1: Build the base image

Everything past `--repo` is auto-resolved from the SWE-smith profile (image
hash, clone URL, runner kind, install command).  You only need the
`owner/repo` slug:

```bash
python -m cooperdata.generation.ingest.convert_swesmith base --repo spf13/cobra
```

Add `--push` to upload to Docker Hub.  Explicit overrides
(`--swesmith-image`, `--runner-type`, `--repo-name`, `--github-url`) are
available for repos that don't have a SWE-smith profile.

## Step 2: Run the pipeline

```bash
python -m cooperdata.generation.pipeline \
    --repo spf13/cobra \
    --max-pulls 1000 \
    --max-tasks 3 \
    --target-features 3 \
    --max-features 4
```

### Stages

| # | Stage | What it does |
|---|-------|--------------|
| 1 | `collect` | Fetch merged PRs from GitHub; for each, pull the `merge_commit_sha^…merge_commit_sha` diff and split into `patch` and `test_patch` by filename. |
| 2 | `filter` | Drop PRs with empty test patch, oversize diffs, too many changed files, etc. |
| 3 | `seed` | For every candidate PR: create `dataset/<repo>_task/task<N>/feature1/` with the PR's gold patches, build the per-task Docker image, and validate that the feature's tests pass. |
| 4 | `generate` | LLM controller loop per task. `expand` writes a new feature that must (a) have its own tests pass alone and (b) `git merge --no-ff` into conflict markers against **every** existing feature. `decompose` splits a feature into sub-features under the same rule. Runs until `max_features` or the model can't produce more. |
| 5 | `combine` | For each surviving task, runs `mini-swe-agent` to produce one `combined.patch` that applies every feature's code changes together, then **externally** verifies (in a fresh container) that each feature's `tests.patch` still passes against it. Only saves `combined.patch` if that independent check succeeds. |
| 6 | `validate` | For every task with a verified `combined.patch`, runs pass@N solo + coop via [`cooperbench`](https://pypi.org/project/cooperbench/) `mini_swe_agent_v2` against a baseline endpoint (defaults to a Modal-served Qwen3.5-9B — see `src/cooperdata/eval/serve/qwen_modal.py`). Writes `baseline.json` to each task dir with aggregated pass@N stats, and stashes every trial's full log tree under one flat folder `logs/validate/<repo>-t<id>-<setting>-f<a>_<b>-trial<N>/` so trajectories are easy to harvest for SFT data. The PR body from `scripts/promote_tasks.py` renders the per-pair pass@N table when `baseline.json` is present. |

### Common flags

| Flag | Meaning | Default |
|------|---------|---------|
| `--use-swesmith` | Use the SWE-smith base image + Tier-2 per-task images. | off |
| `--max-pulls N` | Cap PRs pulled from GitHub. | 200 |
| `--max-tasks N` | Stop seeding after N validated tasks. | 0 (unlimited) |
| `--target-features N` | Target feature count per task in `generate`. | 8 |
| `--max-features N` | Hard cap. | 12 |
| `--model MODEL` | LiteLLM-compatible model string. | `gemini/gemini-3-flash-preview` |
| `--install-cmd CMD` | Per-task reinstall command. E.g. `go build ./...`, `npm install`, `pip install -e .`. | pip install |
| `--stage NAME` | Run only one stage (`collect`, `filter`, `seed`, `generate`, `combine`, `validate`). | all |
| `--baseline-trials N` | pass@N trials per setting (solo, coop) in `validate`. | 3 |
| `--baseline-concurrency N` | Parallel cooperbench runs per task in `validate`. | 6 |
| `--baseline-timeout S` | Per-trial timeout (seconds) in `validate`. | 1800 |
| `--from-run DIR` | Reuse earlier stages' outputs from a previous run dir. | - |
| `--concurrency N` | Parallel tasks in `generate`. | 1 |

## Output layout

The pipeline writes to `dataset_unverified/` (gitignored).  A manual review
step promotes verified tasks into `dataset/` (tracked in git) via a pull
request — one PR per task.

```
logs/pipeline_runs/<repo>_<timestamp>/
    pipeline_config.json
    stage1_collect/    prs.jsonl, <slug>-insts.jsonl, result.json
    stage2_filter/     candidates.jsonl, result.json
    stage3_seed/       result.json
    stage4_generate/   task<N>_result.json, result.json
    stage5_combine/    task<N>_result.json, result.json

dataset_unverified/<repo>_task/task<N>/     # fresh pipeline output, gitignored
    Dockerfile                 self-contained build recipe
    runner.sh                  language-aware test runner
    controller_log.json        generate-stage history + entanglement edges
    combined.patch             validated joint patch (on success)
    combined.candidate.patch   agent's unverified patch (on failure)
    combined_verification.json per-feature test results
    feature1/
        feature.md, feature.patch, tests.patch
    feature2/ …

dataset/<repo>_task/task<N>/                # promoted via PR, tracked in git
    (same layout)
```

## Promoting tasks to `dataset/`

A task is **viable** only if it has a verified `combined.patch` —
`verification.json` must report `all_features_valid`, `all_pairs_conflict`,
and `combined_verified`.  Baseline agent scores (`baseline.json`) are
rendered into the PR body when present but **do not gate promotion** —
even all-zero baselines can be opened as PRs so a reviewer can inspect
hard cases.

Before opening PRs, run the validate stage so `baseline.json` exists and
the PR body includes the pass@N table:

```bash
# Runs stage 6 only, against every task already produced by earlier stages.
uv run python -m cooperdata.generation.pipeline --repo spf13/cobra --stage validate
```

Then open PRs:

```bash
# Preview
uv run python scripts/promote_tasks.py --dry-run

# Open PRs
uv run python scripts/promote_tasks.py
```

Requires the `gh` CLI and a clean working tree.  The PR body shows
`verification.json` results plus the per-pair pass@N table from
`baseline.json` when available.  A reviewer merges if the task looks
correct; merged tasks live in `dataset/` and are loaded by the benchmark.

## Verifying a task

`scripts/verify_task.py` is a CLI wrapper over `cooperdata.eval.verify.verify_task`. It runs three independent checks per task:

1. **Noop**: apply only `tests.patch` → the tests added by the patch must fail.
2. **Oracle**: apply `feature.patch` + `tests.patch` → they must pass.
3. **3-way merge**: for every feature pair, apply each to a separate branch and run `git merge --no-ff` — conflict markers must appear.
4. **Combined**: if `combined.patch` exists, apply it in a fresh container and run every feature's tests.

```bash
# one task
python scripts/verify_task.py dataset/flask_task/task5797

# every task under a dataset root
python scripts/verify_task.py --all dataset/ --concurrency 2
```

Each task gets a `verification.json` written to its directory.

## Running an agent on a task

Once a task has been merged into `dataset/` (or you've checked out the PR
branch for an unmerged one), you can run an agent baseline against it using
[`cooperbench`](https://pypi.org/project/cooperbench/).  The solo setting
gives one agent all of the task's features and asks it to produce a single
patch; the coop setting splits them across two agents that must collaborate.

```bash
# Solo baseline on one task with Qwen3.5-9B via Together AI.
TOGETHERAI_API_KEY=$TOGETHER_API_KEY uv run cooperbench run \
    -r cobra_task -t 2231 \
    --setting solo \
    --backend docker \
    -a mini_swe_agent_v2 \
    -m together_ai/Qwen/Qwen3.5-9B \
    -n solo-qwen-2231
```

- `-r/-t` pick the repo and task (`dataset/<repo>/task<id>/` must exist).
- `-f 2,3` optionally restricts to one feature pair; by default all
  `N choose 2` pairs run.
- `-a mini_swe_agent_v2` selects the tool-calling agent framework;
  `mini_swe_agent` (default) uses the action-parsing v1.
- `-m` is any LiteLLM model string — Gemini, Anthropic, OpenAI,
  Together, etc.
- `--backend docker` runs containers locally; `modal` and `gcp` are also
  supported.

Results land under `logs/<experiment>/solo/<repo>/<task>/<features>/`:
`result.json` (metrics), `solo.patch` (agent output), `solo_traj.json`
(full trajectory + messages), plus the per-feature eval in
`evaluation.json`.

## Module layout

```
src/cooperdata/
├── __about__.py
├── utils.py
├── eval/
│   ├── backends/           # Docker backend
│   ├── sandbox.py          # Patch-execution primitives
│   ├── container.py        # Shared container helpers (start/exec/cp)
│   ├── runners.py          # Language-specific runner.sh templates
│   ├── test_parsers.py     # Per-framework test-output parsers (SWE-smith parsers when available)
│   └── verify.py           # verify_noop_oracle / verify_3way_merge / verify_combined
└── generation/
    ├── pipeline.py         # 5-stage orchestrator + CLI
    ├── ingest/
    │   ├── collect.py          # Stage 1 (PRs → instances)
    │   ├── onboard.py          # Stage 3 helpers (PR → task dir + Docker image)
    │   └── convert_swesmith.py # Tier-1/2 image conversion
    ├── generate/
    │   ├── controller.py       # Stage 4 LLM loop
    │   ├── expand.py           # One new feature
    │   ├── decompose.py        # Split a feature into sub-features
    │   └── combined.py         # Stage 5 combined-patch generation + verification
    └── validate/
        ├── validator.py        # check_conflicts_in_sandbox / run_tests_in_sandbox
        └── verify.py           # check_tests / check_conflicts wrappers
```
