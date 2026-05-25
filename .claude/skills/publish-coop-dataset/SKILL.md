---
name: publish-coop-dataset
description: Record a generated CooperData coop dataset as a self-contained interactive HTML report + CSVs under report/, marked with full provenance (Data ID, generation method, HF link / storage path, owner, date) and aggregate stats (trajectories, turns, agent breakdown, patch attribution, grade), then open a PR against cooperbench/CooperData. Trigger phrases — "publish the dataset", "record this coop dataset", "make a dataset report", "mark it with the HF link", "publish a report for <dataset>".
---

# publish-coop-dataset

Records a coop dataset produced in **this** repo (e.g. the SWE-chat conversion
under `data/<run>/coop/`) into a versioned, self-contained report so the run is
**reproducible and provenance-marked** even though the generated `data/` tree is
gitignored. This is CooperData-only — it does **not** touch any team Google
Sheet, training registry, or other repo.

## When to use

After converting/generating a coop dataset (e.g. via
`cooperdata.cooperation.ingest.convert_swechat`) you want it recorded: a Data
Registry row + stats, with the HF link or storage path, opened as a PR.

## Inputs (ask if not provided)

1. **Dataset** — the run dir under `data/` (e.g. `data/swechat`).
2. **Data ID** — `{dataset}-{owner-initials}-v{N}`, e.g. `swechat-coop-ak-v1`.
3. **Owner**, **date** (default today UTC).
4. **HF link** — `org/dataset` if the data was pushed to HuggingFace. If not
   pushed, the storage path is the CooperData PR + the regenerate command
   (data/ is gitignored, so this is the durable pointer). **Never invent an HF
   link** — if it isn't pushed, say so and record the regenerate command.

## Workflow

### 1. Aggregate stats from the run logs

```python
import json, glob
from collections import Counter
runs = steps = msgs = 0
agents, attrib, grade = Counter(), Counter(), Counter()
for f in glob.glob("data/<run>/coop/*/*/f1_f2/result.json"):
    r = json.load(open(f)); sw = r["swechat"]; runs += 1
    steps += r["total_steps"]; msgs += sw["n_human_messages"] + sw["n_assistant_messages"]
    agents[sw["agent"]] += 1; attrib[sw["patch_attribution"]] += 1; grade[sw["correct"]] += 1
```

Report `runs`, `steps` (= # turns), the agent / `patch_attribution` / grade
distributions, and the graded pass-rate.

### 2. Build the report

Layout (HTML is a *sibling* of its CSV folder so it's openable from the GitHub
listing):

```
report/
  YYYY-MM-DD-<dataset>-coop.html        # self-contained interactive page
  YYYY-MM-DD-<dataset>-coop/
    data_registry.csv                   # the dataset row (provenance source of truth)
    agent_breakdown.csv
    patch_attribution.csv
    grade.csv
```

**Copy the most recent `report/*-coop.html` as the precedent — reuse its
embedded CSS + vanilla-JS render engine verbatim, only swap the `const DATA`
object and the title/meta/narrative.** No external CDNs, no build step; it must
open from `file://`. The render engine supports per-tab `columns`/`rows`,
sortable headers, a substring filter, and a red→yellow→green heatmap on columns
flagged `pct: true`.

Tabs to include (coop dataset, *not* a team training registry):
- **Data Registry** — one row: `data_id, model, generation_method, owner,
  source_tasks, n_trajectories, n_turns, filtered, filter_description,
  storage_path, date, notes`. `storage_path` carries the **HF link** when
  pushed, else `github.com/cooperbench/CooperData#<PR> (data/ gitignored;
  regenerate via <cmd>)`.
- **Agent Breakdown**, **Patch Attribution**, **Grade** — the distributions
  from step 1 (`pct: true` on the share column so the heatmap renders).

Always write the CSVs too (machine-readable source of truth; reviewers diff them).

### 3. Sanity-check before committing

```bash
node -e '
const fs=require("fs");const html=fs.readFileSync(process.argv[1],"utf8");
const m=html.match(/const DATA = (\{[\s\S]*?\n\});/);const D=(new Function("return "+m[1]))();
for(const [k,t] of Object.entries(D)){const bad=t.rows.filter(r=>r.length!==t.columns.length);
console.log(k,t.rows.length+"x"+t.columns.length,bad.length?"MISMATCH":"ok");}' report/YYYY-MM-DD-<dataset>-coop.html
```

Every tab must print `ok`.

### 4. Branch + commit + PR

- Branch: `report/<dataset>-coop-YYYY-MM-DD`.
- Commit: `Add report/ for <data-id>: <N> coop trajectories from <source>`.
- `gh pr create --repo cooperbench/CooperData`. PR body: the stats table, the
  provenance line (HF link or regenerate command), and a test-plan checklist
  (open the `.html`, click tabs, spot-check the numbers vs the run logs).

## Behavior to preserve

- **Don't fabricate numbers or links.** No HF push → record the regenerate
  command, not a fake `org/dataset` link.
- **`data/` stays gitignored.** The report is the durable record; never commit
  the multi-GB run tree.
- **Self-contained HTML.** No CDNs/frameworks; works from `file://`.
- **CooperData / coop datasets only.** Do not mirror other repos' training or
  eval registries into this report.
