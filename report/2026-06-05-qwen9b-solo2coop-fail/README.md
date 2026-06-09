# qwen9b-solo2coop-FAILURES (2026-06-05, v2 — decompose + rewrite)

Synthetic 2-agent **coop** trajectories generated from **FAILED** Qwen3.5-9B **solo** runs (did NOT pass both feature tests; one snapshotted failure per pair) via the
`coopertrain.solo_to_coop` pipeline (CooperTrain).

## Source
- Model `Qwen/Qwen3.5-9B`, 32K vLLM on Modal H100; agent `mini_swe_agent`, step_limit=100.
- CooperBench 99-task manifest (dottxt_1655 + 6 heavy sandbox-wedging tasks excluded).
- Synthesis LLM `gemini/gemini-2.5-flash`, temperature 0.3.

## Stats (v2 — own-patch decompose + thinking rewrite)

| metric | value |
|---|---:|
| coop trajectories | 832 |
| both_passed | False (all) |
| turns (timeline entries) | 211,221 |
| repos covered | 38 |
| own-patch decomposed | 190 |
| LLM-rewritten | 832 |
| a==b==0 dropped | 17 |
| defer-mode (subsumed feature) | 188 |
| moves a / b / shared / exploration | 15232 / 13851 / 29630 / 10337 |
| filler dropped / thinking rephrased | 836 / 11802 |

## Negative / attempt data
Every trajectory has `both_passed=False` — these are **failed coop attempts**,
useful for RL, contrastive training, or studying failure modes, **not** gold
demonstrations. Coordination is **failure-aware** (no false claims of success).
Decompose rate is low (190/832) because failed runs often have
empty or malformed patches that can't be split — those fall back to label-based
per-agent routing.
- **Canonical coop format**: each pair ships `agent{fid}_traj.json` (litellm
  chat trajectory) + per-feature patch + `conversation.json` + `result.json`,
  matching a live `cooperbench run --setting coop`.

## Pipeline filters
- `a==b==0` AND decomposition fails → dropped (no coop signal)
- `a==0 XOR b==0` → subsumed-feature agent emits explicit **deferral** exchange
- filler dropped; noisy thinking rephrased

## Data
HF: **https://huggingface.co/datasets/cwz19/cooper-solo2coop_fail** — `index.csv` (viewer) +
raw `coop/` tree (canonical per-pair `agent{fid}_traj.json` + patches +
conversation + result).
