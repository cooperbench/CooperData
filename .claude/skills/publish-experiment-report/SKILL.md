---
name: publish-experiment-report
description: Snapshot the team's Google Sheet experiment registry into the CooperData repo's report/ folder as a self-contained interactive HTML page (sortable, filterable, pass-rate heatmap, diff vs prior snapshot) and open a PR. Optionally appends new eval results (pass@k, etc.) from a CooperTrain run to the appropriate tab. Trigger phrases — "publish a report", "snapshot the sheet", "update the experiment registry", "add my results to the team sheet via PR", "make a report PR".
---

# publish-experiment-report

Automates the team-wide pattern: convert the live Google Sheet experiment
registry into versioned CSV + interactive HTML under `cooperbench/CooperData:report/`,
optionally splicing in new eval results from a recent CooperTrain run, and
opening a PR.

## When to use this skill

The user wants results, dataset metadata, or training-run metadata published
into the team's shared registry — but instead of (or in addition to) editing
the Google Sheet, they want it captured in git.

## Inputs

Ask the user for any not provided:

1. **Sheet** — defaults to the team registry: `1D18voT5Yxr4BxR4qowNmS91qR4q_4F7VmRUTCNJlVwk`.
2. **What to add** — one or more of:
   - **New eval rows** for the Eval Results tab (model, run name, eval set, mode, pass@k, trajectory tarball URL).
   - **New training-run rows** for the Training Runs tab.
   - **New dataset rows** for the Data Registry tab.
   - **Per-task pass@k** updates for the Task Inventory tab.
3. **Snapshot date** — defaults to today (UTC).

If the user just says "snapshot it", produce a faithful mirror of the sheet
without computed additions; still use today's date for the folder name.

## Workflow

Spawn an Explore subagent if the repo state is unfamiliar; otherwise do
the work inline. Steps:

### 1. Read the live sheet

Use `mcp__claude_ai_Google_Drive__read_file_content` with the sheet's file ID.
The result is a markdown rendering of all four tabs: Data Registry, Training
Runs, Eval Results, Task Inventory. Parse it into one section per tab.

If the Drive tool isn't loaded, surface its absence to the user — they may
need to authenticate first.

### 2. Compute any new pass@k rows from CooperTrain logs

If the user wants to splice in eval results that aren't in the sheet yet,
locate them on hao-dev:

```
~/CooperTrain/logs/<prefix>-run{1..K}/coop/<repo>/<task>/<pair>/eval.json
```

Aggregate per-pair pass@k using HumanEval semantics (pair scored if **any**
of the first k runs passed). The reusable script
`~/pass_at_k_anypass.py` already does this if it's been used in this project
before — fall back to inline Python if not.

When per-task numbers are needed (Task Inventory column), group results by
`(repo, task_id)` and report `passing_pairs/total_pairs (pct%)`.

### 3. Make the snapshot files

Put files in `report/` of `~/CooperData` (already cloned at this path on
hao-dev). Layout per snapshot:

```
report/
  YYYY-MM-DD-team-experiments.html        # self-contained interactive page, all 4 tabs
  YYYY-MM-DD-team-experiments/
    data_registry.csv
    training_runs.csv
    eval_results.csv
    task_inventory.csv
```

**Use `report/2026-05-08-team-experiments.html` as the precedent — copy it
verbatim and edit, do not rewrite from scratch.** The page is one HTML file
with embedded CSS, vanilla JS, and the per-tab data as JSON arrays inside
`const DATA = { … }`. No external dependencies, no build step.

Required interactive features (already implemented in the precedent — preserve them):
- **Tabs** for the 4 sheets (Data Registry / Training Runs / Eval Results / Task Inventory).
- **Sortable columns** — click a header to sort; second click reverses; respects column type
  (`pct`, `numeric`, string).
- **Per-tab filter input** — substring match across all cells, with a row count and Reset button.
- **Pass-rate heatmap** — cells in columns marked `pct: true` get a red→yellow→green background
  based on the parsed value (`X%`, `X/Y`, or float in `[0,1]`). Em-dash `—` and blanks stay neutral.
- **Diff-vs-prior summary** — a short paragraph at the top of the `<div class="narrative">`
  block stating what's new compared to the previous snapshot. For the very first snapshot the
  precedent says "First snapshot — no prior to diff against." For later snapshots, list:
  added rows (by primary key — Data ID / Run ID / Eval ID / Task ID), changed cells
  (old → new), and any new columns.

Preserve em-dashes (`—`) for not-applicable cells; never substitute blanks. Strings inside the
JSON arrays must escape `"`, `\`, and newlines as JS string literals require.

For the Task Inventory tab, when the latest snapshot adds a new model's
`Coop% @5`, **add a column** rather than overwriting the existing one. Naming:
`Coop% @5 ({model_id})`, e.g. `Coop% @5 (Qwen3.5-9B)`. Add it to both the
`columns` array (with `pct: true`) and as a new entry in every `rows` row —
use `"—"` for tasks where the value is unknown.

Always also write the four CSVs (machine-readable source of truth). The HTML
embeds the same data, but reviewers and downstream tools diff the CSVs.

### 3a. Sanity-check the HTML before committing

Run a quick parse check so a stray comma or unclosed string doesn't ship:

```bash
node -e '
const fs = require("fs");
const html = fs.readFileSync(process.argv[1], "utf8");
const m = html.match(/const DATA = (\{[\s\S]*?\n\};)/);
const D = (new Function("return " + m[1].replace(/;\s*$/, "")))();
for (const [k, t] of Object.entries(D)) {
  const bad = t.rows.filter(r => r.length !== t.columns.length);
  console.log(k, "rows:", t.rows.length, "cols:", t.columns.length, bad.length ? "MISMATCH" : "ok");
}
' report/YYYY-MM-DD-team-experiments.html
```

Every tab must report `ok`. If anything mismatches, fix the row before committing.

### 4. Branch + commit + PR on CooperData

Branch name: `report/team-experiments-YYYY-MM-DD` (or `-vN` if today's
date already has a snapshot branch).

Commit message format:

```
Add report/ snapshot YYYY-MM-DD: <summary>

<bullet list of what changed vs prior snapshot — new rows, new columns,
recomputed metrics — keep to ≤6 bullets>

Trajectories (if any added):
  gs://cooperbench-rollout-soe-gemini-llm-agents/<tarball>.tar.gz
```

Open the PR with `gh pr create --repo cooperbench/CooperData`. Body should
include:
- A summary table comparing the new metrics to whatever was the prior baseline.
- Provenance: link to the trajectory tarballs in GCS.
- A note that the `github-actions[bot]` comment will carry the Cloudflare Pages
  preview URL once CI finishes (no need to paste it yourself).
- Test plan checklist for reviewers (open the bot's preview URL, click through tabs,
  spot-check pass rates against the live sheet, sanity-check the diff-vs-prior summary).

## Behavior to preserve

- **Don't fabricate numbers.** If you don't have data for a task or row,
  write `—`. Saying "I forgot" with a blank is worse than honest absence.
- **Don't overwrite columns** that other team members own. If the sheet's
  current `Coop% @5` column has values from a different model, add a new
  column rather than replacing.
- **Pair-level pass@k semantics** for Task Inventory: a pair is scored if any
  of the first k runs passed. `Y` = number of pairs in the task.
- **Trial-level metrics elsewhere**: the existing `Coop Pass`/`Coop %` columns
  in Task Inventory use trial-level (X = passing trials, Y = total trials).
  Match the existing convention per column; don't mix.

## Common follow-ups

After the PR is open the user often wants to:
- Update the live Google Sheet to match the PR. Note: the Drive MCP tool can
  read but not write Sheets. Offer a paste-ready table.
- Tarball + upload trajectories to `gs://cooperbench-rollout-...` if not
  already done. Reuse the `tar czf - … | gcloud storage cp - gs://…` pattern.

## Anti-patterns

- Don't put the `.html` file inside the dated subfolder — keep it at
  `report/YYYY-MM-DD-team-experiments.html` so it's discoverable from the
  GitHub directory listing and openable as a sibling of the CSVs.
- Don't reformat existing rows when copying the sheet over; preserve the
  team's spelling, capitalization, and formatting (em-dash `—`, "8xH100, 5h", etc.).
- Don't pull in external JS/CSS (CDNs, frameworks). The HTML must be
  self-contained so it works from `file://`, raw.githack, or a downloaded copy.
  No build step.
- Don't regenerate `.md` reports — they were replaced by `.html`. If you find
  a stale `.md` for a date that already has an `.html`, delete the `.md`.
- Don't push the report to `main` directly. Always go through a PR — even
  small updates benefit from a second pair of eyes on numbers.

## Viewing the report

GitHub renders `.html` as source, not as a page. The repo deploys `report/` to
Cloudflare Pages on every PR via `.github/workflows/deploy-report.yml`, so:

- **Latest snapshot, always**: https://cooperdata-reports.pages.dev/<latest-slug>
  (production, follows `main`).
- **Per-PR preview**: a `github-actions[bot]` comment is posted on every PR that
  touches `report/` with the branch URL, e.g.
  `https://<branch-slug>.cooperdata-reports.pages.dev/YYYY-MM-DD-team-experiments`.
  The comment is updated on every push, so reviewers always see the latest.
- **Local fallback**: `open report/YYYY-MM-DD-team-experiments.html` if Pages is down.

The Pages URL is currently public (no Cloudflare Access policy). Don't put anything
in the report you wouldn't want findable — owner names, eval pass rates, and GCS
paths are already in there and are considered acceptable to expose.

When opening a PR with the snapshot, you don't need to paste the URL yourself —
the bot will. Just verify the bot's comment appears with a working URL after CI
turns green.
