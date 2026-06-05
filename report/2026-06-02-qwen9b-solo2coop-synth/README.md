# qwen9b-solo2coop-synth (2026-06-02, v2 — decompose + rewrite)

Synthetic 2-agent **coop** trajectories generated from **successful** Qwen3.5-9B
**solo** runs via the `coopertrain.solo_to_coop` pipeline (CooperTrain).

## Source
- Model `Qwen/Qwen3.5-9B`, 32K vLLM on Modal H100; agent `mini_swe_agent`, step_limit=100.
- CooperBench 99-task manifest (dottxt_1655 + 6 heavy sandbox-wedging tasks excluded).
- Synthesis LLM `gemini/gemini-2.5-flash`, temperature 0.3.

## Stats (v2 — own-patch decompose + thinking rewrite over 140 passers)

| metric | value |
|---|---:|
| coop trajectories | 131 |
| turns (timeline entries) | 27,420 |
| repos covered | 21 |
| own-patch decomposed | 123 |
| LLM-rewritten | 131 |
| a==b==0 dropped | 6 |
| defer-mode (subsumed feature) | 34 |
| moves a / b / shared / exploration | 1231 / 1007 / 3938 / 1224 |
| filler dropped / thinking rephrased | 174 / 2062 |

## What changed vs v1 (118 trajectories)
- **Own-patch decomposition** splits the agent's *own* solo patch into two
  per-feature patches (not dataset gold patches) — rescues most former
  `a==b==0` drops (16 → 6) into clean per-feature edits.
- **Thinking rewrite** rewrites each agent's reasoning + non-edit actions for
  single-feature coherence.
- **Canonical coop format**: each pair now ships `agent{fid}_traj.json` (litellm
  chat trajectory) + per-feature patch + `conversation.json` + `result.json`,
  matching a live `cooperbench run --setting coop`.

## Pipeline filters
- `a==b==0` AND decomposition fails → dropped (no coop signal)
- `a==0 XOR b==0` → subsumed-feature agent emits explicit **deferral** exchange
- filler dropped; noisy thinking rephrased

## Data
HF: **https://huggingface.co/datasets/cwz19/cooper-solo2coop_succ** — `index.csv` (viewer) +
raw `coop/` tree (canonical per-pair `agent{fid}_traj.json` + patches +
conversation + result).
