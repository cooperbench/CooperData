---
name: publish-coop-dataset
description: Record a generated CooperData dataset (cooperbench live run, swechat-style conversion, or any side-by-side comparison of settings) as a self-contained interactive HTML report + CSVs under report/, marked with full provenance (Data ID, generation method, HF link / storage path, owner, date) and aggregate stats (trajectories, turns, agent breakdown, patch attribution, grade), then open a PR against cooperbench/CooperData. Trigger phrases — "publish the dataset", "record this coop dataset", "make a dataset report", "mark it with the HF link", "publish a report for <dataset>".
---

# publish-coop-dataset

Records a CooperData-generated dataset into a versioned, self-contained report
so the run is **reproducible and provenance-marked** even though the heavy
generated tree (`data/` or `logs/`) is gitignored. Works for:

- **swechat-style conversions** (e.g. `cooperdata.cooperation.ingest.convert_swechat`
  → `data/<run>/coop/.../result.json` with a `swechat` block).
- **cooperbench live runs** (`cooperbench run --setting {coop,solo,team}` →
  `logs/<run-name>/<setting>/.../{result.json,eval.json}`).
- **side-by-side comparisons** (e.g. coop vs solo on the same dataset and
  model) — produce one report covering both runs.

This is CooperData-only. It does **not** touch any team Google Sheet, training
registry, or other repo.

## When to use

After a CooperData dataset has been generated and you want it recorded: a Data
Registry row + stats with the HF link or storage path, opened as a PR.

## Inputs (ask if not provided)

1. **Source** — the run directory under `data/` (swechat-style) or
   `logs/<name>/<setting>/` (cooperbench live).
2. **Setting(s)** — `coop` / `solo` / `team`, or multiple if comparing.
3. **Data ID** — `{dataset}-{owner-initials}-v{N}`, e.g. `swechat-coop-ak-v1`
   or `qwen-coop-claude-code-ak-v1`.
4. **Owner**, **date** (default today UTC).
5. **HF target** — `org/dataset` if the data is being pushed to HuggingFace.
   If not pushed yet, the storage path is the CooperData PR + the regenerate
   command (`data/` and `logs/` are gitignored, so this is the durable
   pointer). **Never invent an HF link** — if it isn't pushed, say so and
   record the regenerate command instead.

## Workflow

### 1. Aggregate stats from the run

Two common shapes — branch on which one you have:

**(a) cooperbench live run** — `logs/<name>/<setting>/<repo>/<task>/<features>/{result.json,eval.json}`:

```python
import json, glob
from collections import Counter
results = sorted(glob.glob(f"logs/{NAME}/{SETTING}/*/*/*/result.json"))
evals   = sorted(glob.glob(f"logs/{NAME}/{SETTING}/*/*/*/eval.json"))

agent_fw, status = Counter(), Counter()
total_steps = patch_lines = 0
repos = set()
for p in results:
    d = json.loads(open(p).read())
    agent_fw[d.get("agent_framework", "?")] += 1
    total_steps += d.get("total_steps", 0)
    repos.add(d.get("repo", "?"))
    # solo: d["agent"] is one agent; coop: d["agents"] is a dict
    for a in [d.get("agent")] + list((d.get("agents") or {}).values()):
        if not a: continue
        patch_lines += a.get("patch_lines", 0)
        status[a.get("status", "?")] += 1

both_pass = f1_pass = f2_pass = 0
merge_status, apply_combo = Counter(), Counter()
for fn in evals:
    d = json.loads(open(fn).read())
    both_pass += int(bool(d.get("both_passed")))
    f1_pass   += int(bool((d.get("feature1") or {}).get("passed")))
    f2_pass   += int(bool((d.get("feature2") or {}).get("passed")))
    if d.get("merge"):
        merge_status[d["merge"].get("status", "?")] += 1
    if d.get("apply_status"):
        apply_combo[f'{d["apply_status"].get("agent1","?")}/{d["apply_status"].get("agent2","?")}'] += 1
```

Report `n_pairs`, `n_evals`, `total_steps`, `repos`, the agent / merge / apply
distributions, **`both_pass`**, **per-feature pass = `f1_pass + f2_pass` / `2*n_evals`**.

**(b) swechat-style conversion** — `data/<run>/coop/<repo>/<task>/f1_f2/result.json`
with embedded `swechat` block (`agent`, `patch_attribution`, `correct`,
`n_human_messages`, `n_assistant_messages`):

```python
runs = steps = msgs = 0
agents, attrib, grade = Counter(), Counter(), Counter()
for f in glob.glob("data/<run>/coop/*/*/f1_f2/result.json"):
    r = json.load(open(f)); sw = r["swechat"]; runs += 1
    steps += r["total_steps"]; msgs += sw["n_human_messages"] + sw["n_assistant_messages"]
    agents[sw["agent"]] += 1
    attrib[sw["patch_attribution"]] += 1
    grade[sw["correct"]] += 1
```

If comparing two runs (e.g. coop vs solo), aggregate each separately and
compute the **cooperation deficit**: solo% − coop% on per-feature pass and
both-pass, both absolute (pp) and relative (% of solo).

### 2. Build the report

Layout (HTML is a *sibling* of its CSV folder so it's openable from the GitHub
listing):

```
report/
  YYYY-MM-DD-<dataset>.html         # self-contained interactive page
  YYYY-MM-DD-<dataset>/
    data_registry.csv               # one row per setting (provenance source of truth)
    agent_breakdown.csv             # agent framework distribution
    grade.csv                       # both/exactly_one/neither for each setting
    patch_attribution.csv           # coop only — derived from apply_status
    merge_outcomes.csv              # coop only — merge.status distribution
    per_repo.csv                    # per-repo pass rate, both settings if comparing
```

**Look at the most recent `report/*.html` as the precedent — copy its CSS and
the hand-crafted `<div class="bar-row">` HTML pattern.** No JS render engine,
no CDNs, no build step; opens from `file://`. The bar-row pattern:

```html
<div class="bar-row">
  <div class="bar-label">label<span class="bd">subtext</span></div>
  <div class="bar-track"><div class="bar-fill" style="width:42.0%;background:#10b981"></div></div>
  <div class="bar-val">42 <span class="bp">42.0%</span></div>
</div>
```

Sections to include:
- **Stats cards** (top) — headline numbers: n_evals, per-feature pass%, both-pass%, and
  (if comparing) the relative deficit.
- **Cooperation deficit box** (only when comparing settings) — the absolute
  pp and relative % gap, in a styled highlight box.
- **Grade** — both/exactly_one/neither bars, side-by-side per setting if
  comparing.
- **Per-repo pass rate** — table with one row per repo, showing both settings
  if comparing, plus the Δ.
- **Coop merge outcomes** — only when a coop run is included.
- **Coop patch attribution** — only when a coop run is included.
- **Dataset registry** — `<table class="reg">` with `data_id`, `model`,
  `generation`, `coverage`, `storage_path`, `caveats`. `storage_path` carries
  the **HF link** when pushed, else `github.com/cooperbench/CooperData (this
  PR) · regenerate via <cmd>`.

Always write the CSVs too — machine-readable source of truth; reviewers diff
them; tools downstream can read them without parsing HTML.

### 3. Sanity-check before committing

```bash
# bars sum to ~100% per section, CSV rows match HTML cards
python3 -c '
import csv, glob
for p in sorted(glob.glob("report/<dataset>/*.csv")):
    rows = list(csv.reader(open(p)))
    print(f"{p}: {len(rows)-1} data rows, columns={rows[0]}")
'
```

Open the HTML in a browser (or `open report/<dataset>.html` on macOS), click
through sections, spot-check that numbers match the CSVs and the run logs.

### 4. Push to HuggingFace (every published dataset gets the same shape)

Every CooperData experiment shipped to HuggingFace has the same three
top-level artifacts at the dataset root, regardless of what the experiment
was about:

1. **`README.md`** — provenance and sizing, with YAML front-matter so the
   Dataset Viewer auto-loads `index.csv`.
2. **`index.csv`** — one row per logical unit of the experiment (one row
   per trajectory, one row per task pair, one row per generated sample,
   whatever the experiment's atom is). This is what the Dataset Viewer
   shows at the top of the page; it's the entry point for filtering /
   sampling.
3. **The raw run tree** — the original per-unit subdirectories with all
   artifacts (sessions, trajectories, patches, eval outputs, …) under their
   natural layout. The CSV's pointer columns reference paths inside this
   tree.

**One experiment unit = one HF dataset.** If you ran two distinct setups
on the same task corpus (e.g. coordinated vs uncoordinated, agent A vs
agent B), they're separate datasets with separate `README` + `index.csv`,
because their per-row schemas differ. Don't merge them; cross-reference
them in their READMEs instead.

#### Designing the `index.csv` schema (keep it minimal)

`index.csv` is the **filter / sample / scan** layer, not a flattened dump
of every per-row JSON. Keep it to the few fields downstream users would
actually filter or stratify on, **and a pointer to the raw row dir for
everything else**. Anything not directly used for filtering belongs in
the per-row metadata files (`result.json`, `eval.json`, etc.) already
in the raw tree — don't duplicate it into columns.

A reasonable minimum, in plain English:

- **An identifier** — whatever uniquely names the row (e.g. `repo`,
  `task_id`, plus any sub-key like `features` or `trajectory_id`).
- **Provenance** — the few fields you'd actually condition training on:
  `setting`, `agent_framework`, `model`. Skip timestamps unless they
  matter for filtering.
- **One outcome signal** — `passed` (or `both_passed` / `correct` / a
  graded score). Boolean + maybe a single grade is enough.
- **Tokens** — one count per row (sum of input + output across all
  agents in that row's unit). Load-bearing for mid-training sizing.
- **One pointer** — `log_dir` (or equivalent) so the consumer can open
  the rich metadata when they need more than the CSV gives them.
- **One `metadata` column** — a JSON blob carrying every other per-row
  field (per-agent statuses, per-feature test counts, exit codes,
  merge/apply info, timestamps, errors, etc.). Keeps the CSV slim and
  scannable while preserving the full per-row signal inline so
  consumers can `json.loads(row["metadata"])` without following the
  pointer.

That's ~8-10 narrow columns + 1 wide metadata column. Resist the urge to
flatten per-agent breakdowns, per-feature exit codes, every timestamp,
etc. into their own columns — pack them into `metadata` instead.

#### Token counts (load-bearing for mid-training)

Always include per-row token counts and surface the aggregate in the
README. This is the signal people use to decide whether a dataset is
large enough to mid-train on. Include input + output tokens summed
across all agents in that row's unit; if you have per-message tokens,
keep them too but expose the sum.

#### `README.md` structure

YAML front-matter with at least:

```yaml
---
configs:
- config_name: default
  data_files:
  - split: train
    path: index.csv
tags: [cooperbench, cooperdata, <experiment-specific tags>]
size_categories: [n<1K | n<10K | ...]
---
```

Body sections:

1. **What this is** — one paragraph describing the experiment.
2. **At-a-glance table** — model, agent, source dataset, n rows, **total
   tokens** (~Bn for sizing), pass-rate stats.
3. **How it was generated** — the exact command(s), including any model
   deploy command. Reproducible verbatim.
4. **File layout** — `index.csv` (viewer) + the raw tree; explain the
   pointer columns.
5. **Schema highlights for mid-training** — which columns to filter or
   stratify on.
6. **Caveats** — known eval-pipeline issues, mid-experiment fixes, any
   reason a downstream user might mistrust a column.
7. **Citation** — bibtex stanza with the HF URL.

#### Push (per dataset)

```python
from huggingface_hub import create_repo, upload_folder, upload_file
create_repo("<org>/<dataset>", repo_type="dataset", exist_ok=True)
# 1. raw tree
upload_folder(folder_path="logs/<run-name>",   # or data/<run>
              repo_id="<org>/<dataset>", repo_type="dataset")
# 2. viewer + provenance (separate small uploads so they overwrite cleanly)
upload_file(path_or_fileobj="index.csv", path_in_repo="index.csv",
            repo_id="<org>/<dataset>", repo_type="dataset")
upload_file(path_or_fileobj="README.md", path_in_repo="README.md",
            repo_id="<org>/<dataset>", repo_type="dataset")
```

Requires `huggingface-cli login` or `HF_TOKEN` in env. If auth is missing,
**stop and ask the user** — do not invent an org/dataset name.

After pushing, update `data_registry.csv`'s `storage_path` (and the HTML
table) with the HF URLs.

### 5. Branch + commit + PR

- Branch: `report/<dataset>-YYYY-MM-DD` (drop the `-coop` suffix; the report
  may cover any setting).
- Commit: `Add report/ for <data-id>: <one-line stats summary>`.
- `gh pr create --repo cooperbench/CooperData`. PR body: the stats table, the
  provenance line (HF link or regenerate command), and a test-plan checklist
  (open the `.html`, click sections, spot-check numbers against the logs).

If updating an existing report PR in place (e.g. partial → final), **amend
the existing commit + force-push**; don't add a "v2" commit on top.

## Behavior to preserve

- **Don't fabricate numbers or links.** No HF push → record the regenerate
  command, not a fake `org/dataset` link.
- **Heavy generated trees stay gitignored.** `data/` and `logs/` are not in
  the repo; the report is the durable record.
- **Self-contained HTML.** No CDNs/frameworks; works from `file://`. Hand-
  crafted bars, not a templated render engine.
- **CooperData / dataset reports only.** Do not mirror other repos' training
  or eval registries into this report.
- **When comparing settings, always compute the cooperation deficit** (or its
  setting-vs-setting equivalent) explicitly — that's the load-bearing signal
  the report should make legible.
