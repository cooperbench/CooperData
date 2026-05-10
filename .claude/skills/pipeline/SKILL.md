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
