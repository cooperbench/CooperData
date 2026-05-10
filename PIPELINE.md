# CooperData generation pipeline

Versioned design log. Ship a version → generate tasks → review PRs →
flagged failures become the cons of `v_N` and the goals of `v_{N+1}`.

## Design principles

1. **Test rigor.** `tests.patch` must fail against a no-op stub of `feature.patch`.
2. **Spec-test equivalence.** A coding agent given only `feature.md` must re-derive a *correct* implementation that passes `tests.patch`. No correct solution to `feature.md` should fail any test; no incorrect solution should pass every test.
3. **Easy features are fine** as long as the pair still conflicts. We optimise for spec/test pinning, not feature difficulty.

```
              ┌──────────────────────┐
              │      feature.md      │   ◄── single source of truth
              └──────┬───────────────┘
                     │
     ┌───────────────┴────────────────┐
     ▼                                ▼
  feature.patch ──── must pass ─── tests.patch
     ▲                                ▲
     │                                │
  any agent's        AND      must FAIL against any
  correct re-                  incorrect attempt
  derivation                   (incl. no-op stub)
  must pass
```

| Broken direction | Symptom | Example from open PRs |
|---|---|---|
| Tests too loose | stub passes tests | PR #13 f2: `var _ Completion = "abc"` |
| Spec too loose | re-derivation fails tests | tests pin a function name feature.md never names |
| Tests too tight | re-derivation fails tests for wrong reason | tests assert exact error string when feature.md only requires "raises" |

---

## v1.0 — current pipeline (deployed 2026-04-26)

```
                                ┌────────────────────────────────────────────────────────────────┐
                                │ ENV: GITHUB_TOKEN, *_API_KEY, BASELINE_*; SWE-smith base image  │
                                │ run dir: logs/pipeline_runs/<repo_name>/                       │
                                └────────────────────────────────────────────────────────────────┘

╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
║ STAGE 1 collect    GitHub PRs → SWE-bench instances (gold patch + tests + problem statement)       ║
║                    out: prs.jsonl, <repo>-insts.jsonl                                              ║
╠════════════════════════════════════════════════════════════════════════════════════════════════════╣
║ STAGE 2 filter     keep iff: ≥5 test lines, ≤500 patch lines, ≤10 patch files                      ║
║                    out: candidates.jsonl                                                           ║
╠════════════════════════════════════════════════════════════════════════════════════════════════════╣
║ STAGE 3 seed       per PR → dataset/.../taskN/feature1/{feature,tests}.patch + feature.md (LLM)    ║
║                    docker build per-task image; validate noop fails / oracle passes                ║
║                    fail → rmtree; stop after max_tasks                                             ║
╠════════════════════════════════════════════════════════════════════════════════════════════════════╣
║ STAGE 4 generate   controller (litellm tool-calling) per task in parallel                          ║
║                                                                                                    ║
║       ┌──────────────────────────────────────────────────────────────────────────┐                 ║
║       │ LOOP: expand(hints?) | decompose(fid) | assess_quality() | stop()        │                 ║
║       └────────────────┬───────────────────────────┬──────────────────┬─────────┘                  ║
║                        ▼                           ▼                  ▼                           ║
║          ┌────────────────────────┐  ┌────────────────────────┐  ┌─────────────────────────┐      ║
║          │ EXPAND                 │  │ DECOMPOSE              │  │ ASSESS_QUALITY          │      ║
║          │  MSA in container      │  │  plan (LLM) →          │  │  LLM rates pairs:       │      ║
║          │  iter validate_feature │  │  per-sub MSA in cntr   │  │  rich | trivial         │      ║
║          │  → extract patches     │  │  → extract patches     │  │  verdict logged but     │      ║
║          │  → external verify.py  │  │  → external verify.py  │  │  NOT acted on (PR #5)   │      ║
║          │     (oracle/noop +     │  │                        │  │                         │      ║
║          │      git-merge --no-ff │  │                        │  │                         │      ║
║          │      vs every prior)   │  │                        │  │                         │      ║
║          │  → write feature.md    │  │                        │  │                         │      ║
║          └─────────┬──────────────┘  └──────────┬─────────────┘  └─────────────────────────┘      ║
║                    └─────────────┬──────────────┘                                                  ║
║                                  ▼                                                                 ║
║              update entanglement; loop until guards trip or stop()                                 ║
║              PRUNE: <2 features → drop | any clean pair → drop                                     ║
╠════════════════════════════════════════════════════════════════════════════════════════════════════╣
║ STAGE 5 combine    MSA writes combined.patch resolving all conflicts → external verify             ║
║                    on fail: retry once with --strong-model at 3× cost                              ║
╠════════════════════════════════════════════════════════════════════════════════════════════════════╣
║ STAGE 6 validate   pass@N solo + coop trials (informational, not a gate)                           ║
╚════════════════════════════════════════════════════════════════════════════════════════════════════╝
                                          │
                                          ▼
                            scripts/promote_tasks.py → PRs
```

### Pros
- All-pairs-conflict gate works (PRs #1, #3, #6 ship rich conflict matrices).
- In-container `validate_feature.sh` + external `verify.py` keeps agent self-reports honest.
- Strong-model retry rescues most combined.patch failures.
- `assess_quality` already produces useful "trivial" verdicts — pipeline just ignores them.

### Cons (sourced from open PRs)

| Class | PRs | Slipped through because |
|---|---|---|
| Test compiles, doesn't exercise feature | #13 (f2,f3), #5 (f1) | identifier-only / signature-only assertions pass oracle |
| Test passes against default config | #6 (f2,f4) | non-default knob round-trips identically; tautological assertions |
| Feature N ⊂ feature M | #5 (f3⊂f1), #2 (f1⊂f2), #4 (f1..3 ⊂ f4) | combined.patch byte-equal to one feature; never checked |
| `assess_quality` flagged "trivial", shipped anyway | #5 | controller logs verdict but doesn't prune on it |
| Scratchpad / unrelated files in feature.patch | #6 (.txt files; typing→type_check rename) | no hygiene check |
| Destructive tests.patch (strips license / existing tests) | #12 (f3) | whole-file replacement passes ≥5-lines check |
| Wrapper-shim test functions | #12 (f2) | shim is a real-named function — *workaround for the next row* |
| **Grader misses modifications to existing tests** | #12 (f2 shim, f4 table extension) | `expected_tests` extractor picks only NEW test functions; additions to existing tests / new table entries get dropped → agents invent renamed shims to satisfy it |
| No tests added | #8 | empty tests.patch + rename-only feature → oracle passes |
| Missing branch / nil / negative case | #11 (f4), #10 (f2) | not deterministically catchable |

### Root cause

Pipeline enforces only half the contract:

- ✅ tests fail without feature
- ✅ pairs conflict
- ❌ tests fail against a stub of the feature
- ❌ agent given only feature.md re-derives a passing patch
- ❌ features mutually distinct

Plus: controller has no `test_rigor` signal in `TaskState`, and every agent-facing prompt says only "include thorough tests".

### Prompt issues

| Prompt | Issue |
|---|---|
| `expand._build_generation_prompt` | "Include thorough tests" — no forbidden patterns, no required coverage, no discrimination |
| `decompose._build_subfeature_prompt` | Same + no requirement that sub-feature tests *distinguish* this from siblings |
| `decompose._PLAN_SYSTEM_PROMPT` | No "testable_distinction" field per sub-feature |
| `controller._SYSTEM_PROMPT_TEMPLATE` | Optimises for conflict richness only; no test-rigor signal |
| `controller._QUALITY_SYSTEM` | Rates pair coordination, not per-feature test rigor |
| `combined._build_prompt` | Doesn't reject `combined.patch == featureK.patch` |
| `onboard.FEATURE_MD_SYSTEM_PROMPT` | Free-form prose; no structured contract for downstream checks |

---

## v1.1 — proposed

### Goals

| # | Goal | Closes | Mechanism |
|---|---|---|---|
| 1 | Tests pin feature.md | tautological / signature-only tests | 4.5 refine: id-cov + branch-cov + **discrimination probe** + critic + refinement MSA |
| 2 | feature.md pins behaviour | under-spec / over-pinned tests | 4.5g **re-derivation probe** |
| 3 | Features mutually distinct | subset / duplicate features | 5a subset reject + 4-prune on `verdict=="trivial"` |
| 4 | Patch hygiene | scratchpad files, destructive tests, unrelated renames | 3a + 4b linters |
| 5 | Structured spec | gives every other check something to check | rewritten feature.md format |
| 6 | Grader recognises modified tests | wrapper-shim workarounds, missed table additions | extractor includes any test fn touched by tests.patch (added OR modified lines, incl. new table entries) — see §5.9 |

### Diagram (NEW boxes shown with **bold borders**)

```
   STAGE 1 collect ─── STAGE 2 filter ─── STAGE 3 seed
                                                 │
                          ┏━━━━━━━━━━━━━━━━━━━━━━┻━━━━━━━━━━━━━━━━━━━━━━━━━━┓
                          ┃ 3a hygiene linter (NEW, host)                   ┃
                          ┃   reject if tests.patch deletes existing tests, ┃
                          ┃   strips license, or feature.patch adds non-    ┃
                          ┃   source files / unrelated renames              ┃
                          ┗━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━┛
                                                 ▼
       ╔══════════════════════════════════════════════════════════════════════╗
       ║ STAGE 4 generate (existing) + ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓   ║
       ║                               ┃ NEW prune: assess_quality.       ┃   ║
       ║                               ┃ verdict=="trivial" → drop feat   ┃   ║
       ║                               ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛   ║
       ╚════════════════════════════════════════╦═════════════════════════════╝
                                                ▼ per accepted feature
       ╔══════════════════════════════════════════════════════════════════════╗
       ║ STAGE 4.5 refine (NEW) — enforces spec-test equivalence              ║
       ║                                                                      ║
       ║   ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓   ║
       ║   ┃ 4.5a spec extraction (1 LLM call)                          ┃   ║
       ║   ┃   feature.md + feature.patch → test_spec.json:             ┃   ║
       ║   ┃     new_identifiers, new_branches, config_knobs, claims    ┃   ║
       ║   ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛   ║
       ║                                                                      ║
       ║   ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓   ║
       ║   ┃ 4.5b id-coverage  (host, static)  every new id in tests    ┃   ║
       ║   ┃ 4.5c branch-cov   (Docker)        every new line hit       ┃   ║
       ║   ┃ 4.5d DISCRIMINATION (Docker)      stub feature.patch →     ┃   ║
       ║   ┃                                   any test still passing?  ┃   ║
       ║   ┃                                   would catch PR #13 f2,   ┃   ║
       ║   ┃                                   #5 f1, #6 f2/f4, #8      ┃   ║
       ║   ┃ 4.5e critic LLM   prompt §5.5     per claim: pinned?       ┃   ║
       ║   ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛   ║
       ║                       │                                              ║
       ║                  any gaps?                                           ║
       ║                no │     │ yes                                        ║
       ║                   ▼     ▼                                            ║
       ║              accept   ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓   ║
       ║                       ┃ 4.5f refinement MSA  prompt §5.6       ┃   ║
       ║                       ┃   ADD tests only — no feature.patch    ┃   ║
       ║                       ┃   edits, no test deletions             ┃   ║
       ║                       ┃   re-run 4.5b–e; loop ≤ N (default 2)  ┃   ║
       ║                       ┃   gaps remain → DROP feature           ┃   ║
       ║                       ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛   ║
       ║                                                                      ║
       ║   ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓   ║
       ║   ┃ 4.5g RE-DERIVATION PROBE (Docker, MSA)  prompt §5.9         ┃   ║
       ║   ┃   fresh agent, ONLY feature.md (no feature.patch)           ┃   ║
       ║   ┃   implement → run tests.patch                               ┃   ║
       ║   ┃   pass: spec-test equivalence verified                      ┃   ║
       ║   ┃   fail: diagnosis LLM classifies                            ┃   ║
       ║   ┃     (a) over-pinned tests   → loosen / spec the incidental  ┃   ║
       ║   ┃     (b) under-spec md       → tighten feature.md            ┃   ║
       ║   ┃   v1.1 ships this MEASUREMENT-ONLY (no enforcement yet)     ┃   ║
       ║   ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛   ║
       ║                                                                      ║
       ║   write taskN/featureK/{test_spec,test_rigor}.json                  ║
       ╚════════════════════════════════════════╦═════════════════════════════╝
                                                ▼
       ╔══════════════════════════════════════════════════════════════════════╗
       ║ STAGE 5 combine (existing) + ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓  ║
       ║                              ┃ 5a subset / byte-equality reject  ┃  ║
       ║                              ┃   combined ≡ any featureK?        ┃  ║
       ║                              ┃   featureA ⊂ featureB?            ┃  ║
       ║                              ┃   would catch PR #2, PR #4        ┃  ║
       ║                              ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛  ║
       ╚══════════════════════════════════════════════════════════════════════╝
                                                │
                                                ▼
                        STAGE 6 validate ─── promote_tasks.py
```

### Pros (predicted)

- Closes 7-9 of 11 open-PR failure classes with **deterministic** checks alone (3a + 4-prune + 4.5b + 5a). LLM/Docker checks earn cost only on what static checks miss.
- `test_rigor` becomes a first-class signal the controller can react to.
- 4.5 is idempotent — can retrofit on existing v1.0 tasks before re-running expand.
- 4.5g surfaces the spec-test equivalence dimension we don't currently measure.
- Structured feature.md (§5.8) gives 4.5b/c/e something to parse instead of free prose.

### Cons / risks

- +1 container run/feature for 4.5d (~30% stage-4.5 cost).
- +1 full agent run/feature for 4.5g (~50% on tasks that reach it).
- AST stub (4.5d) is language-aware — start with Python; Go/Rust/JS later.
- Critic (4.5e) qualitative — false-positive rate must be measured.
- 4.5g k=1 is noisy — must distinguish agent error from spec error.
- Stricter gates may reject features v1.0 would ship — throughput drops. Acceptable since "easy but pinned" beats "hard but ambiguous".

### Empirical review plan

1. Run v1.1 on flask + cobra + one Rust repo, `--max-tasks 10`, `--target-features 3`.
2. Open PRs tagged `pipeline:v1.1`. Same reviewer checklist as v1.0.
3. Track: discrimination-probe rejection rate, refinement convergence (iters), 4.5g pass rate, cost per shipped task.
4. New flagged classes → cons of v1.1, goals of v1.2.

---

## v1.2 — shipped (2026-04-27)

What v1.1 §6 promised vs what actually shipped, plus empirical outcomes
from four debug runs and one clean run on `pallets/flask`.

### What shipped

| v1.1 §6 item | Status | Where it lives |
|---|---|---|
| Prompt rewrites (§5.1, 5.2, 5.7, 5.8) | ✅ shipped | `expand.py`, `decompose.py`, `combined.py`, `onboard.py` |
| Deterministic post-checks: `5a` subset reject | ✅ shipped | `validate/subset.py` + wire-in at `combined.py` |
| Deterministic: `§5.9` grader extraction fix | ✅ shipped (different shape) | Replaced regex-only with agent-declared `expected_tests.txt` (`eval/test_parsers.load_expected_tests`); regex still serves as fallback for seed PRs |
| Honor `verdict=="trivial"` prune | ⛔ **dropped, replaced** | Relaxed gate: `any_pair_conflict` instead of `all_pairs_conflict`. The "trivial verdict" path was overengineering; per-pair `True/False` conflict signal is enough. |
| Critic LLM (4.5e) | ✅ shipped | `validate/critic.py` at `temperature=0` |
| Refinement MSA (4.5f) | ✅ shipped | `generate/refine.py` (full MSA, not the cheaper "single-shot LLM" variant) |
| 3a hygiene linter | ❌ deferred | Still on the list — real PRs that delete tests still slip through (e.g. task5797 seed deletes `test_redirect_keep_session`) |
| 4.5b id-coverage / 4.5c branch-cov / 4.5d discrimination probe | ❌ deferred | Critic+refinement covers most of the value; can layer on later |
| 4.5g re-derivation probe | ❌ deferred (measurement-only path) | Surfaced one mismatch in task5797 f2 (spec said "called when entering" but patch only modified `__exit__`) — would have caught it |

Net: the **critic + refinement** half of v1.1 is fully implemented as
described, plus a hardened combine prompt and several plumbing fixes the
spec didn't call out.

### Plumbing fixes shipped on top of the spec

- **Issue-style feature.md prompt.** Original v1.1 spec was structured
  (Behavioural contract / New public surface / Branches). After review, that
  read as ceremony, not signal. v1.2 ships a tight prompt: title +
  free-form prose + `Files to modify` hint. ~1000 chars vs ~3000 in v1.1
  draft. Empirically produces feature.md's that read like real GitHub
  issues.
- **External conflict gate matches in-container gate.** After relaxing
  `validate_feature.sh` to ≥1 conflict, also relaxed
  `expand_task` / `decompose_feature`'s host-side `check_conflicts` to
  match. (Forgotten in the original landing — caused agent to pass
  in-container but fail externally.)
- **`max_tokens=4000`** in `generate_feature_md` (was 1500 — truncated
  feature.md mid-sentence on the new format).
- **`--skip-baseline`** flag in pipeline CLI for stage 6 opt-out.
- **Per-claim refinement metric** — counts originally-flagged claims
  that the re-grade marks pinned, not raw `claims_unpinned` count
  (robust to per-run critic-verdict noise).
- **`--concurrency` default** still at 1 (debug-friendly); production
  runs should pass `--concurrency 4+`.

### Empirical results — single-repo run (pallets/flask, --max-tasks 2)

```
Stage 1 collect:  100 PRs → 40 instances
Stage 2 filter:   4 candidates
Stage 3 seed:     2/4 validated
Stage 4 generate: 2 tasks, 7 features, 8 conflict pairs, $1.00
Stage 5 combine:  2/2 verified, NO subset rejects, $0.99
Total:            ~$2.00, ~60min wall (--concurrency 1)
```

**Per-feature critic findings (5 agent-generated features across both tasks):**

| Feature | Unpinned (raw) | After refinement | Outcome |
|---|---|---|---|
| task5917 f2 (`strict_methods`) | 0/8 | n/a | accepted clean |
| task5917 f3 (`provide_automatic_head`) | 1/5 | 0/5 | refinement landed |
| task5917 f4 (`exclude_methods`) | 0/6 | n/a | accepted clean |
| task5797 f2 (`keep_preserved_contexts`) | 1/6 | 1/6 | refinement failed verify (spec/patch mismatch) |
| task5797 f3 (labeled contexts) | 2/8 | 0/8 | refinement landed |

Both tasks pass every promote-script gate. **PR #14** opened
(`Task: flask_task/task5797`) as the first v1.2-quality submission.

### Known issues from this run (open work for v1.3)

1. **Combined.patch sloppiness.** Combine MSA on task5917 produced a valid
   merged patch BUT introduced cosmetic noise: a duplicate `@setupmethod`
   decorator stacked on top of the existing one, and a pointless `f`-prefix
   on a string with no interpolation. Tests still pass; reviewers will
   notice. Combine prompt should explicitly forbid duplicating existing
   decorators / imports and disallow changes not present in any feature
   patch.
2. **Critic claim-text matching is brittle.** `_count_originally_flagged_closed`
   matches by exact `claim_from_md` text. The critic's verbatim quotes
   sometimes differ slightly across runs even at temperature=0. Result:
   refinement that genuinely closes all gaps may register as e.g. "1/2
   closed" because one quote shifted. Workaround would be fuzzy match or
   stem-normalised comparison.
3. **Spec/patch mismatches** (task5797 f2: spec claims `__enter__` clears
   contexts but patch only modifies `__exit__`). Refinement can't fix this
   — it's a gap *in the spec*, not the tests. The re-derivation probe
   (4.5g) would catch it.
4. **PR-merged voice still creeps in** on titles and some body lines
   (e.g. "now correctly overrides", "the updated behavior"). The voice
   directive in the prompt helps but doesn't fully eliminate drift; the
   model takes cues from the input PR description.
5. **Seed feature1 hygiene.** Real PRs that delete existing tests pass
   through stage 3 unchecked (task5797 f1 deletes
   `test_redirect_keep_session`). The §3a hygiene linter is still
   deferred.
6. **`assess_quality` verdicts unused.** Still informational; never gates
   anything. Per "don't overcomplicate" guidance, fine for now.

---

## v1.3 — sketch (after v1.2 multi-repo review)

Don't lock in until we've run v1.2 across more repos and seen which of
the v1.2 known issues bite hardest. Likely candidates:

- **Combine prompt hardening** — forbid duplicating existing
  decorators/imports, forbid changes not present in any feature patch
  (catches the task5917 sloppiness).
- **Hygiene linter §3a** — pure-Python check at stage 3 that rejects
  seed PRs whose tests.patch deletes existing test functions.
- **Re-derivation probe 4.5g, measurement-only** — full MSA per feature
  given only feature.md, run hidden tests against agent's output,
  classify failures (spec under-specified vs tests over-specified vs
  agent error). One extra agent run per feature (~$0.30) but catches
  the spec/patch mismatch class.
- **Fuzzy claim matching in refinement metric** — credit a "closed"
  claim by stem similarity, not exact verbatim.
- **`--concurrency` default raised** to 4 or 8 so production runs use
  parallelism without remembering the flag.
- **Multi-implementation gold** — keep N≥3 paraphrases of
  feature.patch; tests must pass on all of them. Catches over-pinned
  tests that only work because the gold has a specific incidental.
- **Per-language stub generators** — for 4.5d discrimination probe;
  Go, Rust, JS, TS in addition to Python.

### v1.3 — additional cons surfaced from `dtolnay/anyhow` (first Rust run, 2026-05-09)

Three deterministic Rust-readiness bugs and two LLM-resilience gaps that
v1.2 silently suffered. Fixed in this commit; documenting here so v1.3
doesn't regress them.

| Class | What broke | Where | Fix |
|---|---|---|---|
| Rust test-file classification | `TEST_FILE_REGEX = r"_test\.rs$"` — Go convention copy-pasted into the Rust language module. anyhow's tests live at `tests/test_*.rs`; **none** matched. The agent's tests-only attempts fell through and validate_feature.sh produced misleading errors | `eval/languages/rust.py:5` | `(^|/)tests/.*\.rs$\|(^|/)test_[^/]*\.rs$\|_test\.rs$`, then OR'd with the existing `_COMMON_PATH_REGEX` |
| cargo result parser silently returns 0 | (a) pytest regex `r"(\d+) passed"` matched the **first** "test result: ok. 0 passed; …" line in cargo's per-binary output and exited the parser at `passed=0`; (b) the cargo fallback used `re.search` (first match) instead of `findall` (sum across binaries). When `cargo test <name>` runs the same filter against N test binaries and only one binary contains the test, the parser saw only the empty binary's `0 passed; 0 failed` and reported the feature as failing | `eval/sandbox.py:_parse_results` (was 506-556) | Reorder cargo above pytest; use `re.findall` and sum passed/failed across all `test result:` lines |
| Stage-4 prune deletes accepted features when controller crashes | When the controller raises (e.g. transient `litellm.APIConnectionError`), the result dict has no `features` key. The prune treated `r.get("features", 0)` as 0 < 2 → `shutil.rmtree(task_dir)`, deleting feature1+feature3 that had already been written and verified to disk | `generation/pipeline.py:455` | If `features` is missing, fall back to counting on-disk `featureN/` subdirs |
| LLM call hangs forever | Three separate hangs observed during `dtolnay/anyhow`: (1) refinement agent stuck in HTTP recv to Gemini for 24min before manual kill; (2) combine agent same pattern, 27min idle with one ESTABLISHED TCP and no log output; (3) Connection-Reset-by-Peer that succeeded the retry but lost the work in critic re-grade. Pipeline has no per-LLM-call timeout, only per-task `--timeout` (default 600s) which doesn't bound a single hung request | LiteLLM call sites under `expand.agent`, `decompose.agent`, `combined.py`, `validate/critic.py`, `generate/refine.py` | Pass an explicit `timeout=` kwarg to litellm.completion (~120s/call), wrap critic+refine LLM calls in retry-with-backoff using `tenacity`, and surface the per-call timeout via `--llm-timeout` |
| Critic re-grade error fails open as "no improvement" | When the post-refinement critic LLM call errors (connection reset, timeout), `refine.py` returns `reason=critic_error: ...` and the decompose layer treats it as `not improved` — feature gets rejected even though the refinement may have closed every gap | `generate/refine.py` (the path that sets `failure_reason="critic_error: ..."`) and `generate/decompose.py` (the consumer that REJECTS on this) | On critic error, retry up to 3× with backoff. If the retries all fail, fall back to "accept the refinement and skip the re-grade" rather than rejecting the feature outright — the original critic call already flagged the gaps, and the refinement is verified by `external_verify` independently |

#### Other Rust observations from this run

- **`__scoped_test_cmd` Rust regex misses non-`test_` named functions.**
  `eval/languages/rust.py` looks for `^\+\s*fn\s+(test_|it_)[A-Za-z0-9_]+`. `it_` is JS/Mocha
  not Rust. Idiomatic Rust tests use `#[test]` attribute on the line above, with ANY `fn`
  name (e.g. anyhow has `fn macros_no_args`). Result is correct on anyhow only because
  its convention happens to match `test_*`; brittle for ripgrep/clap/serde-json. Fix:
  match on prior-line `#[test]` / `#[tokio::test]` / `#[rstest]` like SWE-smith's
  `RustProfile._build_test_name_to_files_map`.

- **`_extract_new_test_functions` is Python-only.** `validator.py:230` only matches
  `+def test_…(`. For Rust/Go/JS it returns an empty list, so `runner.sh` falls back to
  the unfiltered test command. Combined with `__scoped_test_cmd`, this can cause cargo
  to compile the entire workspace per check rather than just the relevant binaries.

- **Per-task `runner.sh` written by `onboard.RUNNER_SH_TEMPLATE` has unrendered `{{`
  braces** — leftover Python f-string formatting brackets that never got `.format()`-ed.
  Bash happens to parse `cleanup() {{ ... }}` as a nested brace group, so it works,
  but it's confusing in code review. The actual in-image runner.sh is the universal one
  from `runners.py`, so this file in `dataset_unverified/<task>/runner.sh` is unused.

- **Gemini API was the bottleneck, not the pipeline.** Stage 4 success rate dropped
  from 100% (flask v1.2) to ~20% (anyhow): 2 of 5 tasks failed with API errors before
  producing any feature, and the remaining 3 produced 0 additional features after the
  seed. Whether this is Gemini load-shedding or a flash-3 quirk is unclear; either way
  v1.3 should not assume LLM calls succeed.

#### v1.3 goals updated

Add (highest-leverage first):

7. **LLM resilience layer.** Every LLM call site wraps in `tenacity.retry` (≤3
   attempts, exponential backoff) with explicit `timeout=` kwarg. Critic errors
   fall back to "accept refinement, skip re-grade" rather than reject the feature.
8. **Don't rmtree on controller exception.** Stage-4 prune counts on-disk features
   when `r.get("features")` is None.
9. **Language-aware test extraction everywhere.** `_extract_new_test_functions`
   and `__scoped_test_cmd` should dispatch by `runner_type`, mirroring the
   `TEST_FILE_REGEX` machinery in `eval/languages/`.
10. **cargo result parser correctness regression test.** Add a unit test for
    `_parse_results` against captured cargo-test output with multiple `test result:`
    lines, since the existing test suite didn't catch the silent 0-passed bug.

---

## §5 Prompt redesigns for v1.1

### 5.1 `expand._build_generation_prompt` — Test Contract

Replace "Include thorough tests..." with:

```
## Test Contract

Tests MUST satisfy:
  1. Identifier coverage. Every new public identifier in feature.patch
     (function/method/type/exception/config-key) appears as a CALL SITE
     in tests.patch.
  2. Discrimination. Each test FAILS against a no-op stub of the
     feature (functions return zero, types are bare aliases, config
     accepted-but-ignored, branches replaced by prior path).
  3. Default vs non-default. Every new config knob: one test on default
     AND one on non-default with observably different output.
  4. Edge / error paths. Every new branch (if/else, error return,
     panic, exception) has a test that hits it.

## Allowed and encouraged

  - Adding cases to existing table-driven tests
  - Adding assertions inside an existing test function
  (the grader will run any test function whose body tests.patch
  touches — you do NOT need a uniquely-named new function)

## Forbidden

  - Type-only assertions (`var _ T = "x"`, `isinstance(x, NewAlias)`)
  - Default-config round-trips
  - Trivially-true assertions (`assert b"foo" not in b"set"`)
  - Wrapper-shim tests that just call another test (you do NOT need
    these — modify the existing test directly)
  - Deleting existing tests, stripping license headers, or whole-file
    rewriting tests.patch must be additive in the "no removals" sense

## Self-check before submit

  ∀ new identifier in feature.patch: grep tests.patch for call site → MUST find
  ∀ test in tests.patch: would it pass against a stub? → MUST be NO
```

### 5.2 `decompose._build_subfeature_prompt` — add to §5.1

```
## Sub-feature distinctness

Your tests MUST FAIL when applied against any sibling sub-feature's
feature.patch instead of yours.
```

### 5.3 `decompose._PLAN_SYSTEM_PROMPT` — add field

```
"testable_distinction": "<one sentence: observable behaviour that
                         differentiates this sub-feature from every
                         sibling, such that a test could tell them apart>"
```

### 5.4 `controller._SYSTEM_PROMPT_TEMPLATE` — new tool + state

```
Tools (add): refine_tests(feature_id) — re-run refinement on a feature
                                        with unresolved gaps.

State (per feature): test_rigor: {id_cov, branch_cov, discrimination,
                                  critic, re_derivation, refine_iters}
```

### 5.5 NEW `_TEST_CRITIC_SYSTEM` (4.5e)

```
You are a test-rigor critic. Given feature.md, feature.patch, tests.patch,
find every claim in feature.md NOT pinned by a test. A claim is pinned
iff some test would FAIL if the claim were silently violated AND would
NOT pass against a no-op stub. Be strict: type-only / tautological /
default round-trip tests do NOT pin.

Output JSON:
{"claims": [{"claim_from_md": "...", "is_pinned": bool,
             "evidence": "test:line | none", "missing_test": "..."}],
 "summary": {"claims_total": N, "pinned": N, "unpinned": N}}
```

### 5.6 NEW `_REFINE_TESTS_PROMPT` (4.5f)

```
Strengthen the test suite. ADD tests that close the listed gaps.
DO NOT modify feature.patch. DO NOT delete or rewrite existing tests.

Each new test must (a) exercise the gap's identifier/branch/claim,
(b) FAIL against a no-op stub of feature.patch, (c) be additive.

/patches/validate_refine.sh exits 0 only when all gaps are closed.
Loop until exit 0, then submit.
```

### 5.7 `combined._build_prompt` — reject degenerate combined

```
## Forbidden

If your /patches/combined.patch is byte-equal to any single feature's
patch, the task is degenerate. Do NOT submit; exit without writing
combined.patch.
```

### 5.8 `onboard.FEATURE_MD_SYSTEM_PROMPT` — structured contract

```
Add three required sections to feature.md:

**Behavioural contract**:
- <one bullet per observable behaviour, phrased as a testable claim>

**New public surface**:
- `<identifier>` — <one-line purpose>

**Branches and edge cases**:
- <new branch / error path / nil case / default vs non-default>
```

### 5.9 Grader fix — `expected_tests` extraction (code, not prompt)

Current bug (PR #12): the extractor scans tests.patch for newly-*defined*
test functions only. Modifications to existing tests, additions to
table-driven tests, and new assertions inside existing functions are
dropped — so the validator never runs them, even though they exist in
tests.patch and are the actual proof of the feature.

Fix: `expected_tests` should include any test function whose body
tests.patch touches. Pseudocode:

```
expected_tests = set()
for hunk in tests.patch:
    for line in hunk.added_or_modified_lines:
        fn = enclosing_test_function(line)   # walk up AST/braces
        if fn and looks_like_test(fn):       # naming convention per lang
            expected_tests.add(fn.qualified_name)
        # table-driven (Go): if line adds an entry to a tests-slice
        # literal, expected_tests includes the parent test function
```

Also: if tests.patch adds a new test function, include that. Union of
both sets. This removes the agent's incentive to invent shim wrappers.

Lives in: wherever `expected_tests` is currently extracted (likely the
runner-script generator or onboard.generate_*). Pure deterministic fix,
no LLM.

### 5.10 NEW `_REDERIVE_PROMPT` (4.5g)

```
Implement a feature given ONLY its specification. You will NOT see the
reference implementation or the hidden test suite.

[feature.md]

Pre-loaded:
  /workspace/repo       — clean checkout
  /patches/setup.sh
  /patches/validate.sh  — runs the hidden tests; PASS/FAIL only

Iterate validate.sh until exit 0, then submit. If validate.sh keeps
failing, the spec may be ambiguous OR your impl may differ from intent.
Submit your best attempt with a final note on what you'd want clarified.
```

---

## §6 Implementation order

1. Prompt rewrites §5.1, 5.2, 5.7, 5.8. Zero code; ship behind `--prompt-version v1.1` for A/B.
2. Deterministic fixes: 4.5b id-coverage, 5a subset, 3a hygiene, 4-prune on "trivial", **§5.9 grader extraction fix**. Pure Python — would catch 8/11 open-PR classes at zero extra cost.
3. Branch coverage 4.5c. One container run/feature.
4. Discrimination probe 4.5d. Language-aware AST stub; start with Python.
5. Critic 4.5e + refinement MSA 4.5f. Cost on top of 4.5d gaps only.
6. Re-derivation probe 4.5g. Ship **measurement-only** in v1.1; gate on it in v1.2 if the data warrants.

Ship 1 + 2 + 3-prune as the minimum viable v1.1.
