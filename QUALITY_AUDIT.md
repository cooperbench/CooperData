# CooperData Quality Audit

*Dataset audit, October 2026.*

**Scope.** Every task under `dataset/` (CooperBench format), audited for use as an RL training set with CooperBench as the held-out test set.

**RL setup assumed.** The policy sees `feature.md`, and its reward is the feature's hidden `tests.patch`. The gold `feature.patch` is not used for training.

## Summary

- **The raw set was too small.** The pipeline generated **368 feature pairs** (70 tasks, 251 features), short of a 500-pair target, and a large share of it was not usable as-is.
- **About 40% of it had reward-breaking problems.** An LLM audit using CooperBench's own spec-audit rubric flagged **100 of 243 features** (41%). Each problem changes the reward in one of three ways:
  - a correct solution would fail;
  - an incorrect solution would pass;
  - the feature contradicts a sibling feature.
- **After repair, 333 pairs remain** (68 tasks, 236 features). Three checks were run:
  - 90 features were repaired in place, without regenerating data;
  - 15 features and 2 tasks were removed in total.

## Dataset funnel

| Stage | Tasks | Features | Pairs | What changed |
|---|---:|---:|---:|---|
| Generated (`main`) | 70 | 251 | 368 | As promoted by the pipeline |
| A · gradeability | 69 | 243 | 352 | 8 features without testable behaviour dropped (1 task); 6 test suites rewritten; 11 task images rebuilt |
| B · spec/test alignment | 68 | 236 | 333 | 90 features repaired; 7 dropped (genuine contradictions or untestable); 1 more task removed |
| C · test strength | 68 | 236 | 333 | Measured only (mutation testing); no data changed |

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

**Decision.** Gold is not repaired, because RL does not train on it. It stays in the data as proof that each task is solvable. The pipeline fix adds a pass-to-pass check so that new data cannot ship this kind of bug.

### 5. Generation failures written into the dataset — *fixed in data*

**Problem.** Four specs were not specs:

- 3 consisted of the literal text `(auto-generated feature -- description generation failed: litellm.Timeout ...)`;
- 1 was a truncated LLM reasoning transcript that quoted the reference implementation.

**Fix.** All 4 were rewritten from the tests and gold, then validated like every other repair.

### 6. Test strength — *measured, not changed*

**Result.** Mutation testing generated 3,175 mutants, each a small change to a line gold adds to source code, and graded them with the current tests:

- the overall kill rate is 0.748;
- the per-feature median kill rate is 0.83;
- 22 features score below 0.5.

The weakest operator is deleting a `raise`: only 48% of those mutants are caught, so error paths are the least tested behaviour.

**Decision.** The surviving mutants were not triaged further; we assume the policy does not write adversarial code. The per-feature kill rates are kept and can be used to filter or weight samples.

### 7. Distribution gap to CooperBench — *open*

**Problem.** Four gaps remain:

- **Spec format.** A text classifier separates our specs from CooperBench's perfectly (AUC 1.0). Ours are issue-style with a one-line "Files to modify"; CooperBench uses a PR template (Description / Technical Background / Solution / Files Modified).
- **Task size.** Our tasks are smaller: 3.5 features per task on average, versus 6.6.
- **Patch size.** Our gold patches are smaller (median 24 changed lines, versus 43).
- **Conflict rate.** Our pairs conflict more often: 93.7% of pairs, versus 76.5%.

**Next.** Rewrite the specs into the CooperBench template, using the audited requirement list as a checklist. Also consider keeping some non-conflicting pairs.

## Current dataset

| Measure | CooperData (train) | CooperBench (test) |
|---|---:|---:|
| Repositories | 26 | 12 |
| Tasks (feature pools) | 68 | 30 |
| Features | 236 | 199 |
| **Feature pairs** | **333** | **652** |
| Pairs whose gold patches conflict | 312 (93.7%) | 499 (76.5%) |
| Features per task, mean (median) | 3.5 (3) | 6.6 (6) |
| Gold patch lines changed, median | 24 | 43 |
| Test patch lines, median | 56.5 | 85 |
| Test functions per feature, median | 3 | 4 |
| Spec length, median words | 200 | 269 |
| Largest repo's share of pairs | 20.7% (arrow) | 20.7% (jinja) |
| Mutation kill rate, per-feature median | 0.83 | not measured |

### By language

| Language | Features | Pairs | CooperBench pairs |
|---|---:|---:|---:|
| Python | 164 | 209 | 560 |
| Go | 43 | 50 | 22 |
| JS/TS | 21 | 67 | 25 |
| Rust | 8 | 7 | 45 |

### Features per task

| Features per task | Tasks | Pairs each |
|---:|---:|---:|
| 2 | 9 | 1 |
| 3 | 29 | 3 |
| 4 | 25 | 6 |
| 5 | 3 | 10 |
| 7 | 1 | 21 |
| 9 | 1 | 36 |

### Pairs per repository

| Repository | Tasks | Features | Pairs |
|---|---:|---:|---:|
| arrow | 15 | 52 | 69 |
| axios | 3 | 21 | 67 |
| flask | 6 | 22 | 30 |
| astroid | 4 | 16 | 24 |
| gin | 4 | 14 | 18 |
| cobra | 5 | 15 | 16 |
| pyparsing | 3 | 11 | 15 |
| flake8 | 3 | 10 | 12 |
| env | 2 | 7 | 11 |
| jinja | 2 | 7 | 9 |
| oauthlib | 2 | 7 | 9 |
| pygments | 2 | 7 | 9 |
| starlette | 2 | 6 | 6 |
| typeguard | 1 | 4 | 6 |
| anyhow | 2 | 5 | 4 |
| sqlparse | 2 | 5 | 4 |
| cantools, click, indicatif, roaring, sqlfluff, sqlglot, tweepy | 1 each | 3 each | 3 each |
| avro, trio, xpath | 1 each | 2 each | 1 each |

### Overlap with the test set

Two repositories also appear in CooperBench: click and jinja, though from different PRs. The nearest-neighbour spec similarity between any of our features and any CooperBench feature is at most 0.25 cosine, so there are no near-duplicates. For a fully clean held-out split, exclude those two repos' 12 pairs.

## Getting to 500 pairs

The gap is about **167 pairs**.

**Grow the task pools.** The number of pairs grows quadratically with pool size: a 5-feature task contributes 10 pairs, a 3-feature task only 3. Roughly 17–25 new tasks at 4–5 features each would close the gap. Two constraints:

- past runs promoted only about 30% of mined tasks;
- synthesis of the joint solution gets worse above about 6 features per task.

**Use the fixed pipeline.** New data should be generated with pipeline v1.5, which adds five gates:

- a gate on spec-generation failures;
- a pass-to-pass check on gold;
- a ban on tests of invented private helpers;
- rejection of hacked joint solutions;
- rejection of contradictory pairs.

The new data should then go through the same audit (checks A–C). The v1.5 changes have unit tests but have not yet been run end to end.

**Cost so far.** The audit has used about $420 of model usage: $213 for the judge (including the 30-feature pilot) and $209 for repairs.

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

## Where things are

| Location | Contents |
|---|---|
| `quality/check-a` | Gradeability re-grade, image fixes (`quality_reports/check_a/image_fixes/`), scripts |
| `quality/check-b` | Audited dataset (68 tasks / 236 features / 333 pairs), judge and repair tools, mutation testing; stacked on `check-a` |
| `claude/goofy-brahmagupta-d04542` | Pipeline v1.5 fixes, with unit tests and a `PIPELINE.md` entry |
| `scripts/quality/` | `judge_spec.py`, `fix_feature.py`, `apply_fixes.py`, `mutate.py`, `compare_distribution.py`, gradeability checkers |

Every repaired feature records its audit outcome under `quality_b` in its task's `verification.json`. Per-feature reports and diffs are kept locally under `quality_reports/` and are not committed.
