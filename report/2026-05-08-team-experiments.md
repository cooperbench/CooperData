# Team experiment registry — snapshot 2026-05-08

Mirrored from the team Google Sheet
(`docs.google.com/spreadsheets/d/1D18voT5Yxr4BxR4qowNmS91qR4q_4F7VmRUTCNJlVwk`)
on 2026-05-08.

This snapshot adds the 9B and 35B-A3B-SFT pass@5 numbers from the 2026-05-07/08
runs to the **Task Inventory** tab. Other tabs are unchanged from the source.

## Sheet definitions

1. **Data Registry** — every training dataset that exists. One row per dataset.
2. **Training Runs** — every fine-tuning run. One row per checkpoint. References Data ID.
3. **Eval Results** — every evaluation. One row per (checkpoint × eval set × mode). References Run ID.
4. **Task Inventory** *(optional)* — characterization of CooperBench tasks (solo vs coop pass rate).

### ID conventions
- **Data ID**: `{method}-{owner-initials}-v{N}` — e.g. `solo2coop-wt-v1`
- **Run ID**: `{model}-{data-id}-{method}-{date}` — e.g. `qwen35-9b-solo2coop-wt-v1-fullft-20260420`
- **Eval ID**: `{run-id}__{evalset}__{mode}__{run#}` — e.g. `…__flash__coop__r2`

### Filling rules
- Always fill **Owner** and **Date** — these are the most common things to miss.
- If a column does not apply, write `—` (em dash). Do NOT leave blank: blank = "I forgot".
- **Avg Reward** is mean episode reward; **Pass@k** is `# tasks solved in k attempts / # tasks`.
- Single-task evals: `# Tasks = 1`, leave Pass@k as `—`, use Avg Reward instead.
- **Notes**: keep to one sentence. Long observations belong in a linked doc.

---

## 1. Data Registry

| Data ID | Model | Generation Method | Owner | Source Tasks | # Trajectories | # Turns | Filtered? | Filter Description | Storage Path / HF Link | Date | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| solo-qwen35-9b-wt-v0 | Qwen 3.5 9B | Solo collection (Qwen3.5-9B) | Wenze | dottxt_ai_outlines_task:t1706:f6:f7 (single task) | 24 | 900 | No | | local | 2026-04-08 | |
| solo-qwen35-9b-wt-v1 | Qwen 3.5 9B | Solo collection (Qwen3.5-9B) | Wenze | dottxt_ai_outlines_task:t1706:f3:f6 (single task) | 75 | 1340 | No | — | local: chenwenze/CooperTrain | 2026-04-15 | Used as base for filtering experiment. |
| solo-qwen35-9b-filtered-wt-v1 | Qwen3.5-9B | Filter of solo-qwen35-9b-wt-v1 | Wenze | same as parent | 39 | 532 | Yes | reward=1.0; 0 bug loops; composite≤0.35; min_tokens≥30; diverse step buckets (5-8/9-12/13-16/17-20) | local | 2026-04-18 | 60% turn reduction. Lifted full-FT pass from 62.5%→90.6% on the source task. |
| cooperdata-flash-base-v1 | Qwen3.5-35B-A3B | Solo + Coop characterization | Wenze | CooperBench-Flash (9 tasks: cobra_*, flask_*) | — | — | No | — | github.com/cooperbench/CooperData | 2026-04-19 | Characterization only (pass-rate baselines), not a training set. |
| solo2coop-wt-v1 | Qwen3.5-35B-A3B | Solo→Coop synthesis (10-step pipeline) | Wenze | 11-task whitelist where solo both_passed=True | 138 | 6569 | No | — | logs/sft_solo_to_coop_v1/coop/ | 2026-04-22 | 169 solo trajs in → 138 coop trajs out. 4 breakpoints synthesized: planning/kickoff/midedit/farewell. |
| CodeConflict/cooperator-sft-data | Qwen3.5-35B-A3B-Fp8 | 4 Agent → Coop | Arpan | 4-agent setting transformed | 792 | 54324 | No | — | CodeConflict/cooperator-sft-data | 2026-04-09 | |
| solo-plus-coop-gemini-3-pro | Gemini-3-pro | Solo + Coop collection | Yule | CooperBench | 1472 | 41002 | No | | local | 2026-04-09 | |
| solo-gemini-3-pro-success | Gemini-3-pro | Solo collection | Yule | CooperBench | 238 | 7078 | Yes | reward = 1.0 | local | 2026-04-12 | |
| solo-gemini-3-pro-filtered | Gemini-3-pro | Solo collection | Yule | CooperBench | 48 | 832 | Yes | gemini reward = 1.0 and qwen35 reward < 1.0; 0 bug loops; # turns ≤ 40, min tokens ≥ 30 | local | 2026-04-14 | |
| cooperator-sft-data | Qwen3.5-35B-A3B-Fp8 | 4 Agent → Coop | Yule | From CodeConflict/cooperator-sft-data, combined.json | 396 | 13066 | No | — | CodeConflict/cooperator-sft-data | 2026-04-14 | |
| cooperator-sft-data-filtered | Qwen3.5-35B-A3B-Fp8 | 4 Agent → Coop | Yule | From CodeConflict/cooperator-sft-data | 100 | 1977 | Yes | reward=1.0; 0 bug loops; no bug turns; min_tokens≥50; send messages | local | 2026-04-20 | |

## 2. Training Runs

| Run ID | Date | Owner | Base Model | Data ID | # Train Examples | Method | LR | LoRA Rank | Batch Size | Epochs | Steps | Final Loss | Compute | Checkpoint Path | Status | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen35-9b-base | — | — | Qwen3.5-9B | — | 0 | Base (no FT) | — | — | | — | — | — | — | — | Saved | Baseline; avg_reward=0.766 on source task. |
| qwen35-9b-solo-wt-v0-lora32 | 2026-04-08 | Wenze | Qwen3.5-9B | solo-qwen35-9b-wt-v0 | 900 | SFT-LoRA | 2.00E-05 | — | 8 | 10 | — | — | 0.37 | — | Saved | pass@1 = 24%, similar to base model. |
| qwen35-9b-solo-wt-v1-lora32-100 | 2026-04-16 | Wenze | Qwen3.5-9B | solo-qwen35-9b-wt-v1 | 100 | SFT-LoRA | — | 32 | | — | — | — | — | — | Saved | Underfit at 100 examples (avg_reward=0.656). |
| qwen35-9b-solo-wt-v1-lora32-300 | 2026-04-16 | Wenze | Qwen3.5-9B | solo-qwen35-9b-wt-v1 | 300 | SFT-LoRA | — | 32 | | — | — | — | — | — | Saved | — |
| qwen35-9b-solo-wt-v1-lora32-700 | 2026-04-16 | Wenze | Qwen3.5-9B | solo-qwen35-9b-wt-v1 | 700 | SFT-LoRA | — | 32 | | — | — | — | — | — | Saved | — |
| qwen35-9b-solo-wt-v1-lora32-1340 | 2026-04-16 | Wenze | Qwen3.5-9B | solo-qwen35-9b-wt-v1 | 1340 | SFT-LoRA | — | 32 | | — | — | — | — | — | Saved | — |
| qwen35-9b-solo-wt-v1-fullft-1340 | 2026-04-17 | Wenze | Qwen3.5-9B | solo-qwen35-9b-wt-v1 | 1340 | SFT-FullFT | — | — | | — | — | — | — | — | Saved | — |
| qwen35-9b-solo-filtered-wt-v1-fullft | 2026-04-18 | Wenze | Qwen3.5-9B | solo-qwen35-9b-filtered-wt-v1 | 532 | SFT-FullFT | — | — | | — | — | — | — | — | Saved | Filtering halved data, lifted pass 62.5%→90.6% on source task. |
| qwen35-9b-solo2coop-wt-v1-fullft-lr5e4 | 2026-04-22 | Wenze | Qwen3.5-9B | solo2coop-wt-v1 | 6569 | SFT-FullFT | 5e-4 | — | | 1 | 205 | ~1.7 | 8×H100 | — | Failed | Gradient explosion (gn=900 at step 3). Run 1. |
| qwen35-9b-solo2coop-wt-v1-fullft-lr2e5 | 2026-04-22 | Wenze | Qwen3.5-9B | solo2coop-wt-v1 | 6569 | SFT-FullFT | 2e-5 | — | | 1 | 205 | 0.2265 | 8×H100, 55 min | /dev/shm/models/qwen35-9b-solo-to-coop-sft-lr2e5 | Saved | Run 2. Clean training; 16.7 GB checkpoint. |
| qwen35-35b-solo-plus-coop-gemini-3-pro-lora16 | 2026-04-09 | Yule | Qwen3.5-35B-A3B | solo-plus-coop-gemini-3-pro | 1472 | SFT-LoRA | 1.00E-04 | 16 | 64 | 5 | 115 | 0.24 | 8xB200, 5h45min | local | Saved | |
| qwen35-35b-solo-gemini-3-pro-success-lora32 | 2026-04-12 | Yule | Qwen3.5-35B-A3B | solo-gemini-3-pro-success | 238 | SFT-LoRA | 1.00E-04 | 32 | 64 | 30 | 90 | 0.37 | 8xB200, 8h48min | local | Saved | |
| qwen35-35b-solo-gemini-3-pro-filtered-lora32 | 2026-04-14 | Yule | Qwen3.5-35B-A3B | solo-gemini-3-pro-filtered | 832 | SFT-LoRA | 1.00E-04 | 32 | 64 | 10 | 130 | 0.42 | 8xB200, 8h | local | Saved | |
| qwen35-9b-cooperator-sft-data-lora32 | 2026-04-20 | Yule | Qwen3.5-9B | cooperator-sft-data | 396 | SFT-LoRA | 5.00E-04 | 32 | 4 | 2 | 192 | 0.02 | 8xH100, 4h56min | local | Saved | |
| qwen35-9b-cooperator-sft-data-filtered-lora-32 | 2026-04-28 | Yule | Qwen3.5-9B | cooperator-sft-data-filtered | 100 | SFT-LoRA | 5.00E-04 | 32 | 4 | 8 | 200 | 0.002 | 8xH100, 4h55min | local | Saved | |

## 3. Eval Results

| Eval ID | Date | Owner | Run ID | Eval Set | # Tasks | Mode | Pass@1 | Pass@3 | Avg Reward | Failure Modes | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen35-9b-base__dottxt-t1706__solo__r1 | 2026-04-08 | Wenze | qwen35-9b-solo-wt-v0-lora32 | dottxt_ai_outlines_task:t1706:f6:f7 | 1 | Solo | 0.24 | — | — | — | similar performance to base model |
| qwen35-9b-base__dottxt-t1706__solo__r1 | 2026-04-16 | Wenze | qwen35-9b-base | dottxt_ai_outlines_task:t1706:f3:f6 | 1 | Solo | — | — | 0.766 | — | Baseline. |
| …lora32-100__dottxt-t1706__solo__r1 | 2026-04-16 | Wenze | qwen35-9b-solo-wt-v1-lora32-100 | dottxt_ai_outlines_task:t1706:f3:f6 | 1 | Solo | — | — | 0.656 | — | Underfit. |
| …lora32-300__dottxt-t1706__solo__r1 | 2026-04-16 | Wenze | qwen35-9b-solo-wt-v1-lora32-300 | dottxt_ai_outlines_task:t1706:f3:f6 | 1 | Solo | — | — | 0.719 | — | — |
| …lora32-700__dottxt-t1706__solo__r1 | 2026-04-16 | Wenze | qwen35-9b-solo-wt-v1-lora32-700 | dottxt_ai_outlines_task:t1706:f3:f6 | 1 | Solo | — | — | 0.766 | — | Matches base. |
| …lora32-1340__dottxt-t1706__solo__r1 | 2026-04-16 | Wenze | qwen35-9b-solo-wt-v1-lora32-1340 | dottxt_ai_outlines_task:t1706:f3:f6 | 1 | Solo | — | — | 0.797 | — | — |
| …fullft-1340__dottxt-t1706__solo__r1 | 2026-04-17 | Wenze | qwen35-9b-solo-wt-v1-fullft-1340 | dottxt_ai_outlines_task:t1706:f3:f6 | 1 | Solo | 0.625 | — | 0.812 | — | Pass=62.5%. |
| …filtered-fullft__dottxt-t1706__solo__r1 | 2026-04-18 | Wenze | qwen35-9b-solo-filtered-wt-v1-fullft | dottxt_ai_outlines_task:t1706:f3:f6 | 1 | Solo | 0.906 | — | — | — | Filter lifted pass 62.5%→90.6%. |
| …solo2coop-fullft-lr2e5__flash__coop__r1 | 2026-04-23 | Wenze | qwen35-9b-solo2coop-wt-v1-fullft-lr2e5 | CooperBench-Flash (11 tasks) | 50 (not a proper distribution) | Coop | 0.160 | — | — | LimitsExceeded; Docker pull fail | 8/50. Cooperates correctly but cannot solve hard SE tasks. Step limit (100). |
| …solo2coop-fullft-lr2e5__flash__coop__r2 | 2026-04-24 | Wenze | qwen35-9b-solo2coop-wt-v1-fullft-lr2e5 | CooperBench-Flash | 48 | Coop | 0.125 | — | — | LimitsExceeded; Docker pull fail | 6/48. Same checkpoint, second sampled run. |
| qwen35-35b-solo-plus-coop-gemini-3-pro-lora16__CooperBench__coop__r1 | 2026-04-09 | Yule | qwen35-35b-solo-plus-coop-gemini-3-pro-lora16 | CooperBench | 652 | Solo | 0.262 | — | — | — | 0.259→0.262 |
| qwen35-35b-solo-gemini-3-pro-success-lora32__CooperBench__solo__r1 | 2026-04-12 | Yule | qwen35-35b-solo-gemini-3-pro-success-lora32 | CooperBench | 652 | Solo | 0.293 | — | — | — | 0.259→0.293 |
| qwen35-35b-solo-gemini-3-pro-filtered-lora32__solo-gemini-3-pro-filtered__solo__r1 | 2026-04-14 | Yule | qwen35-35b-solo-gemini-3-pro-filtered-lora32 | solo-gemini-3-pro-filtered | 48 | Solo | 0.375 | — | — | — | 0 → 0.375 |
| qwen35-35b-solo-gemini-3-pro-filtered-lora32__solo-gemini-3-pro-success__solo__r1 | 2026-04-14 | Yule | qwen35-35b-solo-gemini-3-pro-filtered-lora32 | solo-gemini-3-pro-success | 238 | Solo | 0.528 | — | — | — | 0.525 → 0.528 |
| qwen35-9b-cooperator-sft-data-lora32__flash__coop__r1 | 2026-04-20 | Yule | qwen35-9b-cooperator-sft-data-lora32 | CooperBench Flash | 50 | Coop | — | 0.053 | — | — | 0.06→0.053; Message frequency: 0.144 |
| qwen35-9b-cooperator-sft-data-filtered-lora-32__flash__coop_r1 | 2026-04 | Yule | qwen35-9b-cooperator-sft-data-filtered-lora-32 | CooperBench Flash | 50 | Coop | — | 0.046 | — | — | 0.06→0.046; Message frequency: 0.186 |
| qwen35-9b-base__coop_pass_at_k__coop__r1-r5 | 2026-05-06 | Hao | qwen35-9b-base | coop_pass_at_k (23 tasks, 95 pairs) | 95 | Coop | 0.063 | 0.084 | — | LimitsExceeded ~85% | New: K=5 baseline on full coop_pass_at_k. pass@5=9/95 (9.5%). Trajs: gs://cooperbench-rollout-…/qwen35-9b-coop-pak.tar.gz |
| qwen35-35b-a3b-sft__coop_pass_at_k__coop__r1-r5 | 2026-05-08 | Hao | CodeConflict/cooperator-qwen35-35b-a3b-sft | coop_pass_at_k (23 tasks, 95 pairs) | 95 | Coop | 0.032 | 0.074 | — | LimitsExceeded; some merge conflicts | New: K=5 on full coop_pass_at_k. pass@5=11/95 (11.6%). Trajs: gs://cooperbench-rollout-…/qwen35b-a3b-sft-95pair-pak.tar.gz |

## 4. Task Inventory

Updated 2026-05-08 — added `Coop% @5` columns for both Qwen3.5-9B and Qwen3.5-35B-A3B-SFT
based on the 4-VM K=5 run on `coop_pass_at_k`. Solo / Coop columns are unchanged.

`Coop% @5 (model)` = number of feature pairs that passed at least once in K=5 coop runs / total pairs.

| Task ID | # tasks | Subset | Source Repo | Solo Pass | Solo % | Coop Pass | Coop % | Coop% @5 (Qwen3.5-9B) | Coop% @5 (Qwen3.5-35B-A3B-SFT) | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| cobra_task:2018 | | CooperData | cobra | 45/96 | 46.9% | 6/66 | 9.1% | 0/6 (0%) | 0/6 (0%) | Eval blocked by runner.sh language mismatch (Python runner on Go base image). Fix in PR #10. |
| cobra_task:2231 | | CooperData | cobra | 10/45 | 22.2% | 3/33 | 9.1% | 0/3 (0%) | 0/3 (0%) | Same runner.sh fix needed. PR #33. |
| cobra_task:2063 | 3 | CooperData | cobra | 8/96 | 8.3% | 1/66 | 1.5% | 0/3 (0%) | 0/3 (0%) | Same runner.sh fix needed. PR #11. |
| cobra_task:2238 | 3 | CooperData | cobra | 1/129 | 0.8% | 0/183 | 0.0% | 0/3 (0%) | 0/3 (0%) | Near-zero coop pass — candidate for removal or oracle review. PR #34 fixes runner.sh. |
| flask_task:5526 | 6 | CooperData | flask | 38/57 | 66.7% | 0/42 | 0.0% | 1/3 (33%) | 0/3 (0%) | Large solo→coop drop — coordination failure mode worth investigating. |
| flask_task:5632 | | CooperData | flask | 27/95 | 28.4% | 11/66 | 16.7% | 2/6 (33%) | 2/6 (33%) | — |
| flask_task:5917 | 6 | CooperData | flask | 19/94 | 20.2% | 9/66 | 13.6% | 0/6 (0%) | 1/6 (17%) | 35B picks up where 9B doesn't. |
| flask_task:5626 | | CooperData | flask | 17/113 | 15.0% | 12/84 | 14.3% | 0/6 (0%) | 1/6 (17%) | 35B picks up where 9B doesn't. |
| flask_task:5630 | | CooperData | flask | 3/110 | 2.7% | 8/84 | 9.5% | 1/6 (17%) | 1/6 (17%) | Coop > Solo (rare). |
| click_task:3235 | 6 | CooperData | click | | | | | — | — | Branch not yet pushed to CooperData. |
| click_task:3245 | 6 | CooperData | click | | | | | — | — | Branch not yet pushed to CooperData. |
| click_task:3299 | 6 | CooperData | click | | | | | — | — | Branched but not yet in our 23-task subset. |
| cobra_task:2241 | 1 | CooperData | cobra | | | | | 0/1 (0%) | 0/1 (0%) | Same runner.sh fix needed. PR #17. |
| flask_task:5797 | 3 | CooperData | flask | | | | | 1/3 (33%) | 1/3 (33%) | — |
| jinja_task:1537 | 3 | CooperData | jinja | | | | | 0/3 (0%) | 0/3 (0%) | — |
| jinja_task:1665 | 3 | CooperData | jinja | | | | | — | — | Branch not yet pushed to CooperData. |
| jinja_task:1702 | 6 | CooperData | jinja | | | | | 0/6 (0%) | 0/6 (0%) | — |
| astroid_task:2944 | 6 | CooperData | astroid | | | | | 1/6 (17%) | 2/6 (33%) | 35B more reliable here. |
| astroid_task:3033 | 3 | CooperData | astroid | | | | | — | — | Branch not yet pushed to CooperData. |
| avro_task:566 | | CooperData | avro | | | | | — | — | Branch not yet pushed to CooperData. |
| avro_task:574 | | CooperData | avro | | | | | 0/1 (0%) | 0/1 (0%) | — |
| cantools_task:775 | 3 | CooperData | cantools | | | | | 0/3 (0%) | 0/3 (0%) | — |
| deepdiff_task:588 | 6 | CooperData | deepdiff | | | | | — | — | Branch not yet pushed to CooperData. |
| fzf_task:4714 | | CooperData | fzf | | | | | — | — | Branch not yet pushed to CooperData. |
| gorm_task:7723 | 6 | CooperData | gorm | | | | | — | — | Branch not yet pushed to CooperData. |
| gorm_task:7728 | 3 | CooperData | gorm | | | | | — | — | Branch not yet pushed to CooperData. |
| itertools_task:1076 | 1 | CooperData | itertools | | | | | — | — | Branch not yet pushed to CooperData. |
| mysql_task:1732 | 6 | CooperData | mysql | | | | | — | — | Branch not yet pushed to CooperData. |
| mysql_task:1764 | 3 | CooperData | mysql | | | | | — | — | Branch not yet pushed to CooperData. |
| oauthlib_task:938 | 6 | CooperData | oauthlib | | | | | — | — | Branched but not yet in our 23-task subset. |
| oauthlib_task:942 | 6 | CooperData | oauthlib | | | | | 3/6 (50%) | 2/6 (33%) | Best-performing task on both models. 35B regresses slightly here. |
| pygments_task:3078 | 6 | CooperData | pygments | | | | | 0/6 (0%) | 1/6 (17%) | 35B picks up first pass where 9B doesn't. |
| pygments_task:3106 | 6 | CooperData | pygments | | | | | — | — | Branched but not yet in our 23-task subset. |
| roaring_task:522 | 3 | CooperData | roaring | | | | | 0/3 (0%) | 0/3 (0%) | Eval blocked by runner.sh language mismatch (Go base image). Fix in PR #24. |
| sqlfluff_task:7792 | 3 | CooperData | sqlfluff | | | | | — | — | Branch not yet pushed to CooperData. |
| sqlfluff_task:7793 | 6 | CooperData | sqlfluff | | | | | — | — | Branched but not yet in our 23-task subset. |
| sqlglot_task:7585 | 6 | CooperData | sqlglot | | | | | 0/6 (0%) | 0/6 (0%) | — |
| starlette_task:3166 | 3 | CooperData | starlette | | | | | 0/3 (0%) | 0/3 (0%) | — |
| starlette_task:3189 | 3 | CooperData | starlette | | | | | 0/3 (0%) | 0/3 (0%) | — |
| trio_task:3415 | 3 | CooperData | trio | | | | | 0/3 (0%) | 0/3 (0%) | — |

### Caveats

- **`cobra_task:*` and `roaring_task:522`** got `0/N` on both models because their `runner.sh` was templated with Python tooling (`conda activate testbed; pytest`) on Go-only base images, breaking eval before any test could run. PRs #10, #11, #17, #24, #33, #34 fix this. Numbers will likely improve materially after the fix lands and images are rebuilt.
- **`flask_task:5526`** dropped 33% → 0% from 9B to 35B-SFT, but the sample is tiny (n=3 pairs), so this is within noise.
- The 35B-SFT model used here is `CodeConflict/cooperator-qwen35-35b-a3b-sft`, served via Modal (`vllm_modal_sft.py`).

### Provenance

- **9B trajectories**: `gs://cooperbench-rollout-soe-gemini-llm-agents/qwen35-9b-coop-pak.tar.gz` (450 MB, 2026-05-07)
- **35B-SFT trajectories**: `gs://cooperbench-rollout-soe-gemini-llm-agents/qwen35b-a3b-sft-95pair-pak.tar.gz` (770 MB, 2026-05-08)
