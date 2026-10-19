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

#### Worked example: critic-blind tautological tests (task436/feature3)

The strongest concrete evidence for prioritising the deferred discrimination
probe (4.5d) came from `anyhow_task/task436/feature3` after combine ran on
2026-05-10:

- **Feature**: a 100% behaviour-preserving refactor — replace
  `as *mut E` / `as *const T` with `.cast_mut()` / `.cast_const()` in
  `src/error.rs` and `src/ptr.rs`. feature.md explicitly states "the
  observable behavior of the library […] should remain unchanged."
- **Tests** (`tests/test_modernization.rs`): exercise `downcast_ref` and
  `downcast_mut` and assert the returned values are correct.
- **What the LLM critic said**: 4/4 claims pinned. Accepted, no refinement
  needed.
- **What stage-5 noop+oracle said** (`verification.json`):

  ```
  feature 3:
    noop:   exit=0, expected_tests_passed=True, noop_is_valid=False
    oracle: exit=0, expected_tests_passed=True, oracle_is_valid=True
    verdict=False
  ```

  The tests pass against the **un-modified** code (because the original
  pointer casts produce identical observable behaviour to `.cast_mut()`),
  so noop_is_valid=False — the test suite cannot distinguish patched from
  unpatched. The combined.patch is byte-correct; the conflict gate fires
  correctly (1/1 pair); but `all_features_valid=False` keeps the task off
  the promote queue.

This is the v1.0 con table's first row ("Test compiles, doesn't exercise
feature") in unmistakable form, and it slipped past v1.2's critic+refine
because the LLM-level question "is this claim pinned?" answered "yes" — the
claim *was* about preserved behaviour, and tests *did* assert preserved
behaviour. The critic doesn't run a stub. Only the discrimination probe
does.

**Implication for v1.3:** 4.5d shouldn't be deferred; without it, refactor
features ship as long as tests check the stated behaviour, regardless of
whether the patch caused that behaviour. The probe is one extra container
run per feature (no LLM call) — cheap relative to the full critic+refine
loop, and would have rejected feature3 deterministically in stage 4.5.

### v1.3 — additional cons surfaced from `agronholm/typeguard` (Python; Rosetta-emulated x86_64, 2026-05-10)

First v1.2 run on a Python repo since flask. 110 PRs → 40 instances → 13
candidates → 2 seeded; **task551 fully VERIFIED, task544 verification
FAILED**. ~67 min wall, ~$2.30. Both per-task gates passed (4 features,
4/6 conflict pairs each), but task544's combined.patch broke the base
test suite — exposing failure classes that v1.2's per-feature checks miss.

The cons below are framed by **reusability impact**: each one will recur
on the next Python/Go/JS/Rust repo unless fixed. **All seven shipped in
this commit**; the goals list below documents what to keep an eye on as
the new behaviour rolls out.

| Class | What broke | Where | Fix |
|---|---|---|---|
| Profile claims a Docker image that doesn't exist on Hub | SWE-smith profile for `agronholm/typeguard` reports `swebench/swesmith.arm64.agronholm_1776_typeguard.b6a7e438` (driven by registry's `org_dh='swebench', arch='arm64'` fields). That image is unpublished — only `jyangballin/swesmith.x86_64.agronholm_1776_typeguard.b6a7e438` exists. Stage 0 hard-fails on `docker pull` with no actionable error. Native arm64 build is also blocked: `PythonProfile.build_image` hardcodes `BASE_IMAGE_KEY = f"{ORG_NAME_DH}/swesmith.x86_64"` regardless of `--arch`, AND the base image `swebench/swesmith.arm64` itself isn't on Hub. **Reusability impact: every future repo whose profile reports arm64-only-on-paper will hard-fail Stage 0 on Mac/M-series hosts.** | `cooperdata/utils.py:resolve_repo_config` (consumes profile blindly); `convert_swesmith.convert_repo_base` (hard-pulls without fallback) | Probe Docker Hub for the profile's `image_name`; on 404 fall back to the `jyangballin/x86_64` variant + `DOCKER_DEFAULT_PLATFORM=linux/amd64`. Log one `WARN: profile image not on Hub, using x86_64 + Rosetta (≈3-10× slower)` line so reviewers know |
| `--swesmith-image` override at Stage 0 doesn't propagate to Stages 1-5 | After overriding at Stage 0, `cooperdata.generation.pipeline --repo …` re-resolved from the profile and logged `swesmith=swebench/swesmith.arm64.agronholm_1776_typeguard.b6a7e438` — the image that doesn't exist. It worked by luck (the pipeline uses `akhatua/cooperbench-typeguard:base`, not the SWE-smith image directly), but any future code path that re-pulls would crash, and the bogus log line will mislead anyone debugging. **Reusability impact: every batch run that splits Stage 0 from Stages 1-5 carries a stale image reference in its logs.** | `cooperdata.generation.pipeline._main` has no `--swesmith-image` flag | Either (a) accept `--swesmith-image` on the pipeline CLI and stash on `RepoConfig`, or (b) cache the resolved image at Stage 0 by labelling the cooperbench base image (`LABEL cooperdata.swesmith_image=…`) and look it up later |
| Strong-model combine retry was implemented in v1.2 but dormant by default | PIPELINE.md v1.0 §Pros says "Strong-model retry rescues most combined.patch failures." Reality (initial diagnosis was incomplete): the retry branch exists at `pipeline.py:563-578` but its trigger condition is `strong_model != model`, AND the default config sets both to `gemini/gemini-3-flash-preview` — so the equality check is False and the retry never fires. task544's verification failed; no retry was attempted. **Reusability impact: every default-config run since v1.2 has had the safety net silently disabled** | `cooperdata/generation/pipeline.py:524-525` (defaults made retry dormant) + missing CLI knob | Default `--strong-model` to `gemini/gemini-3-pro` so the retry actually fires. Promote it to a documented CLI flag (set to empty string to disable). Make retry-eligible failures explicit: `combined_test_failure` and `combined_regressed_parametrization` only — `combined_collection_error` and `some_feature_invalid` are not model-quality bugs and would just burn 3× cost |
| Combine writes a patch that breaks the BASE test suite when one feature ships a non-default mode | task544 feature3 added a `strict_typeddict` config option. In combined.patch the strict mode was effectively on, rejecting every existing TypedDict fixture — broke 5 base tests (`test_typed_dict[typing-correct]`, etc.). Combine MSA's in-container `validate.sh` passed because it only runs each feature's `expected_tests`, not the unfiltered suite. `verify_task` (host-side, post-agent) caught the regression but only after the agent had submitted. **Reusability impact: any repo whose features include strict-mode flags, deprecations, or behaviour toggles can regress base tests this way. Will recur for any config-knob feature, in any language.** | `combined._build_prompt` doesn't enforce backward-compatibility; in-container `validate.sh` only checks per-feature `expected_tests` | Add a `validate_full_suite.sh` step in the combine container that runs the unfiltered test command and fails the agent if any previously-passing test now fails. Add to combine prompt: "After applying combined.patch, the FULL existing test suite must pass. Defaults for any new config knob MUST preserve pre-feature behaviour." |
| Combine drops one half of a paired parametrization | task544 combined.patch handled `typing.Required` but not `typing_extensions.Required` — `test_required_*[typing]` passed, `[typing_extensions]` failed. The original feature.patch (pre-combine) handled both; per-feature noop+oracle had passed. The combine MSA edited the typing path and forgot the parameter twin. **Reusability impact: every repo with parametrized tests — `pytest.mark.parametrize` (Python), table-driven tests (Go), `#[rstest]` (Rust), `describe.each` (JS) — will lose half a fix this way.** | `combined._build_prompt` doesn't surface paired identifiers | When per-test-id pass rate in combined verification is *strictly less than* the same id's pass rate in single-feature oracle verification, surface a distinct `combined_regressed_parametrization` failure class. Optionally pre-extract paired identifiers from each `tests.patch` and bake into the combine prompt as "must continue to pass: …" |
| `verify_task` collapses test-collection errors into the generic `verification_failed` | task544 feature4 in combined verification exited with code 2 (pytest collection error: the new test file failed to import). The pipeline reported `failure_reason="verification_failed"` — same as a normal test failure. Reviewers can't tell "tests imported and N failed" from "tests didn't even import" without opening `verification.json`. **Reusability impact: every language has an "import error" exit (pytest=2, cargo=101, go=2, node=1) and the current grouping conflates them all.** | `cooperdata/generation/generate/combined.py:283-289` (failure_reason ladder is uniform on `combined_ok=False`) | Distinguish `combined_collection_error` from `combined_test_failure` based on the runner-specific exit code that means "tests didn't load" |
| Pipeline log noise: `=== Step 1: Extracting patches ===` lines bleed into host log | An agent helper script prints `=== Step 1: Extracting patches ===` to stdout; `subprocess.run(... capture_output=True)` buffers and dumps it into the host log unprefixed. The `===` anchor is exactly what reviewers and the `/pipeline` skill's `Monitor` filters use to track stage transitions, so the noise eats the signal. The log gets ~50+ such lines per task. **Reusability impact: observability tooling (filters, dashboards, this skill's monitor) breaks on every run, not just this one.** | helper script(s) invoked from `expand`/`combined`/`refine` (grep for `Extracting patches`) | Either (a) prefix the helper's output with `[agent-helper]` before re-emitting from the host, or (b) drop the `===` markers from the helper script — they're meant for human readability inside the container, not for the host log |

#### Other typeguard observations

- **Refinement agent hits `LimitsExceeded` (40 steps) routinely.** 3+ occurrences
  in 90 min (task551 f3 + f5, task544 f4). Agent burns its step budget before
  submitting. Refinement is narrower-scope than generation — either raise its
  step budget specifically (e.g. 80 steps), or accept that `LimitsExceeded` is
  the common case and don't log it as WARN.
- **`features=N/M` (from `eval/verify.py` DONE summary) and `features=False`
  (from `combined.py` WARNING) refer to different criteria.** Both report per-feature
  validation, but reviewers see them as inconsistent. Pick one signal and use
  it consistently across the pipeline.
- **`verification.json` per-feature entries have `ok=None`.** The schema
  doesn't populate a final boolean; reviewers parse noop/oracle exit codes
  themselves. Add an `ok: bool` field per feature so PR templates can render
  a clean ✓/✗ checklist without re-deriving the verdict.
- **`assess_quality` verdicts still informational.** Same as flask v1.2;
  noted for completeness.

#### v1.3 goals updated

Add (highest-leverage first):

7. **LLM resilience layer.** Every LLM call site wraps in `tenacity.retry` (≤3
   attempts, exponential backoff) with explicit `timeout=` kwarg. Critic errors
   fall back to "accept refinement, skip re-grade" rather than reject the feature.
8. **Don't rmtree on controller exception.** Stage-4 prune counts on-disk features
   when `r.get("features")` is None.
9. **(partially shipped)** Language-aware test extraction. Rust
   `__scoped_test_cmd` (`eval/languages/rust.py`) now arms on an added
   `#[test]` / `#[<path>::test]` attribute line and takes the fn name from
   the following added line, instead of matching a `test_`/`it_` name
   prefix that idiomatic Rust never uses — surfaced by the
   `console-rs/indicatif` pre-flight (2026-05-14): indicatif's tests are
   `fn basic_progress_bar()`, so the old regex extracted zero names and
   every validation fell back to recompiling the full cargo suite.
   `_extract_new_test_functions` (`validator.py`) is still Python-only but
   is now **vestigial**: the universal `runner.sh` (`runners.py`) ignores
   its `$3` output entirely and scopes solely via `__scoped_test_cmd`, so
   the Rust gap is closed by the `env.sh` fix alone. Go/JS still want the
   attribute/`describe`-aware treatment if their `__scoped_test_cmd`s
   prove brittle.
10. **cargo result parser correctness regression test.** Add a unit test for
    `_parse_results` against captured cargo-test output with multiple `test result:`
    lines, since the existing test suite didn't catch the silent 0-passed bug.
11. **(shipped)** Profile→image resolution probes Hub before pulling. When the
    SWE-smith profile's `image_name` 404s on Docker Hub, `convert_repo_base`
    falls back to the `jyangballin/x86_64` variant + sets
    `DOCKER_DEFAULT_PLATFORM=linux/amd64` automatically with one WARN line.
    Removes the manual `--swesmith-image` step for every Mac/M-series Stage 0.
    (`convert_swesmith.py:_hub_image_exists` + `_x86_64_fallback`.)
12. **(shipped)** Stage-0 `--swesmith-image` override propagates to Stages 1-5
    automatically via the `swesmith.source` label baked into the cooperbench
    base image. `resolve_repo_config` reads the label first and only falls
    back to the profile's default if absent. (`utils.py:_swesmith_image_from_base_label`.)
13. **(shipped)** Strong-model combine retry now actually fires by default.
    `--strong-model` defaults to `gemini/gemini-3-pro-preview` (the pro pair
    to `gemini-3-flash-preview`; the bare `gemini-3-pro` 404s on v1alpha —
    typeguard run 2026-05-10 caught this and burned ~$1 on failed retries
    before the rename); retry triggers only
    on `combined_test_failure` or `combined_regressed_parametrization`
    (skipping `combined_collection_error` and `some_feature_invalid` — not
    model-quality bugs). Failed first attempt is preserved as
    `combined.candidate.first_attempt.patch` for audit. Pass `--strong-model ""`
    to disable. (`pipeline.py:combine_stage` + new flag.)
14. **(shipped)** Full-test-suite backward-compat check. After per-feature
    combined verify, the pipeline captures the unfiltered test suite on the
    base image, then re-runs with combined.patch applied; any previously-
    passing test that now fails sets `failure_reason="combined_breaks_base_suite"`.
    Combine prompt now includes a "Backward compatibility" section that
    surfaces this contract to the agent. Default-on; opt out via
    `--no-full-suite-check` for repos with very slow suites. (`verify.py:verify_full_suite`.)
15. **(shipped)** Collection-error failure class distinguished from
    test-failure. `verify.py:COLLECTION_ERROR_EXIT_CODES` maps runner_type to
    the exit codes that mean "tests didn't load" (pytest=2, cargo=101, go=2);
    `verify_combined` surfaces this per-feature; `combined.py` failure ladder
    sets `failure_reason="combined_collection_error"` distinctly from
    `combined_test_failure`. JS exit codes are too overloaded to disambiguate
    cleanly — left for follow-up.
16. **(shipped)** `===` markers stripped from agent helper-script output.
    `expand.py` and `refine.py` heredoc scripts now use `[validate-feature]`
    and `[validate-refine]` prefixes so the pipeline's own `=== Stage N:`
    anchors don't collide with helper noise.
17. **(shipped)** Per-test-id pass-rate regression check in `verify_task`.
    When any test id passed in single-feature oracle but fails in combined
    per-feature verification, the verify report surfaces it as
    `regressed_tests` per feature and aggregates into a
    `combined_regressed_parametrization` summary flag. Catches the
    typing/typing\_extensions twin-drop class deterministically (validated
    against the stored task544 verification.json: feature1 has 2 regressions,
    feature3 has 27, all matching the diagnosis).

### v1.3 — additional cons surfaced from `console-rs/indicatif` (2nd Rust run, 2026-05-14)

Second Rust repo after `dtolnay/anyhow`. Pre-flight + a one-task smoke
test caught a *cluster* of four readiness gaps before they could waste a
full run — exactly the pattern the operating notes predict for a new
repo. Each recurs on the next repo of its kind unless fixed.

| Class | What broke | Where | Fix |
|---|---|---|---|
| Rust `__scoped_test_cmd` name-prefix matching | matched `^\+\s*fn\s+(test_\|it_)…`; idiomatic Rust marks tests with a `#[test]` attribute on an arbitrarily-named `fn` (indicatif: `fn basic_progress_bar()`). Extracted **zero** names → every validation fell back to recompiling the full cargo suite. (`it_` is Mocha, not Rust — copy-paste from JS) | `eval/languages/rust.py` | awk that arms on an added `#[test]` / `#[<path>::test]` line and takes the fn name from the next added line. POSIX-only (runs under the container's mawk). Goal #9, shipped. |
| Profile `test_cmd` omits `--all-features`; test file is feature-gated | indicatif's `tests/render.rs` is `#![cfg(feature = "in_memory")]`; the `Indicatifdbd26eb18` profile inherits the bare `RustProfile.test_cmd = "cargo test --verbose"` (other Rust profiles in the same file *do* set `--all-features`). Result: `tests/render.rs` compiled to **`running 0 tests`** — 12 of 14 candidates put their tests there, so noop and oracle were byte-identical "ok" and the suite could not discriminate the feature. The seed smoke test caught it; without it, 8 tasks would have shipped to Stage 5 and *all* failed the v1.0 "test compiles, doesn't exercise feature" class. **Reusability impact: any repo whose feature-gated test files aren't reached by the profile's `test_cmd`.** | profile is authoritative; no per-repo override in CooperData | Ran with `--test-cmd "cargo test --verbose --all-features"` (matches indicatif's own CI). v1.4 candidate: probe the repo for `#![cfg(feature = …)]` at the top of test files and warn when the profile `test_cmd` wouldn't enable them. |
| Login-shell PATH reset hides the toolchain from the agent | mini-swe-agent runs the generation/refine/combine agent's commands via `bash -lc`; `/etc/profile` resets `PATH`, dropping `/usr/local/cargo/bin`. `runner.sh` already sources `env.sh` so the *test run* worked — but the agent's **own** `cargo build`/`cargo check` calls hit `cargo: command not found`, so it could never iterate and burned all 50 steps → `LimitsExceeded` with an empty submission. 6 agents/~$1.40 wasted before the run was paused. **Reusability impact: every non-Python language whose toolchain lives off the default PATH — Rust (cargo), Go (`/usr/local/go/bin`), possibly JS — the agent's dev loop is broken even though Python's conda-on-PATH masked it.** | `eval/runners.py:install_runner_bundle` wrote env.sh + test_cmd + runner.sh but nothing for login shells | **(shipped)** `install_runner_bundle` now also bakes `/etc/profile.d/cooperdata.sh`, which sources `/etc/cooperdata/env.sh` — so login shells get the same language env runner.sh already had. Language-agnostic; baked at Stage 0. |
| **`cargo` exit 101 conflated: collection-error vs test-failure** | `verify.py:COLLECTION_ERROR_EXIT_CODES` maps `cargo → 101` as "tests didn't load" (goal #15). But `cargo test` returns **101 for *both*** a compile/collection error **and** an ordinary test-assertion failure. So every Rust combine test-failure is tagged `combined_collection_error` — which goal #13 deliberately makes **not** strong-retry-eligible. Net effect: **Rust combine failures never get the strong-model retry**, even the ones that are genuine `combined_test_failure`s. Caught on task671: feature2's `orphan_limit` test *ran and failed an assertion* under the merge (`error: test failed, to rerun pass --test orphan_limit`) but was reported as `combined_collection_error`. | `eval/verify.py` exit-code classification | **(not yet shipped — proposed)** For `cargo`, don't classify on exit code alone; inspect output: `error[E\d+]` / `could not compile` / `running 0 tests` ⇒ collection error; `test result: FAILED` / `error: test failed, to rerun` ⇒ test failure. Then `combined_test_failure` becomes retry-eligible for Rust as intended. |

#### Other indicatif observations

- **Seed yield 8/13 = 62%** (5 failed: 4× exit 101, 1× exit 1 — oracle's
  `cargo test --all-features` not green at those base commits; thin
  1-line test patches over-represented among the failures). Healthy for
  a first run.
- **`_extract_new_test_functions` (`validator.py`) is still Python-only
  but confirmed vestigial** — the universal `runner.sh` ignores its `$3`
  output entirely; scoping is 100% `__scoped_test_cmd`. (See goal #9.)
- **Smoke-test ROI, quantified.** The one-task smoke test (~15 min) caught
  the `--all-features` discrimination gap *and* validated the cargo
  parser. The `LimitsExceeded` PATH bug slipped past it only because the
  smoke test exercised `runner.sh` directly, not the agent loop — worth
  adding a one-step "agent can run the toolchain" check to the smoke
  procedure.

#### Empirical results — `console-rs/indicatif`, `--max-tasks 8 --target-features 3`

```
Stage 1 collect:  332 PRs → 324 instances (16 with non-empty test_patch)
Stage 2 filter:   14 candidates (all touch tests/render.rs|multi-autodrop.rs)
Stage 3 seed:     8/13 validated (62%)
Stage 4 generate: 8 tasks → 3 survive with 2 features each; 5 pruned
                  (single-feature). 13 Submitted / 66 agent runs (~20%,
                  matches anyhow Rust-on-flash). $6.74.
Stage 5 combine:  0/3 verified.
                  - task395: combined ≡ feature2 → §5a subset-reject
                    (feature1 ⊂ feature2 — both make the identical
                    `use std::{fmt, mem}` edit; generate-stage distinctness
                    miss, gate worked)
                  - task628: all_features_valid=False + non-compiling merge
                  - task671: both features valid + conflicting, but the
                    merged Drop impl (f1) × max_orphan_lines cap (f2)
                    genuinely changes behaviour → f2's orphan_limit test
                    fails under the merge. Flash AND gemini-3-pro retries
                    both fail; not a model-quality bug, a real feature
                    interaction the spec/tests don't accommodate.
Promotable:       0/8.  ~$10 total, ~2h wall.
```

**Takeaway.** Every quality gate fired correctly — subset-reject, per-feature
validation, combined verification all did their job; they rejected
everything because flash-on-Rust produces low-distinctness features and
fragile merges. The two *blocking* bugs (Rust `__scoped_test_cmd`,
login-shell PATH) are shipped. The remaining yield problem is model
quality on Rust, not pipeline correctness — consistent with the anyhow
run. For Rust, either budget for `gemini-3-pro` as the **generate** model
(not just the combine retry) or accept ~0–1 promotable per 8 mined.

### v1.3 — profile-drift class surfaced from `axios/axios` (2026-05-13)

First run on `axios/axios` exposed a structural readiness gap that PIPELINE.md
hadn't enumerated. Documenting here so v1.3 doesn't regress and future JS/TS
runs have an escape hatch ready.

| Class | What broke | Where | Fix |
|---|---|---|---|
| Profile-drift: `test_cmd` valid at profile pin but wrong for the actual PR window | SWE-smith profile for `axios/axios` pins commit `ef36347fb559` (2025-06-27) with `test_cmd="npm run test:mocha -- --verbose"`. axios's test infra churns mocha → vitest → mocha; the profile sits at a mocha-rollback commit, but **51 of 54 candidate PR base commits are vitest-era**. Every seed validation failed with `npm error Missing script: "test:mocha"`. **Reusability impact: any churn-y JS/TS repo will trip this — the profile's `test_cmd` is a constant string, but the per-PR-commit `package.json` evolves independently.** | profile is authoritative at `cooperdata.utils.test_cmd_for_repo` with no override path; pipeline CLI had no escape hatch | `--test-cmd` flag on both `convert_swesmith base` and the pipeline CLI; threads through `RepoConfig.test_cmd` and a module-level override registry (`utils._TEST_CMD_OVERRIDES`) so `test_cmd_for_repo(repo_name=...)` returns the pinned value. v1.4 candidate: per-PR-base auto-detect (probe `package.json` for known runners — mocha / vitest / jest / jasmine — and pick the first one present) |

#### v1.3 goals updated

18. **(shipped)** `--test-cmd` override at both `convert_swesmith base`
    and pipeline CLI. Resolution order in `test_cmd_for_repo`: pipeline
    override → SWE-smith `profile.test_cmd`. Documented in `RepoConfig`
    and surfaced in the Stage 1 "Resolved:" log line with `(overridden)`
    marker so reviewers see the deviation.
19. **(future)** Per-PR-base test-runner auto-detect. Probe
    `package.json` at `base_commit` for `test:mocha` / `test:vitest` /
    `test:jest` (priority order); pick the first present script and skip
    the candidate entirely if none match. Removes the need to pass
    `--test-cmd` manually on churn-y repos.

### v1.3 — JS-readiness gaps surfaced from `axios/axios` (2026-05-13)

First run on a JavaScript repo exposed two structural blockers that
PIPELINE.md hadn't enumerated. Fixed in this commit; documenting so
v1.3 doesn't regress them and the next JS/TS repo run is one flag away
from working.

| Class | What broke | Where | Fix |
|---|---|---|---|
| JS runner.sh wipes `node_modules` on every invocation, with no install hook | `runner.sh` runs `git clean -fdx` between checkout and patches. `node_modules` is .gitignored, so it gets wiped on every run. Python repos survive (`pip install -e` lands in site-packages); Rust survives (`cargo test` rebuilds on demand); **JS has no equivalent self-heal** — `npm run <script>` does not install missing deps. Even with the right `test_cmd`, the test-runner binary isn't on disk. **Reusability impact: this is a flat blocker for every JS/TS repo until fixed.** | `cooperdata.eval.runners.UNIVERSAL_RUNNER_SH` had no install hook between patches and `eval $TEST_CMD`; `cooperdata.eval.languages.js.ENV_SETUP` had no `__prepare_runtime` function | Add `__prepare_runtime` shell-function hook in runner.sh, called after patches and before `__scoped_test_cmd`. JS env.sh implements it as `npm ci --no-audit --no-fund --silent` (fall back to `npm install --legacy-peer-deps` when the lockfile drifts from package.json — common after a test/feature patch). ~5-30s warm (`~/.npm` cache survives `git clean`), ~30-60s cold |
| SWE-smith JS base image ships Node 18; modern vitest/rolldown needs Node 20+ | `vitest` 4.x's rolldown bundler imports `styleText` from `node:util`, which was added in Node 20.12. axios's vitest-era PR bases pin vitest 4.x. With the Node 18 binary at `/usr/local/bin/node` ahead of `/usr/bin/node` in PATH, even installing Node 22 from NodeSource leaves the old binary winning. **Reusability impact: every JS/TS repo whose pinned dev deps post-date Node 20 is blocked.** | `convert_repo_base` made no provision for the SWE-smith images' Node version vs. the repo's actual toolchain need | Stage 0 installs Node 22 LTS via NodeSource for `runner_type == "js"`, then symlinks `node`/`npm`/`npx` from `/usr/bin` → `/usr/local/bin` so the new binary wins PATH resolution. Idempotent (no-op if `/usr/bin/node` is already v22). |

#### Other axios observations

- **Per-task npm-install cost compounds in Stage 4.** Every validation
  round in expand/decompose triggers a fresh `__prepare_runtime`. On
  warm npm cache (`~/.npm` survives `git clean`) this is ~5-10s; cold
  is ~30-60s. Stage 4 burns this 10-30× per task. Could be mitigated
  by baking `node_modules` into the per-task image at Tier 2 *and*
  relaxing `git clean` to preserve it — left for follow-up; the
  always-reinstall path ships here.
- **`install_cmd` from the JavaScriptProfile is `None`** (axios profile
  has no `install_cmds` field). Stage 0's `convert_repo_base` therefore
  does **not** pre-install deps in the cooperbench base image, even
  though it could. Could shave the cold-cache cost off the first
  per-task install by defaulting `install_cmd` to `npm install` for
  JS profiles with empty `install_cmds`.

#### v1.3 goals updated

20. **(shipped)** `__prepare_runtime` hook in `UNIVERSAL_RUNNER_SH`,
    called between patches and `__scoped_test_cmd`. JS env.sh
    implements it as `npm ci || npm install --legacy-peer-deps`.
    Pattern is language-agnostic — Rust/Go/Python don't define the
    function, so `declare -F` skips it (no behaviour change for
    shipping Python/Rust tasks).
21. **(shipped)** Stage 0 installs Node 22 LTS via NodeSource for
    `runner_type == "js"` and overrides `/usr/local/bin/node` to point
    at the new binary, so JS tooling that needs Node 20+ (vitest 4.x,
    rolldown, etc.) actually runs.
22. **(future)** Bake `node_modules` into per-task image at Tier 2
    (one `npm install` per task image, ~30-60s) AND teach `runner.sh`
    to preserve `node_modules/` through `git clean`. Trades disk for a
    ~10× per-task wall-clock win in Stage 4. Skipped here because the
    always-reinstall path is simpler and correct.

### v1.3 — repo suitability: entanglement, not size, predicts yield (surfaced from `Qix-/color`, 2026-05-14)

The previous v1.3 cons are **readiness** problems — pipeline broken on
a repo until fixed. The `Qix-/color` run surfaced a different category:
the pipeline ran *correctly* end-to-end but the repo still yielded 0
promotable tasks. Documenting this as a class so future runs don't
re-discover it by spending Stage-4 budget on a poor-fit repo.

| Class | What broke | Why size/file-count misled | Real predictor |
|---|---|---|---|
| Low-entanglement repo: features can't conflict | `Qix-/color` (one source file `index.js`, 48 merged PRs, 11 candidates after filter, 8 seeded) had **0 conflict pairs across all 8 tasks** in Stage 4 — every expand-agent's feature2 patch landed in a different method than feature1 and `git merge --no-ff` resolved cleanly. All 8 pruned at the `<2 features → drop` gate. $3.77 wasted on Stage 4 expand. | "Single file" sounded like "everything conflicts." It doesn't: `Color.prototype.hue() / .mix() / .lighten() / ...` are line-disjoint helpers. Adding a method touches different lines from modifying another method, so the conflict gate never fires regardless of how much the agent is prompted to "overlap with feature 1". The repo is a *bag of independent functions*, not a hot path. | **Entanglement**: do real PRs *churn the same regions* in the same files/functions? Skim `git log -p --follow <hot file>` for overlapping hunks across PRs. axios (rich entanglement around `dispatchRequest`, `mergeConfig`, interceptors) yielded 3 promotable tasks of 10; color (line-disjoint methods) yielded 0 of 8 with the same flags. |

**This is a suitability finding, not a readiness one.** No code fix
unlocks color — the all-pairs-conflict gate is a deliberate design
contract (PIPELINE.md §"Design principles") and the agent really did
its job (it submitted 8 feature.patches, each individually valid). The
gate just isn't satisfiable on repos where source naturally factors
into independent pieces.

**Pre-flight predictor for future runs.** Before kicking off
`--max-tasks 10` on a new repo, eyeball 2-3 random merged PRs and ask:
do they touch overlapping line ranges in the same files (good), or
each edit an independent helper / method / module (bad)? If most PRs
are line-disjoint, the all-pairs-conflict gate can't be satisfied no
matter how much you spend on expand — pick a more entangled repo or
expect 0 yield. **Now documented in the pipeline skill's pre-flight
checklist alongside the readiness items.**

**Possible future work (not yet a v1.4 goal):** relax the conflict
gate for low-entanglement repos — e.g. accept tasks where features
merely *interact* (one feature's tests reference another's
identifiers) without requiring textual conflict. Would broaden the
addressable repo set but dilute the design contract; defer.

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
  5. Public surface only (v1.5). Every public name / signature / config
     key / error code / exact message a test pins is stated in
     feature.md. Never assert on, call, import or monkeypatch a
     `_`-prefixed name that feature.patch introduces.

## Must be co-implementable with every existing feature (v1.5)

  Overlap existing features (same functions / tables / signatures) but
  never contradict them: do not require a different value, code, name
  or message for something an existing feature's tests already pin.
  There must be ONE merged implementation passing every suite.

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
  - (v1.5) Asserting on / patching private names the feature adds
    (enforced in validate_feature.sh step 1b + validate/patch_lint.py)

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

## Do NOT game the tests (v1.5)

Never override __eq__/__ne__/__hash__, `impl PartialEq`, valueOf, or
subclass str/int/datetime/... to make one value equal several literals;
never monkeypatch or special-case test inputs in source. If two features'
tests demand different values for the same thing, print
`CONTRADICTION: feature<A> vs feature<B>: <reason>` and stop.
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

## v1.4 — seed-selection ranker + funnel logging (sketch, 2026-05-19)

### Motivation

Through v1.3, every cons table item has been about *what happens after a
seed PR is chosen*. The seed itself was picked in arbitrary order from
`filter_instances`'s output — typically 4-50 PRs that passed the binary
gate. Empirically observed pattern: stage 4 + stage 5 burn ~$1-2/task,
and a meaningful fraction of that spend goes to seeds that were never
going to ship (PIPELINE.md §v1.3 worked example: anyhow task436/feature3
shipped a behaviour-preserving refactor PR as feature1; the ranker
flags exactly this class).

The fix is *pre-generation selection*: rank candidates before spending
stage-4 budget. Two scores per PR:

1. **Entanglement** (deterministic, no LLM): fraction of *other*
   candidate PRs in the same repo whose patch touches an overlapping
   `(file, line range)`. Metadata files (Cargo.toml, package.json,
   .github/, CHANGELOG, etc.) are excluded so dep bumps don't inflate
   the score. High entanglement = touches a hot region multiple PRs
   co-modify = downstream conflict gate has a chance of firing.
2. **Richness** (one LLM call per PR, ~$0.005 on flash-3): few-shot
   prompt over PR title/body/feature_patch/test_patch returning a
   0-10 score, a category label (`new_public_api`, `add_param_or_option`,
   `new_config_knob`, `behaviour_change`, `bugfix_with_test`,
   `error_path`, `refactor_behaviour_preserving`, `internal_only`,
   `dep_or_chore`, `docs_or_typo`, `test_only`, `multi_concern`),
   and four boolean fields (introduces_new_public_surface,
   has_observable_branches, tests_appear_rigorous, is_behaviour_preserving_refactor).
   Cached per `(repo, pull_number)` so re-runs are free.

Combined score = `1·richness + 3·entanglement·10 - 4·refactor_flag - 5·dud_category - 1·no_new_surface`.

### Architecture

New stage **2.5** sits between filter and seed:

```
collect ─► filter ─► RANK (new) ─► seed ─► generate ─► combine ─► validate
                       │
                       ├─ entanglement (Python, deterministic)
                       ├─ richness LLM call per PR (concurrent, cached)
                       └─ combined_score sort
```

Stage 3 (seed) reads `stage2_5_rank/ranked.jsonl` when present, falling
back to `stage2_filter/candidates.jsonl` for backwards compatibility
(or when `--skip-rank` is passed). `--target-candidates N` caps the
ranked output passed to seed at the top N.

### New CLI surface

- `--max-pulls N` (default **5000**, raised from 2000): cap on PRs listed
  from GitHub in stage 1. Most healthy repos hit `--target-candidates`
  before this cap fires; the cap matters for huge repos where you don't
  want to walk the entire history, and for low-yield repos where you
  want to bound how hard the script tries.
- `--target-candidates N` (default **500**): **pool size** for stage 1
  + stage 2.5. `build_instances` early-stops once this many
  filter-passing candidates have accumulated (interleaved fetch+filter);
  stage 2.5 then ranks all of them. Pass 0 to disable the early-stop.
- `--seed-top-n N` (default **100**): **seed input cap** for stage 3.
  Only the top N candidates by combined rank get passed to seed. Stage
  3 still respects `--max-tasks` (validated tasks ceiling) on top of
  this cap. Pass 0 to feed every ranked candidate to seed.
- `--collect-max-workers N` (default 24): parallel workers in stage 1
  `build_instances`. GitHub auth quota is 5000/hr; 24-32 workers comfortably
  fits that budget and burst limits.

The pool-size vs seed-cap split lets the ranker discriminate over a wide
pool (e.g. 500) while stage 3 spends generation budget only on the top
slice (e.g. 100). Cost is on the rank side: 500 PRs × ~$0.005 ≈ $2.50
per repo, one-time (cached). Cost is *not* on the seed side: stage 3
still stops at `--max-tasks` validated, typically <20% of the cap.

When `--target-candidates` isn't met (either the PR pool was exhausted
or `--max-pulls` was the binding constraint), `build_instances` emits
a `WARNING: Target unmet: X/Y candidates …` line distinguishing the two
cases. Users acting on this can either lower the target (most likely
for low-yield repos) or raise `--max-pulls` (for repos where the cap
fired before pagination finished).
- `--skip-rank`: bypass stage 2.5 entirely (pre-v1.4 behaviour).
- `--rank-budget $X` (default 10.0): hard cap on richness LLM cost per run.
- `--rank-model NAME` (default: same as `--model`): override the model
  used for richness scoring.

Standalone CLI: `python -m cooperdata.generation.ingest.rank rank|eval|quality ...`

### Stage 1 parallel collect (shipped alongside v1.4 ranker)

`build_instances` was serial pre-v1.4: ~3-5 sec per PR (2 GitHub API calls
+ `sleep_interval`). For `--max-pulls 1500` on flask that's 60-75 min wall.

v1.4 ships `ThreadPoolExecutor`-based parallelism in `_build_one_instance`:
each worker fetches commit info + diff for one PR, splits feature/test
patches, and returns an instance dict. A file lock serializes writes;
proactive rate-limit detection in `_gh_request` still pauses when
`X-RateLimit-Remaining` drops below 100.

Combined with `--target-candidates`, an interleaved filter check
inside `build_instances` triggers `stop_event` as soon as enough
candidates have accumulated — typically the first 200-400 instances
of a 1500-PR pool.

Empirical numbers (gemini-3-flash-preview, 24-32 workers):

| Repo | --max-pulls | --target-candidates | Workers | Wall | Instances | Candidates |
|---|---|---|---|---|---|---|
| flask v1.3 serial | 1500 | — | 1 | ~75 min | 270 | 41 |
| flask v1.4 parallel | 1500 | 60 | 24 | **43 sec** | 392 | 60 |
| django v1.4 parallel | 3000 | 100 | 32 | **2:42** | 233 | 7 |

The django run shows the second value of the parallel path: even on
a repo where the pre-filter (`total_lines`, `changed_files`) rejects
93% of merged PRs upfront, fetching 3000 PRs end-to-end completes in
under 3 minutes. The corresponding serial estimate is ~3-4 hours.

Overshoot on instances (392 vs the 60 target) is expected: workers
in flight when `stop_event` fires complete their requests, then exit.
Cleaner cancellation would require a custom `_gh_request` with
per-call interrupt support; current overshoot is bounded by
`max_workers` and is the right trade-off.

### Funnel logger (new module `cooperdata.generation.funnel`)

Every pipeline run now writes `funnel.json` + `funnel.md` at the run-dir
root, with per-stage totals and failure-class buckets. A `roll-up` CLI
aggregates across runs:

```
| Repo | Collected | Filtered | Ranked | Seeded | Generated ≥2f | Combined OK | Promoted |
```

The rank stage's funnel row breaks the candidate corpus down by
category, surfacing the taxonomy at a glance.

### Calibration runs (2026-05-19, gemini-3-flash-preview)

Empirical separation between top-K (what stage 3 would seed if
`--target-candidates K`) and bottom-K (what we'd correctly skip):

| Repo | N candidates | Top-10 rich | Top-10 dud | Bot-10 rich | Bot-10 dud | Refactor flag (top-10 / bot-10) |
|---|---|---|---|---|---|---|
| flask  | 41 | 7  | 0 | 0 | 6 | 0 / 2 |
| anyhow | 34 | 2  | 0 | 1 | 5 | 0 / 3 |
| caddy  | 30 | 5  | 0 | 1 | 0 | 0 / 0 |
| axios  |  9 | 1  | 0 | 1 | 0 | 0 / 0 |

Rich = `new_public_api | new_config_knob | add_param_or_option`.
Dud = `dep_or_chore | docs_or_typo | refactor_behaviour_preserving | internal_only | test_only | parse_error`.

**Across all four repos: 0 duds in top-10 (out of 39 positions), 0 refactors in top-10; 11 duds and 5 refactors in bottom-10.**

Cost: ~$0.005/PR × 30-40 candidates ≈ $0.15-0.25 per repo. Cache means
re-runs are free. Total calibration spend across the four runs: <$1.

### Worked example: anyhow PR #436 (the "promoted by luck" seed)

PIPELINE.md §v1.3 anyhow worked example documents task436's feature3
as a behaviour-preserving refactor that slipped the critic. The
*seed* for task436 is PR #436, which the v1.4 ranker scores:

```
score=1, category="dep_or_chore",
introduces_new_public_surface=false, has_observable_branches=false,
is_behaviour_preserving_refactor=true,
justification="version bump and internal cleanup of compatibility shims,
 which does not introduce new logic"
```

Combined score: −0.27 (refactor + dud_category + no_new_surface penalties).
Rank: 31 of 34 in the anyhow corpus. With `--target-candidates 10`, this
PR would never have reached stage 3, avoiding the entire downstream
critic-blind / refactor cycle.

Title of PR #436: *"Raise required compiler to Rust 1.68"*. The patch is
a CI matrix bump, a `rust-version` change in `Cargo.toml`, a clippy-allow
addition, and a `let ... else` style change in `build.rs`. The previous
filter passed it through because tests.patch is non-empty (clippy-allow
additions). The ranker reads the patch content and correctly classifies
the seed.

### Limitations / known weaknesses

1. **Ground-truth labels are noisy.** Validating against "PRs the existing
   pipeline picked and promoted" gives marginal lift over random because
   the existing picks are *arbitrary*, not *best*. The richer signal is
   rich-vs-dud separation in top-K vs bottom-K (table above), which is
   strong.
2. **Tolerance=5 for line-range overlap is a heuristic.** Could miss
   genuinely co-modifying PRs that touch lines >5 apart in the same
   function. Tunable; default chosen empirically.
3. **Metadata path list (`_METADATA_PATH_PATTERNS`) is curated, not
   exhaustive.** Likely-to-recur omissions surface as anomalously
   high entanglement for dep-bump PRs — easy to spot in the ranked
   summary.
4. **LLM richness is `gemini-3-flash-preview` only by default.** Strong
   model would presumably be more accurate but at 6-10× cost. Per-PR
   accuracy looks good enough on flash; consider pro for repos where
   flash mis-categorizes >10% of top-10.
5. **Ranker doesn't help cases where the repo itself is unsuitable** —
   color, caddy. The entanglement column makes this visible at-a-glance
   (caddy: max ent 0.03), but doesn't fix it; the v1.3 entanglement
   pre-flight checklist is still the right tool there.

### When NOT to use

If you don't yet have 30+ candidates from filter, the ranker won't
discriminate well (entanglement needs a corpus). For tiny repos
(typst, niche libraries), skip the rank stage or pass `--skip-rank`.
Cost is low either way; expected value is small when N < 20.

### Files

- `src/cooperdata/generation/ingest/rank.py` — scorer + CLI.
- `src/cooperdata/generation/funnel.py` — per-stage attrition logger + roll-up.
- `src/cooperdata/generation/pipeline.py` — new `stage_rank`,
  `--target-candidates`/`--skip-rank` CLI flags, funnel writer at
  end of `run_pipeline`.
- `logs/manual/rank_calibration/` — flask/anyhow/axios/caddy calibration runs.

### Followups for v1.5

- **Aggressive seed-stage validation**: feed top-N ranked candidates
  through `validate_task` (noop+oracle), expected to be a much higher
  hit-rate than blind iteration. Cost-effective alternative to
  increasing max_pulls.
- **Per-language category weights**: Rust macro PRs cluster as
  `behaviour_change` even when they add new public surface; might
  warrant a small Rust-specific bias.
- **Active learning loop**: as more tasks ship via the v1.4 ranker, log
  per-rank shipping outcomes and refit weights to maximize promoted
  yield. This requires per-PR shipping outcome tracking, which the new
  funnel logger now records.

---

## v1.5 — dataset-quality gates from quality check B (2026-10-19)

Quality check B ran an LLM spec auditor (`scripts/quality/judge_spec.py`,
CooperBench SPEC_AUDIT rubric) over all 243 features in `dataset/` (69
tasks) for RL training with CooperBench as the test set (RL uses
feature.md as the prompt and tests.patch as the reward; the gold patch is
never seen). Verdicts: 69 blocker, 31 major spec/test, 45 coverage-only,
98 OK. The dataset itself is repaired separately (`scripts/quality/
fix_feature.py`: spec amendments, test rewrites, pair exclusions — a pair
is excluded only when no merged tree can satisfy both test suites). v1.5
stops the pipeline from producing the four pipeline-attributable classes.

### Cons (sourced from check B)

| Class | Examples | Slipped through because |
|---|---|---|
| feature.md is an error string / reasoning transcript | arrow 1035 f2, 1037 f3, 1222 f4 (`(auto-generated feature -- description generation failed: litellm.Timeout ...)`); arrow 1107 f3 (truncated "*Wait*, the reference implementation for `dehumanize` uses ..." transcript quoting gold) | `expand`/`decompose` caught any `generate_feature_md` exception and **saved a placeholder**; no retry; output never validated (no `**Title**` check, `finish_reason=length` ignored) |
| Gold breaks the rest of the repo | arrow 1035 f3 (`arrow.utcnow()` → NameError), arrow 1036 f5/f6 (`Arrow.utcfromtimestamp` → NameError), cobra 2241 f2, typeguard 551 f2 (pre-existing tests fail) | Stage 4 `check_tests` runs only the newly-added test functions; Stage 5 noop/oracle only the test files tests.patch touches; the v1.3 full-suite check ran only on combined.patch and **never gated** (`combined_breaks_base_suite` was outside the `verified` condition) |
| Tests pin private helpers the agent invented | flake8 1618 f2/f3 (`config._is_pyproject_config`, `_get_user_config_file`), oauthlib 942 f3 (`Request._PARAM_MAP`), cantools 775 f2 (`monitor._compiled_exclude_filter`), arrow 1046 f3/f4, flake8 1985 f3, pygments 3106 f2 — 8 features | Test Contract only demanded identifier coverage of *public* names; nothing forbade private ones, and feature.md is told **not** to name private helpers, so spec and tests disagree by construction |
| Contradictory features + hacked combined.patch | flake8 1985 (f2 wants `FLAKE8_PYFLAKES_CODES['TStringMissingPlaceholders']=='F543'`, f3 wants `'F545'`; combined: `class MagicString(str): def __eq__`), arrow 1184 (Greek May abbreviation; `SpecialMay`), sqlfluff 7793 (f4 vs f2/f3 on `source()` identifier; `DbtMockString`) | controller rewards "union merge doesn't pass" without asking whether *any* merge passes; `assess_quality` rated F542-vs-F543 "rich" and asked for more; expand hints said "likely conflicting with feature 2"; combine prompt didn't forbid gaming; Stage 5 had no scan, and its only remedy for failure was a strong-model retry |

### Root cause

The pipeline verified each artefact against itself (feature vs its own
tests, combined vs every feature's tests) but never against the
**contract** a downstream consumer relies on: feature.md must be a spec,
gold must not regress the repo, tests must be satisfiable from the spec
alone, and every pair must be jointly satisfiable by an honest merge.
"Hard to merge" was optimised without the constraint "possible to merge".

### Goals

1. Never write a non-spec into feature.md; fail the feature instead.
2. Pass-to-pass on gold at both Stage 4 (reject candidate) and Stage 5
   (invalidate feature, recorded in verification.json).
3. Tests may only pin public surface that feature.md states.
4. Pairs must be coordinable; a combine that needs a hack is evidence of
   a contradiction → drop the offending feature, never ship the hack.

### What shipped

**1. feature.md generation** (`ingest/onboard.py`)
- `generate_feature_md` retries (3 attempts, exponential backoff 5s/10s)
  on LLM errors *and* on unusable output; raises
  `FeatureMdGenerationError` on final failure.
- `feature_md_problem(text)` (deterministic): empty, placeholder text,
  < 200 chars, no `**Title**` in the first 5 lines, ≥ 2 reasoning markers
  ("*Wait*,", "the reference implementation uses", "let me", …), or
  `finish_reason == "length"`. On the v1.5 dataset it flags exactly the 4
  known-bad files out of 251, zero false positives.
- expand / decompose → `failure_reason="feature_md_generation_failed"`
  (no feature dir written); seed → task dir removed, PR skipped.
- System prompt: every public name / config key / error code / exact
  message the reference tests assert on MUST be stated; output only the
  spec, starting with `**Title**`.

**2. Pass-to-pass on gold** (`eval/verify.py`)
- `pass_to_pass_regressions(before, after, expected_tests)`: tests PASSED
  before, FAILED/ERROR after, not substring-matching any expected test.
- `full_suite_baseline()`: full suite on the base image, memoised per
  (repo, task, image) so Stage 4 candidates and Stage 5 share one run.
- `verify_pass_to_pass()`: base vs base+feature.patch+tests.patch on the
  full suite (`verify_full_suite` now takes `patches=[...]`); regressions
  are confirmed by one re-run (flake guard; flips go to `flaky_tests`).
  `passed=None` when it could not run — never gates on an unknown.
- Stage 4 (expand + decompose, after the conflict check):
  `failure_reason="ext_breaks_pass_to_pass"`, report in
  `agent_artifacts/pass_to_pass.json`. Controlled by
  `ControllerConfig.check_pass_to_pass` ← `--no-full-suite-check`.
- Stage 5 `verify_task`: every feature gets `pass_to_pass` in
  verification.json — always the touched-files scope (noop PASSED →
  oracle FAILED, free), plus the full suite when `check_full_suite`. A
  regression sets `verdict=False`, `failure="breaks_pass_to_pass"`;
  summary gains `features_breaking_pass_to_pass`. Combine reports
  `failure_reason="feature_breaks_pass_to_pass"`.
- `combined_breaks_base_suite` now **gates** `verified` (was label-only),
  and excludes every feature's expected_tests (tests a tests.patch
  intentionally updates still carry old assertions in that run).

**3. Private-helper tests** (`validate/patch_lint.py`, prompts)
- `find_private_test_refs(feature_patch, tests_patch)`: `_`-prefixed
  names *introduced* on added definition lines of feature.patch (def /
  class / fn / func / function / const|let|var / `self.`|`this.` attr /
  module attr; dunders and names on context/removed lines excluded) that
  appear on non-comment added lines of tests.patch (tests' own same-named
  helpers excluded). Flags the 8 features listed above.
- Enforced twice: in-container `validate_feature.sh` step 1b (bash twin,
  so the agent self-corrects before submit) and externally right after
  patch extraction + again after refinement →
  `failure_reason="tests_pin_private_names"` with the names in
  `failure_detail` (now forwarded to the controller).
- Test Contract (§5.1, expand + decompose): rule 5 "public surface only".

**4. Contradictions** (`generate/combined.py`, `controller.py`, `pipeline.py`)
- (a) Combine prompt: "Do NOT game the tests" + an explicit
  `CONTRADICTION: feature<A> vs feature<B>` escape hatch (§5.7).
- (b) `find_test_gaming(combined, feature_patches)`: added `__eq__`/`__ne__`,
  `impl PartialEq/PartialOrd`, Go `Equal()`, JS `valueOf`/`toPrimitive`,
  builtin subclasses (`class X(str)`, `extends Date`, …) not present in any
  feature.patch. Runs before verification → `combined_test_gaming`
  (candidate kept, `test_gaming_reject.json`). Flags exactly flake8 1985,
  arrow 1184, sqlfluff 7793 of the 70 shipped combined.patch files.
- (c) Stage 5 drop loop: `combined_test_gaming`,
  `combined_declared_contradiction`, `feature_breaks_pass_to_pass` and
  `combined_*_after_strong_retry` are contradiction-class. Gaming /
  declared contradictions skip the strong-model retry.
  `choose_feature_to_drop` picks the newest implicated non-seed feature
  (later features were generated *against* earlier ones; feature1 is the
  real PR); `drop_feature` moves it to
  `stage5_combine/dropped_features/task<N>/feature<K>/` with
  `drop_reason.json` and the remaining ≥ 2 features are re-combined.
  `--max-feature-drops` (default 2). Feature ids may have gaps
  afterwards, as already happens after Stage-4 rejections.
- (d) `assess_quality` rubric gains verdict `"invalid"`: a pair is
  INVALID (never rich) when no merged tree satisfies both suites;
  conflicts must be coordinable (duplicate declarations / overlapping
  edits fine; contradictory required values not). Controller system
  prompt: datapoint condition 4 "coordinable"; hints must ask for
  overlapping work, never "a different value than feature N". Expand /
  decompose prompts: "Must be co-implementable with every existing
  feature".

Tests: `tests/test_feature_md_validation.py`, `tests/test_patch_lint.py`,
`tests/test_pass_to_pass.py`, `tests/test_combine_contradiction.py`
(33 tests, no Docker / LLM).

### Cost

Stage 4: +1 full-suite run per candidate that passes the conflict check,
+1 baseline per task per process (+1 re-run only when a regression is
seen). Stage 5: +N full-suite runs per task (baseline is reused).
`--no-full-suite-check` turns both off; the touched-files pass-to-pass
and every deterministic lint still run.

### Not yet covered / follow-ups

- `assess_quality`'s `"invalid"` verdict is advisory to the controller
  LLM; nothing prunes on it in Stage 4 (Stage 5's drop loop is the
  deterministic backstop).
- Private-name detection is diff-local: a test that patches a private
  helper that *already existed* in the base (flake8
  `config._find_config_file`) is not flagged.
- Contradiction detection is post-hoc (needs a combine attempt); a
  cheap Stage-4 "do the new tests contradict an existing feature's
  tests" check (run existing features' tests against the candidate
  merged with each conflicting feature) would save the combine cost.

---

## §6 Implementation order

1. Prompt rewrites §5.1, 5.2, 5.7, 5.8. Zero code; ship behind `--prompt-version v1.1` for A/B.
2. Deterministic fixes: 4.5b id-coverage, 5a subset, 3a hygiene, 4-prune on "trivial", **§5.9 grader extraction fix**. Pure Python — would catch 8/11 open-PR classes at zero extra cost.
3. Branch coverage 4.5c. One container run/feature.
4. Discrimination probe 4.5d. Language-aware AST stub; start with Python.
5. Critic 4.5e + refinement MSA 4.5f. Cost on top of 4.5d gaps only.
6. Re-derivation probe 4.5g. Ship **measurement-only** in v1.1; gate on it in v1.2 if the data warrants.

Ship 1 + 2 + 3-prune as the minimum viable v1.1.
