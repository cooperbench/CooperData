# Reports — team experiment registry snapshots

This directory holds versioned snapshots of the team's shared experiment registry
(originally a Google Sheet: Data Registry / Training Runs / Eval Results /
Task Inventory).

Why mirror it in git
- Diffable history of who-ran-what and how the eval landscape moves over time.
- Anyone can browse on GitHub without Sheets access; CI / scripts can ingest the CSVs.
- Failure modes / outcomes are recorded next to the dataset they're commenting on
  rather than orphaned in a chat thread.

## Layout

Each snapshot is one dated folder + a top-level interactive HTML page:

```
report/
  YYYY-MM-DD-team-experiments.html        # self-contained interactive page, all 4 tabs
  YYYY-MM-DD-team-experiments/
    data_registry.csv
    training_runs.csv
    eval_results.csv
    task_inventory.csv
```

The `.html` is the canonical narrative / what-changed view: sortable tables,
per-tab filter, pass-rate heatmap, and a "diff vs prior snapshot" note at the
top. It's a single self-contained file (embedded CSS + vanilla JS, no
external deps, no build step). The CSVs are the machine-readable source of
truth — keep schema stable across snapshots so they can be diff'd / loaded by
tooling.

### Viewing

GitHub renders `.html` as source, not as a page. The repo auto-deploys
`report/` to Cloudflare Pages on every PR via
`.github/workflows/deploy-report.yml`:

- **Latest snapshot (main)**: https://cooperdata-reports.pages.dev/<latest-slug>
- **Per-PR preview**: a `github-actions[bot]` comment appears on every PR that
  touches `report/` with a branch URL like
  `https://<branch-slug>.cooperdata-reports.pages.dev/<latest-slug>`.
- **Local fallback**: `open report/YYYY-MM-DD-team-experiments.html` if Pages is down.

The Pages URL is currently public (no Cloudflare Access policy). Don't put
anything in the report you wouldn't want findable.

## Adding a new snapshot

1. Branch off `main`, e.g. `report/team-experiments-YYYY-MM-DD`.
2. Copy the latest snapshot dir to `YYYY-MM-DD-team-experiments/` and update
   the four CSVs from the live sheet.
3. Copy the latest `.html` to `YYYY-MM-DD-team-experiments.html` and update:
   the snapshot date in the header, the `DATA = { … }` arrays from the CSVs,
   and the diff-vs-prior paragraph in the `<div class="narrative">` block.
4. Open a PR. The `Deploy report to Cloudflare Pages` workflow runs and posts
   a comment with the preview URL — reviewer clicks, sanity-checks, merge is fast.

## Schema notes

- **Data ID convention**: `{method}-{owner-initials}-v{N}`
- **Run ID**: `{model}-{data-id}-{method}-{date}`
- **Eval ID**: `{run-id}__{evalset}__{mode}__{run#}`
- Use `—` (em dash) for not-applicable; never leave blank.

See the "Sheet definitions & conventions" disclosure in the latest `*.html` for
the live filling rules.
