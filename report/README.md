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

Each snapshot is one dated folder + a top-level Markdown summary:

```
report/
  YYYY-MM-DD-team-experiments.md          # human-readable, all 4 tabs as tables
  YYYY-MM-DD-team-experiments/
    data_registry.csv
    training_runs.csv
    eval_results.csv
    task_inventory.csv
```

The `.md` is the canonical narrative / what-changed view. The CSVs are the
machine-readable source of truth — keep schema stable across snapshots so
they can be diff'd / loaded by tooling.

## Adding a new snapshot

1. Branch off `main`, e.g. `report/team-experiments-YYYY-MM-DD`.
2. Copy the latest snapshot dir to `YYYY-MM-DD-team-experiments/` and update
   the four CSVs from the live sheet.
3. Re-write `YYYY-MM-DD-team-experiments.md` from the CSVs (or hand-edit).
4. Open a PR. Reviewer just sanity-checks; merge is fast.

## Schema notes

- **Data ID convention**: `{method}-{owner-initials}-v{N}`
- **Run ID**: `{model}-{data-id}-{method}-{date}`
- **Eval ID**: `{run-id}__{evalset}__{mode}__{run#}`
- Use `—` (em dash) for not-applicable; never leave blank.

See the section header in the latest `*.md` for the live filling rules.
