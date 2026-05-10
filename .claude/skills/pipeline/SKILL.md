---
name: pipeline
description: Load PIPELINE.md as context for any work on the CooperData task-generation pipeline. Use when the user asks about pipeline stages, versions (v1.0/v1.1/v1.2/v1.3), generated tasks under dataset/, the seed/expand/decompose/combine flow, or open-PR failure classes.
---

# CooperData pipeline context

Read `PIPELINE.md` at the repo root in full before answering or making changes related to the task-generation pipeline. It is the source of truth for:

- Stage definitions (1 collect → 2 filter → 3 seed → 4 generate → 4.5 refine → 5 combine → 6 validate)
- The design contract: `feature.md` is canonical; `feature.patch` must pass `tests.patch`; `tests.patch` must fail against a no-op stub
- Versioned design log (v1.0 deployed, v1.1 proposed, v1.2 shipped, v1.3 sketch) including Pros/Cons/Goals
- Open-PR failure classes and which stage check should have caught each
- Prompt redesigns under §5 and implementation order under §6

When working in this repo:

- Treat `PIPELINE.md` as load-bearing — proposed changes to stages, prompts, or validators should be reflected there in the same change
- Use the version structure (Pros / Cons sourced from open PRs / Root cause / Goals) when authoring a new version
- Cross-reference open PRs by number when discussing failure classes — that's the convention the doc uses

## Practical operating notes

These are operational lessons from running the pipeline; they aren't in PIPELINE.md.

**Invoking the pipeline is two commands, not one.** `convert_swesmith base --repo <slug>` (Stage 0; builds the cooperbench-`<repo>`:base image) must run before `python -m cooperdata.generation.pipeline --repo <slug> ...` (Stages 1-5). Forgetting Stage 0 means the pipeline can't find the per-task image.

**`SWESMITH_PATH` must point at the SWE-smith checkout** (typically set in `.env`). Without it the registry lookup silently returns None and the pipeline log shows `swesmith=(none)`.

**`--max-tasks N` counts new validations *including cached* ones.** If K tasks already exist on disk, the seed stage validates them instantly (cached) and they each count toward N. To mine M genuinely new tasks, pass `--max-tasks (K+M)`.

**Stage 5 re-verifies every task with ≥2 features in `dataset_unverified/<repo>/`,** not just newly-added ones. The post-v1.3 full-suite check can demote a previously-promoted task. If you want previously-promoted tasks left untouched, move them aside (`mv dataset_unverified/<repo>/task<N> dataset_unverified/<repo>.preserved/`) before re-running.

**Failure-class triage (Stage 5 `failure_reason`, post-v1.3 commit `2f08b43`):**

| `failure_reason` | What it means | Strong-model retry helps? |
|---|---|---|
| `combined_collection_error` | tests didn't import (pytest=2 / cargo=101 / go=2) | no — fix the import |
| `combined_test_failure` | tests ran and failed | maybe |
| `combined_regressed_parametrization` | combined dropped half a paired test (typing/typing\_extensions etc.) | maybe |
| `combined_breaks_base_suite` | combined regressed a previously-passing test outside any feature's expected\_tests | usually a non-default mode that should default-OFF |
| `some_feature_invalid` | an individual feature.patch is broken | no — fix the feature |
| `agent_exception` | transient (network, model 404, etc.) | maybe |
| `<reason>_after_strong_retry` | both attempts failed; the prefix tells you which class triggered the retry | done |

**Validate `--strong-model` against the Gemini ListModels API before relying on it.** The default is `gemini/gemini-3-pro-preview`; the bare `gemini-3-pro` name 404s on v1alpha. A wrong model name burns ~$0.50–1 per retried task on an immediate 404.

**Monitor filter discipline** (when watching the pipeline log via `tail -F | grep`):
- Anchor stage-marker filters with `^=== [0-9]` not just `===`. pytest output starts with long `=========================` lines and floods unanchored filters.
- Helper-script step markers in agent containers were renamed `=== Step N: ...` → `[validate-feature] step N: ...` / `[validate-refine] step N: ...` in commit `2f08b43`. Filter on the new prefix.
- Per-step agent traces (`Step N (calls=X, cost=$Y)`, `CMD:`, `OUTPUT:`) flood at LLM-call rate. Filter to stage transitions, controller decisions, and `Saved feature` / `task verification` lines for the actual milestones.

**Don't pass `/pipeline` as a `ScheduleWakeup` prompt.** The slash command only resolves on branches that have `.claude/skills/pipeline/` (i.e. `pipeline-v1.3-rust-fixes` and descendants). If the user switches branches mid-conversation, scheduled wakeups fire `/pipeline ...` and produce "Unknown command: /pipeline" spam in the chat. Use `Monitor` for event-driven check-ins; ditch self-scheduled status pings.

**`promote_tasks.py` requires a clean working tree** because it does `git checkout main` internally. If the tree is dirty, `git stash -u` first; the task PR is cut off main on a new branch (`task/<repo>-<id>`), so unstash after switching back to your working branch.

**Cost / wall rough numbers** (gemini-3-flash-preview default, concurrency 8):
- Stage 0 (one-time per repo): ~3-10 min if pulling x86_64 image under Rosetta, free.
- Stages 1-2: ~2 min, free.
- Stage 3 seed: ~10-30 sec per new task.
- Stage 4 generate: ~25-50 min wall for 2 tasks; ~$1.50 per task.
- Stage 5 combine: ~5-10 min per task; ~$0.30 per task on flash, ~$1 per task on strong-model retry.
- End-to-end: ~$2 per fully-mined task; ~60 min wall for 2 tasks on Rosetta-emulated x86_64.
