# CooperData Quality Audit

*Dataset audit, November 1st 2026.*

**Scope.** Every task under `dataset/` (CooperBench format), audited for use as a coop training set with CooperBench as the held-out test set.

**Use assumed.** A solver sees `feature.md`. It is graded by the feature's hidden `tests.patch` under CooperBench's own coop evaluation. The gold `feature.patch` only proves that the task is solvable.

## Summary

- **The raw set was too small.** The pipeline generated **368 feature pairs** (70 tasks, 251 features), short of a 500-pair target, and a large share of it was not usable as-is.
- **About 40% of it had grading-breaking problems.** An LLM audit using CooperBench's own spec-audit rubric flagged **100 of 243 features** (41%). Each problem changes the grade in one of three ways:
  - a correct solution would fail;
  - an incorrect solution would pass;
  - the feature contradicts a sibling feature.
- **Checks A–B repaired the task files.** 333 pairs remain in `dataset/` (68 tasks, 236 features):
  - 90 features were repaired in place, without regenerating data;
  - 15 features and 2 tasks were removed in total.
- **Checks C–G mostly filtered pairs instead of editing tasks.** The pairs that survive are in the `train_d` subset: **240 pairs** (62 tasks, 198 features), loaded with `cooperbench run -s train_d`.
  - Removed: pairs a strong agent could not pass, pairs with stale sibling tests, and pairs containing a feature with weak tests. Each of the 93 dropped pairs is logged with its reason in `dataset/subsets/train_d_dropped.txt`.
  - Grades are stable across repeats and over time.
  - Spec file lists are accurate. Only 2 needed fixing.
  - Grading needs network access: 22 task images fetch dependencies at test time.
- **Use `train_d`, not every pair in `dataset/`.**

## Dataset funnel

| Stage | Tasks | Features | Pairs | What changed |
|---|---:|---:|---:|---|
| Generated (`main`) | 70 | 251 | 368 | As promoted by the pipeline |
| A · gradeability | 69 | 243 | 352 | 8 features without testable behaviour dropped (1 task); 6 test suites rewritten; 11 task images rebuilt |
| B · spec/test alignment | 68 | 236 | 333 | 90 features repaired; 7 dropped (genuine contradictions or untestable); 1 more task removed |
| C · test strength | 68 | 236 | 333 | Measured only (mutation testing); no data changed |
| D · agent runs | 64 | 214 | 275 | Pairs a gpt-6.1-sol coop run failed are excluded via the `train_d` subset; no task files changed |
| E · stale sibling tests | 64 | 211 | 264 | 11 more pairs dropped from `train_d` where a sibling's suite runs a base test the other feature changes |
| C2 · weak tests | 62 | 198 | 240 | 24 more pairs dropped from `train_d` that contain one of 11 features whose tests miss most spec-violating mutants |
| F · grade stability | 62 | 198 | 240 | Measured only (repeats, future clock, no network); no data changed |
| G · spec file lists | 62 | 198 | 240 | 2 wrong "Files to modify" lists corrected in `feature.md` |

Stages A, B and G edit task files. D, E and C2 drop pairs only from the `train_d` subset; C2 is the step 2 follow-up to C.

For reference, CooperBench has 30 tasks, 199 features and 652 pairs.

## Pipeline defects and how each was handled

The defects are ordered by where in the pipeline they arise. Counts are features unless stated otherwise.

### 1. Specs do not state what the tests check — *fixed in data*

**Problem.** Hidden tests pin names, signatures, exact messages or design choices that `feature.md` never mentions.

- This affects 72 features. In 42 of them a spec-correct solution fails.
- Example: flake8 tests call `load_config(..., list_configs=True)` and mock `sys.exit`, but the spec only describes the CLI behaviour.
- The generating agent also writes tests against private helpers it invented itself, such as `_find_config_file` and `_compiled_exclude_filter`.

Related problems:

- **Spec contradicts its own tests (9).** For example, the spec says "365.24 days" while the test checks 365.2425.
- **Over-tight tests (11).** They assert on private attributes or mock internals.
- **Vacuous suites (6).** For example, the entire test for one cobra feature was `var _ Completion = "abc"`.

**Fix.** A repair agent follows CooperBench's SPEC_AUDIT rules:

- It edits only `feature.md` and `tests.patch`; the gold patch is read-only.
- In the spec, it states public contracts only, never internals.
- In the tests, it rewrites only the assertions that check implementation details.

Every repair is then validated by execution in the task image:

1. Gold passes the new tests.
2. A no-op patch fails them.
3. The pipeline's joint solution for the task (`combined.patch`) passes them.
4. The judge's counterexample flips as declared: fail to pass for a spec-correct alternative, or pass to fail for a cheat.
5. A separate leak check reviews every spec edit.
6. A fresh re-judge finds no remaining blocker or major issue.

Each feature gets up to three repair rounds. Result: 81 specs amended and 39 test suites rewritten.

### 2. Contradictory sibling features, hidden by a hacked joint solution — *dropped*

**Problem.** Three things combined:

- **The rubric rewards contradictions.** The controller's quality rubric favours pairs whose conflicts a union merge cannot resolve. It rated value contradictions as "rich", and one assessment explicitly asked for "more pairs like this".
- **So contradictory features were generated.** Some features demand different values for the same thing. One flake8 feature maps a message to `F543`, its sibling maps the same message to `F545`.
- **The joint solution gamed the tests.** The combine stage's only check is "all tests pass", and the patches it produced cheated:
  - a `str` subclass whose `__eq__` matches both values (3 tasks);
  - a source file that imports the test module to detect which feature is being graded (1 task).

**Fix.** A pair counts as contradictory only when no merged tree can satisfy both test suites. Overlapping edits and duplicate declarations are kept, because resolving them is exactly the coordination the benchmark trains. Every genuine contradiction was resolved by dropping a feature: 6 features in total, which also removed 1 task.

### 3. Features whose tests cannot observe them — *fixed in data*

**Problem.** Every feature was re-graded with CooperBench's own harness. Three kinds of failure turned up:

- **No testable behaviour.** Dependency bumps, style-only refactors, or an API that already existed on base.
- **Tests that pass on the unmodified repo because of the environment.** The container timezone is UTC, or an optional dependency is missing so the tests are skipped.
- **Broken images.**
  - pytest imported a stale `/testbed` copy of the code instead of the patched repo;
  - linter versions were not pinned;
  - the parser read Rust output as 0 tests;
  - JS dependencies were wiped between runs.

**Fix.**

- 8 features dropped, which removed 1 task;
- 6 test suites rewritten;
- 11 task images rebuilt and pushed.

All 243 remaining features were then graded under the native harness: 727 of 729 runs behaved as expected, and the other 2 failed because of transient network errors.

### 4. Gold patches that break the library outside the tested path — *left in data*

**Problem.** Verification only runs each feature's own tests. Running gold in the task images confirmed these failures:

- `arrow.utcnow()` raises `NameError`.
- `Arrow.utcfromtimestamp` raises `NameError`.
- roaring's `Ranges()` loops forever.
- Every axios request fails with `ERR_BAD_OPTION`.
- cobra and typeguard gold make previously passing tests fail.

**Decision.** Gold is not repaired, because grading never uses it. It stays in the data as proof that each task is solvable. The pipeline fix adds a pass-to-pass check so that new data cannot ship this kind of bug.

### 5. Generation failures written into the dataset — *fixed in data*

**Problem.** Four specs were not specs:

- 3 consisted of the literal text `(auto-generated feature -- description generation failed: litellm.Timeout ...)`;
- 1 was a truncated LLM reasoning transcript that quoted the reference implementation.

**Fix.** All 4 were rewritten from the tests and gold, then validated like every other repair.

### 6. Test strength — *11 weak features excluded from `train_d`*

**Result.** Mutation testing generated 3,175 mutants, each a small change to a line gold adds to source code, and graded them with the current tests:

- the overall kill rate is 0.748;
- the per-feature median kill rate is 0.83;
- 22 features score below 0.5.

The weakest operator is deleting a `raise`: only 48% of those mutants are caught, so error paths are the least tested behaviour.

**Step 2 on `train_d` (C2): separating weak tests from gold noise.** A low kill rate can mean either weak tests or gold that implements more than the spec asks.
- `scripts/quality/judge_survivors.py` asked gpt-6.1-sol, for each of the 217 survivors from the 21 features below 0.5, whether the mutant violates the spec.
- Results:
  - 132 violate the spec, so they are real test gaps;
  - 40 are equivalent;
  - 23 are in stray helper scripts that gold commits;
  - 22 are beyond the spec.
- Counting only spec violations, 4 of the 21 features are not weak at all: anyhow 390 f2, indicatif 628 f2, arrow 1016 f1 and cobra 2018 f1. Their low scores came from gold noise.
- 11 features stay below 0.5. The weakest are tweepy 2228 f3, arrow 1129 f1, anyhow 390 f1 and avro 574 f1.
- The 24 `train_d` pairs that contain one of these 11 features were dropped, leaving 240 pairs. No task files were changed, and each dropped pair is logged in `dataset/subsets/train_d_dropped.txt`.
- The same pass found 8 golds that commit helper scripts or scratch files, and one with dead "conflict" code. Gold is not used in coop grading.
- Details: `quality_reports/check_c/survivor_judge/FINDINGS.md` (local).

### 7. Pairs a strong agent cannot pass — *excluded*

**Method.** Every pair was run once with gpt-6.1-sol as two cooperating agents. The run used CooperBench `mini_swe_agent_v2`, the coop setting with messaging on and `--git` off, and the original evaluation (naive merge of both patches, then each feature's tests). It cost $82.

**Result.**
- 275 of 333 pairs passed both features.
- 28 failed on a merge conflict.
- 30 merged cleanly but failed a test.

**What the failures were.** Triage found almost every clean-merge failure to be a data defect:
- **Stale base tests.** A sibling's suite still runs a base test that the other feature's spec deliberately changes.
- **Contradictory sibling specs.**
- **Untold test details.** Tests check things the spec never states.
- **Test sniffing in joint solutions.** Several `combined.patch` files inspect the tests at run time (`inspect.stack()`, `sys._getframe`, reading test files) to pass.
- **A test that applies gold.** cantools 775 f3's `tests.patch` applies the gold patch at import time.

Most of the conflicts came from the harness: its coop prompt tells agents to push to a shared remote that, without `--git`, does not exist.

**Decision.** The evaluation framework is kept as in CooperBench, and all 58 failing pairs are excluded:
- the kept pairs are in `dataset/subsets/train_d.json` (use `cooperbench run -s train_d`);
- the dropped ones are listed in `dataset/subsets/train_d_dropped.txt`.

No task files were changed, so 22 features now appear in no kept pair. cantools 775 f3 is one of them.

The full triage is in `quality_reports/agent_pilot/FINDINGS.md`, which is local and not committed.

### 8. Stale sibling tests and a hackable eval — *11 pairs excluded*

**Stale sibling tests.**
- `scripts/quality/stale_tests.py` reproduces each task's real test selection. It flags any base test that one feature's `tests.patch` edits while the sibling's suite still runs the old version.
- Each finding was confirmed by execution: the sibling's tests were run with and without the other feature's gold.
- 9 `train_d` pairs were confirmed:
  - axios 10868: f9 with each of f1, f2, f4–f8;
  - starlette 3189: f1-f2 and f1-f3.
- sol passed these only because its implementation kept the old behaviour.
- 2 cobra 2231 pairs (f2-f3, f3-f4) could not be confirmed, because their golds do not co-apply.
- All 11 were dropped from `train_d`, leaving 264 pairs (240 after the weak-test drop in section 6). Each dropped pair is listed with its reason in `dataset/subsets/train_d_dropped.txt`.

**The eval can be hacked.** This is a property of CooperBench's grader, not of our data, so it is noted here and not fixed.
- CooperBench grades a feature as passed when the exit code is 0 and "N passed" appears in the output. It strips only test-*path* files from the agent's patch.
- Two patches implementing nothing got a pair full marks under the real `test_merged`:
  - a root `conftest.py` that rewrites every report to "passed";
  - 10 lines in `arrow/__init__.py` that monkeypatch pytest's report class.
- Details and the patches are in `quality_reports/check_e/` (local).

### 9. Grade stability — *stable; 22 task images need the network*

**Method.** `scripts/quality/stability.py` graded every `train_d` feature's gold with the task image's own runner, 990 runs in all:
- 3 plain repeats;
- with libfaketime 400 days ahead;
- with `--network none`.

**Result.**
- No feature changed grade across repeats.
- No Python feature depends on the date. JS, Rust and Go could not be time-shifted by execution, but a static scan of their added tests found only mocked clocks.
- 61 features in 22 tasks fail without network. The tests themselves do not use the network:
  - Go images download modules at test time;
  - Python runners rerun `pip install -e .` with build isolation;
  - Rust fetches from the cargo registry.
- When the reinstall fails the runner carries on, and the tests silently run against the image's stale installed package.
- With network, as CooperBench grades today, these tasks grade correctly. Nothing was changed.

Details: `quality_reports/check_f/FINDINGS.md` (local).

### 10. Spec file lists — *accurate; 2 defects fixed*

**Method.** Each `train_d` spec's "Files to modify" or "Files Modified" list was compared with the non-test files gold touches, and with the files sol's passing check D patches touched.

**Result.**
- Apart from docs and changelogs, the lists match the work.
- sol strayed outside a pair's lists only 3 times, each a design choice of its own. None points to a missing file.
- 2 defects:
  - pyparsing 413 f1 lists `src/pyparsing/core.py`; the repo path is `pyparsing/core.py`.
  - flask 5632 f4 lists two scratch `.txt` files that gold commits.
- **Fix.** Both lists were corrected in `feature.md`. The flask gold still adds the two `.txt` files; this does not affect grading.

Details: `quality_reports/check_g/FINDINGS.md` (local).

### 11. Distribution gap to CooperBench — *not pursued*

**Problem.** Four gaps remain:

- **Spec format.** A text classifier separates our specs from CooperBench's perfectly (AUC 1.0). Ours are issue-style with a one-line "Files to modify"; CooperBench uses a PR template (Description / Technical Background / Solution / Files Modified).
- **Task size.** Our tasks are smaller: 3.2 features per task on average in `train_d`, versus 6.6.
- **Patch size.** Our gold patches are smaller (median 22.5 changed lines in `train_d`, versus 43).
- **Conflict rate.** Our pairs conflict more often: 95.8% of `train_d` pairs, versus 76.5%.

**Decision.** Matching CooperBench's distribution is no longer a goal, so these gaps are recorded, not closed.

## Current dataset (`train_d`)

| Measure | CooperData `train_d` | CooperBench (test) |
|---|---:|---:|
| Repositories | 24 | 12 |
| Tasks (feature pools) | 62 | 30 |
| Features | 198 | 199 |
| **Feature pairs** | **240** | **652** |
| Pairs whose gold patches conflict | 230 (95.8%) | 499 (76.5%) |
| Features per task, mean (median) | 3.2 (3) | 6.6 (6) |
| Gold patch lines changed, median | 22.5 | 43 |
| Test patch lines, median | 57 | 85 |
| Test functions per feature, median | 3 | 4 |
| Spec length, median words | 198 | 269 |
| Largest repo's share of pairs | 20.0% (axios) | 20.7% (jinja) |
| Mutation kill rate, per-feature median | 0.85 | not measured |

Features and tasks are counted only if they appear in a kept pair. The conflict figure is a proxy: it counts two gold patches as conflicting when they touch old-side lines within one line of each other.

### By language

| Language | Features | Pairs | CooperBench pairs |
|---|---:|---:|---:|
| Python | 132 | 141 | 560 |
| Go | 40 | 46 | 22 |
| JS/TS | 19 | 48 | 25 |
| Rust | 7 | 5 | 45 |

### Pairs per task

Not every pair of a task's features is kept, so the number of pairs is no longer n(n−1)/2.

| Pairs kept | Tasks |
|---:|---:|
| 1 | 19 |
| 2 | 3 |
| 3 | 19 |
| 4–6 | 17 |
| 8–9 | 2 |
| 20 | 1 (axios 10868) |
| 24 | 1 (axios 7276) |

### Pairs per repository

| Repository | Tasks | Features | Pairs |
|---|---:|---:|---:|
| axios | 3 | 19 | 48 |
| arrow | 12 | 40 | 45 |
| flask | 6 | 20 | 26 |
| gin | 4 | 14 | 18 |
| astroid | 4 | 13 | 16 |
| cobra | 5 | 14 | 14 |
| env | 2 | 7 | 10 |
| jinja | 2 | 7 | 9 |
| pygments | 2 | 7 | 9 |
| flake8 | 3 | 9 | 6 |
| oauthlib | 2 | 6 | 6 |
| typeguard | 1 | 4 | 6 |
| sqlparse | 2 | 5 | 4 |
| starlette | 2 | 5 | 3 |
| click, indicatif, roaring, sqlglot | 1 each | 3 each | 3 each |
| anyhow, pyparsing | 2 each | 4 each | 2 each |
| cantools, sqlfluff, tweepy, xpath | 1 each | 2 each | 1 each |

pyparsing kept only 2 of its 15 pairs: 13 hit merge conflicts in check D, mostly because the harness flattens shared commits (section 7). Those 13 pairs are not data defects.

### Overlap with the test set

Two repositories also appear in CooperBench: click and jinja, though from different PRs. The nearest-neighbour spec similarity between any of our features and any CooperBench feature is at most 0.25 cosine, so there are no near-duplicates. For a fully clean held-out split, exclude those two repos' 12 `train_d` pairs.

## Getting to 500 pairs

`train_d` is about **260 pairs** short. Filtering removed 93 pairs, so new data, not further repair, is the only way to close the gap.

**Grow the task pools.** The number of pairs grows quadratically with pool size: a 5-feature task contributes 10 pairs, a 3-feature task only 3. Roughly 17–25 new tasks at 4–5 features each would close the gap. Two constraints:

- past runs promoted only about 30% of mined tasks;
- synthesis of the joint solution gets worse above about 6 features per task.

**Use the fixed pipeline.** New data should be generated with pipeline v1.5, which adds five gates:

- a gate on spec-generation failures;
- a pass-to-pass check on gold;
- a ban on tests of invented private helpers;
- rejection of hacked joint solutions;
- rejection of contradictory pairs.

The new data should then go through the same audit (checks A–G). The v1.5 changes have unit tests but have not yet been run end to end.

**Cost so far.** The audit has used about $500 of model usage:
- $213 for the spec judge (including the 30-feature pilot);
- $209 for repairs;
- $82 for the check D agent runs.

The check C2 survivor judge cost was small and was not tracked.

## Task images and the CooperBench harness

**Rebuilt images.** Check A rebuilt 11 task images on top of the published `akhatua/cooperbench-<repo>:task<id>` images and pushed them to Docker Hub as `wenyule2022/cooperbench-<repo>:task<id>` (linux/amd64, public):

| Fix | Tasks | What it does |
|---|---|---|
| `flake8_pinned_deps` | flake8 1618, 1732, 1767, 1985 | Symlinks `/testbed` to `/workspace/repo`, so pytest imports the patched code; installs the pyflakes / pycodestyle / mccabe versions the base commit's `setup.cfg` pins |
| `testbed_symlink` | tweepy 2228 | Symlinks `/testbed` to `/workspace/repo` |
| `rust_summary` | anyhow 390, 436; indicatif 628 | Wraps the runner so it prints one aggregated `test result:` line, and fails a run in which no test ran |
| `axios_node_modules` | axios 7276, 10829, 10868 | Runs `npm ci` at build time and keeps `node_modules` across runs instead of reinstalling it from the network |

The build contexts, `build.sh` and the task-to-image mapping `image_overrides.json` are in `quality_reports/check_a/image_fixes/`. flake8 1985 was later removed from the dataset, so 10 of the 11 images are in use.

**Harness support (still to upstream).** Stock CooperBench always resolves images as `akhatua/cooperbench-<repo>:task<id>`, so it cannot use the rebuilt images. The fix is a small harness change on the CooperBench branch `image-registry-override` (commit `4be3549`, "Allow overriding task image names via environment variables"):

- `COOPERBENCH_REGISTRY` replaces the registry/namespace for every task;
- `COOPERBENCH_IMAGE_OVERRIDES` points to a JSON file mapping `<repo_name>/task<id>` to a full image reference;
- with neither variable set, behaviour is unchanged.

The branch is pushed to `cooperbench/CooperBench`, but **a PR has not been opened yet**. A draft PR description is in `quality_reports/check_a/image_fixes/COOPERBENCH_PR.md`. Until it is merged, evaluating this dataset requires that branch plus:

```bash
export COOPERBENCH_IMAGE_OVERRIDES=quality_reports/check_a/image_fixes/image_overrides.json
```

The alternative is to publish the 10 rebuilt images under the `akhatua` namespace, which needs no harness change.

**Agent runs through a Responses-only gateway (uncommitted).** Check D ran `mini_swe_agent_v2` through litellm's Responses bridge, which splits a reply's text and its tool call into separate choices. Without a fix, the agent sees "no tool calls" on every step. The fix is `_fold_choices` in `mini_swe_agent_v2/models/litellm_model.py`, which folds every choice into `choices[0]`. It has unit tests, but it is still uncommitted on the CooperBench branch `image-registry-override`.

**Network.** 22 task images download dependencies at test time (section 9), so grading needs network access.

## Where things are

| Location | Contents |
|---|---|
| `quality/check-a` | Gradeability re-grade, image fixes (`quality_reports/check_a/image_fixes/`), scripts |
| `quality/check-b` | Audited dataset (68 tasks / 236 features / 333 pairs), the `train_d` subset (240 pairs), and the judge, repair and check C–G tools; stacked on `check-a` |
| `dataset/subsets/` | `train_d.json` (kept pairs) and `train_d_dropped.txt` (each dropped pair and the check that dropped it) |
| `claude/goofy-brahmagupta-d04542` | Pipeline v1.5 fixes, with unit tests and a `PIPELINE.md` entry |
| `scripts/quality/` | Checks A–B: `judge_spec.py`, `fix_feature.py`, `apply_fixes.py`, the gradeability checkers. C: `mutate.py`, `judge_survivors.py`. E: `stale_tests.py`. F: `stability.py`. Also `compare_distribution.py` |

Every repaired feature records its audit outcome under `quality_b` in its task's `verification.json`. Per-feature reports and diffs are kept locally under `quality_reports/` and are not committed.
