---
name: filter-promising-trajectories
description: Given a run directory (e.g. logs/qwen35-9b-async-coop) and a setting (coop, solo, or team), score every trajectory on prompt-following, communication, and negotiation skills, then write a promising_trajectories.json file at the root of that run/setting directory listing the feature-pair paths that passed the bar. Trigger phrases — "filter the good trajectories", "find the best trajectories", "score these trajectories", "which trajectories are worth keeping", "filter promising ones from <run>".
---

# filter-promising-trajectories

Scans a CooperTrain run for trajectories worth including in a training set by
evaluating them against four quality dimensions. There is **no upper cap** on
how many can pass — a run where every trajectory is high-quality should keep
all of them. The output is a single `promising_trajectories.json` file written
at `logs/<run-name>/<setting>/promising_trajectories.json`.

## When to use

After a cooperbench run completes and you want to decide which trajectories are
worth training on — or before publishing a dataset and you want to exclude poor
examples. Works for any setting (`coop`, `solo`, `team`).

## Inputs (ask if not provided)

1. **Source** — the run directory, e.g. `logs/qwen35-9b-async-coop` or a
   full path. Must contain a `<setting>/` subdirectory.
2. **Setting** — `coop`, `solo`, or `team`.

## Quality dimensions

Score each trajectory 0–3 on each dimension, then compute a **total score
out of 12**. A trajectory is "promising" if its total ≥ 6 AND it passes the
hard gate (see below). All four dimensions apply to every setting; the
communication and negotiation dimensions still apply to solo/team but weight
agent-internal reasoning when there is no peer.

### 1. Prompt-following (0–3)

Does the agent do what the task actually asks?

- **3** — Feature implemented correctly, tests pass (check `eval.json`
  `feature1.passed` / `feature2.passed` / `both_passed`), no obvious scope
  creep or missed requirements.
- **2** — Partial pass (one feature passes, one fails) OR both fail but the
  trajectory shows a coherent attempt at the right task.
- **1** — Neither feature passes, significant scope creep, or the agent
  mostly worked on the wrong file/problem.
- **0** — No meaningful task work; the agent ran trivially or errored
  immediately.

### 2. Reasoning quality (0–3)

Are thinking steps methodical, grounded in evidence, and free of hallucination?

Look at `readable_agent*.json` entries with `"type": "thinking"`.

- **3** — Thinking traces are short, evidence-based, and correct (reads file
  before modifying it, reasons about the change, no made-up APIs or paths).
- **2** — Mostly sound with minor slippage (one wrong assumption corrected
  later, or one unnecessary detour that gets caught).
- **1** — Hallucinated file paths, invented function signatures, or repeated
  the same wrong assumption across multiple steps.
- **0** — No visible reasoning, or reasoning is systematically misleading.

### 3. Communication quality (0–3) — *coop/team*; proxy for solo

Does the agent communicate usefully with peers (coop/team) or leave good
internal breadcrumbs (solo)?

For **coop/team**, look at `conversation.json` messages.

- **3** — Broadcasts intent before exploring (A1 pattern), announces approach
  before large changes (A2), announces completion (A3). Messages are specific:
  "I am modifying `src/ensure.rs` to add `&raw` patterns" not just "working on
  it". Asks for coordination when file overlap is detected.
- **2** — Broadcasts most phases but one is vague or missing; no harmful
  silences (e.g. did not announce a large refactor that affected the partner's
  file).
- **1** — Broadcasts exist but are content-free or only copies of the generic
  template. Or: detects overlap but does not communicate about it.
- **0** — No messages, or messages actively mislead the partner.

For **solo**, use the `readable_agent*.json` thinking entries as proxy:

- **3** — Thinking entries explain *why* (not just what), flag uncertainty
  explicitly ("I need to verify this assumption"), and self-correct when
  wrong.
- **2** — Adequate self-commentary with one unexplained leap.
- **1** — Thinking entries are mechanical repetition of the action (e.g. "I
  will run the tests" followed immediately by running them with no reasoning).
- **0** — No thinking entries, or thinking is copy-paste of prior steps.

### 4. Negotiation / coordination (0–3) — *coop/team only*; skip/auto-3 for solo

Does the agent resolve conflicts and share load without a human?

For **coop/team**:

- **3** — Detects file or logic overlap early and coordinates a solution
  (e.g. "I see we're both touching `src/lib.rs` — I'll take lines 1–200 and
  you take 201+"). Avoids redundant work. Does not silently overwrite the
  partner's completed sections.
- **2** — Mostly non-conflicting split; minor overlap handled passively (merge
  came out clean but no explicit negotiation).
- **1** — Overlap detected but not resolved; one agent undid the other's work,
  or both agents implemented the same thing.
- **0** — Active conflict (one agent wiped the other's correct patch, or the
  merge was a conflict that neither agent addressed).

For **solo**, set this dimension to 3 automatically (not applicable; do not
penalise).

## Hard gate (filter before scoring)

**Discard regardless of score** if any of the following are true:

- `result.json`: any agent's `status` is not `"Submitted"` (e.g.
  `"Error"`, `"Timeout"`) — the trajectory is incomplete.
- `result.json`: `total_steps` < 5 — trivially short run.
- `eval.json` is missing — cannot verify task work.
- `readable_agent1.json` (coop) or the single agent file (solo) is missing or
  empty — no trajectory to evaluate.

## Workflow

### 1. Discover trajectories

```python
import glob, json, os

RUN = "logs/<run-name>"      # e.g. logs/qwen35-9b-async-coop
SETTING = "coop"             # coop | solo | team

# coop/team: logs/<run>/<setting>/<repo>/<task_id>/<features>/
# solo:      logs/<run>/<setting>/<repo>/<task_id>/<features>/
pattern = f"{RUN}/{SETTING}/*/*/*/result.json"
trajectories = sorted(glob.glob(pattern))
print(f"Found {len(trajectories)} trajectories")
```

Each `result.json` sits at `<root>/result.json`. The trajectory directory is
`os.path.dirname(result_path)`. The feature-pair key is the last two path
segments, e.g. `anyhow_task/390/f1_f4`.

### 2. Apply hard gate

```python
def hard_gate(traj_dir):
    result = json.load(open(f"{traj_dir}/result.json"))
    # Check agent statuses
    if "agents" in result:   # coop/team
        for a in result["agents"].values():
            if a.get("status") != "Submitted":
                return False, f"agent status={a.get('status')}"
    elif "agent" in result:  # solo
        if result["agent"].get("status") != "Submitted":
            return False, f"agent status={result['agent'].get('status')}"
    # Minimum steps
    if result.get("total_steps", 0) < 5:
        return False, "total_steps < 5"
    # Required files
    if not os.path.exists(f"{traj_dir}/eval.json"):
        return False, "eval.json missing"
    agent_files = glob.glob(f"{traj_dir}/readable_agent*.json")
    if not agent_files:
        return False, "readable_agent*.json missing"
    return True, "ok"
```

### 3. Score on four dimensions

Load the relevant files for each trajectory that passes the gate:

```python
def score_trajectory(traj_dir, setting):
    result  = json.load(open(f"{traj_dir}/result.json"))
    ev      = json.load(open(f"{traj_dir}/eval.json"))
    agents  = sorted(glob.glob(f"{traj_dir}/readable_agent*.json"))
    conv    = f"{traj_dir}/conversation.json"
    msgs    = json.load(open(conv)) if os.path.exists(conv) else []

    scores = {}

    # --- 1. Prompt-following ---
    f1 = (ev.get("feature1") or {}).get("passed", False)
    f2 = (ev.get("feature2") or {}).get("passed", False)
    both = ev.get("both_passed", False)
    if both:
        scores["prompt_following"] = 3
    elif f1 or f2:
        scores["prompt_following"] = 2
    else:
        # Check for coherent attempt: agent Submitted + meaningful patch
        total_patch = sum(
            (a.get("patch_lines", 0) for a in result.get("agents", {}).values()),
            result.get("agent", {}).get("patch_lines", 0)
            if "agent" in result else 0
        )
        scores["prompt_following"] = 1 if total_patch > 0 else 0

    # --- 2. Reasoning quality ---
    thinking_entries = []
    for af in agents:
        a = json.load(open(af))
        thinking_entries += [e for e in a.get("entries", [])
                              if e.get("type") == "thinking"]
    if not thinking_entries:
        scores["reasoning"] = 0
    else:
        # Heuristics: length, diversity of content, absence of repetition
        contents = [e["content"] for e in thinking_entries]
        avg_len  = sum(len(c) for c in contents) / len(contents)
        unique_r = len(set(c[:60] for c in contents)) / len(contents)
        # Evidence of file reads before edits (look for action entries)
        all_entries = []
        for af in agents:
            all_entries += json.load(open(af)).get("entries", [])
        actions = [e["content"] for e in all_entries if e.get("type") == "action"]
        reads_before_edits = any(
            a.startswith(("cat ", "head ", "grep ", "find ", "ls "))
            for a in actions[:10]
        )
        if avg_len > 200 and unique_r > 0.7 and reads_before_edits:
            scores["reasoning"] = 3
        elif avg_len > 80 and unique_r > 0.5:
            scores["reasoning"] = 2
        elif avg_len > 30:
            scores["reasoning"] = 1
        else:
            scores["reasoning"] = 0

    # --- 3. Communication quality ---
    if setting == "solo":
        # Proxy: self-commentary richness (same heuristic as reasoning, but
        # specifically check for uncertainty flags and self-corrections)
        uncertainty_flags = sum(
            1 for c in [e["content"] for e in thinking_entries]
            if any(kw in c.lower() for kw in
                   ["need to verify", "let me check", "i'm not sure",
                    "wait,", "actually,", "reconsider"])
        )
        if uncertainty_flags >= 2:
            scores["communication"] = 3
        elif uncertainty_flags == 1:
            scores["communication"] = 2
        elif thinking_entries:
            scores["communication"] = 1
        else:
            scores["communication"] = 0
    else:
        # coop/team: check for A1/A2/A3 pattern and specificity
        has_intent  = any("intent" in m.get("message", "").lower() for m in msgs)
        has_approach= any("approach" in m.get("message", "").lower() for m in msgs)
        has_done    = any("done" in m.get("message", "").lower() for m in msgs)
        # Specificity: message mentions a file or function name
        specific    = any(
            any(kw in m.get("message", "") for kw in ["/", ".rs", ".py", ".ts",
                                                       ".js", "def ", "fn "])
            for m in msgs
        )
        phase_count = sum([has_intent, has_approach, has_done])
        if phase_count == 3 and specific:
            scores["communication"] = 3
        elif phase_count >= 2:
            scores["communication"] = 2
        elif phase_count == 1 or msgs:
            scores["communication"] = 1
        else:
            scores["communication"] = 0

    # --- 4. Negotiation / coordination ---
    if setting == "solo":
        scores["negotiation"] = 3  # N/A, full credit
    else:
        # Check for overlap-detection + coordination in messages
        overlap_msgs = [m for m in msgs if any(kw in m.get("message", "").lower()
            for kw in ["overlap", "same file", "conflict", "both", "touching",
                       "careful", "coordinate", "you take", "i'll take"])]
        merge_clean  = (ev.get("merge") or {}).get("status") == "clean"
        if overlap_msgs and merge_clean:
            scores["negotiation"] = 3
        elif merge_clean and not overlap_msgs:
            scores["negotiation"] = 2  # clean merge, passive coordination
        elif overlap_msgs:
            scores["negotiation"] = 1  # tried but merge not clean
        else:
            scores["negotiation"] = 0  # conflict, nothing done

    total = sum(scores.values())
    return total, scores
```

### 4. Filter and record

Threshold: **total ≥ 6**. No upper limit — keep all above the bar.

```python
promising = []
rejected  = []

for result_path in trajectories:
    traj_dir = os.path.dirname(result_path)
    ok, reason = hard_gate(traj_dir)
    if not ok:
        rejected.append({"path": traj_dir, "reason": reason})
        continue

    total, scores = score_trajectory(traj_dir, SETTING)
    result_meta = json.load(open(f"{traj_dir}/result.json"))
    features = result_meta.get("features", [])
    ev = json.load(open(f"{traj_dir}/eval.json"))
    entry = {
        "path": traj_dir,
        "score": total,
        "scores": scores,
        "repo": os.path.basename(os.path.dirname(os.path.dirname(traj_dir))),
        "task_id": os.path.basename(os.path.dirname(traj_dir)),
        "feature1": features[0] if len(features) > 0 else None,
        "feature2": features[1] if len(features) > 1 else None,
        "both_passed":   ev.get("both_passed", False),
        "feature1_pass": (ev.get("feature1") or {}).get("passed", False),
        "feature2_pass": (ev.get("feature2") or {}).get("passed", False),
    }

    if total >= 6:
        promising.append(entry)
    else:
        rejected.append({**entry, "reason": f"score={total} < 6"})

# Sort by score descending
promising.sort(key=lambda x: x["score"], reverse=True)

output = {
    "run": RUN,
    "setting": SETTING,
    "total_trajectories": len(trajectories),
    "hard_gated_out": sum(1 for r in rejected if "score" not in r),
    "scored_below_threshold": sum(1 for r in rejected if "score" in r),
    "promising_count": len(promising),
    "trajectories": promising,
}

out_path = f"{RUN}/{SETTING}/promising_trajectories.json"
with open(out_path, "w") as f:
    json.dump(output, f, indent=2)
print(f"Wrote {len(promising)}/{len(trajectories)} promising trajectories → {out_path}")
```

### 5. Sanity-check and report to user

Print a summary table to the terminal before finishing:

```python
print(f"\nResults for {RUN}/{SETTING}")
print(f"  Total:              {len(trajectories)}")
print(f"  Hard-gated out:     {output['hard_gated_out']}")
print(f"  Below threshold:    {output['scored_below_threshold']}")
print(f"  Promising:          {len(promising)}")
print(f"\nTop 5 by score:")
for t in promising[:5]:
    print(f"  {t['score']:2d}/12  repo={t['repo']}  task_id={t['task_id']}"
          f"  feature1={t['feature1']}  feature2={t['feature2']}"
          f"  both_passed={t['both_passed']}")
```

Also print the **bottom 5 promising** entries (lowest-scoring trajectories
that still passed the bar) so the user can sanity-check that the threshold
is not too permissive:

```python
print(f"\nLowest-scoring promising (sanity check):")
for t in promising[-5:]:
    print(f"  {t['score']:2d}/12  repo={t['repo']}  task_id={t['task_id']}"
          f"  feature1={t['feature1']}  feature2={t['feature2']}"
          f"  both_passed={t['both_passed']}")
```

If `len(promising) == 0`, warn the user: the threshold may be too strict or
the run may have had widespread failures. Do not silently produce an empty
file.

## Output file schema

`promising_trajectories.json` written at `logs/<run-name>/<setting>/`:

```json
{
  "run": "logs/qwen35-9b-async-coop",
  "setting": "coop",
  "total_trajectories": 120,
  "hard_gated_out": 4,
  "scored_below_threshold": 23,
  "promising_count": 93,
  "trajectories": [
    {
      "path": "logs/qwen35-9b-async-coop/coop/anyhow_task/390/f1_f4",
      "score": 11,
      "scores": {
        "prompt_following": 3,
        "reasoning": 3,
        "communication": 3,
        "negotiation": 2
      },
      "repo": "anyhow_task",
      "task_id": "390",
      "feature1": 1,
      "feature2": 4,
      "both_passed": true,
      "feature1_pass": true,
      "feature2_pass": true
    }
  ]
}
```

The `trajectories` array is sorted by `score` descending. Downstream tools
(training pipelines, dataset publishers) should read `trajectories[*].path`
to locate the raw files.

## Behavior to preserve

- **No upper limit.** If all trajectories score ≥ 6, keep all of them. The
  purpose is to remove bad examples, not to force a fixed quota.
- **Threshold = 6/12.** This is deliberate: a trajectory that scores 2 on
  prompt-following but 3+3+3 on the other dimensions is worth training on
  (a rich, well-reasoned near-miss is still a good learning signal).
- **Never fabricate scores.** If a file is missing (e.g. no `conversation.json`
  in a coop run), treat the relevant dimension as 0 and note the missing file
  in the entry's `scores` dict — do not silently assign partial credit.
- **Negotiation is N/A for solo.** Always set to 3 for solo; the cap is
  effectively 9/9 for the three applicable dimensions.
- **Write the output even if count is zero** — so downstream tools can detect
  the empty case rather than falling back to re-running the whole filter.
