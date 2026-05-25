"""Per-PR ranker — entanglement + LLM richness scores.

The pipeline's existing filter is a binary gate. With ``--max-pulls`` raised
to thousands and ``--target-candidates`` interleaved with filter, we end up
with 50-500 candidates per repo. Generation is expensive (~$1-2/task),
so we want to *rank* candidates before spending generation budget, not just
take them in arbitrary order.

Two scores per PR:

  1. **Entanglement** (deterministic): fraction of *other* candidate PRs in
     the same repo whose patch touches an overlapping (file, line range).
     High entanglement = touches a region multiple PRs co-modify = good
     candidate for the conflict gate downstream. No LLM cost.

  2. **Richness** (single LLM call per PR): few-shot prompt over the PR's
     title/body/feature_patch/test_patch returning a JSON verdict with
     a 0-10 score, a category label, and a one-line justification. Caches
     per (repo, pull_number) so re-runs are free.

Combined score = weighted sum. Default weights tuned in §test (see
``logs/manual/rank_calibration/``); pass ``--weights`` to override.

Usage::

    # Rank candidates produced by stage_filter
    python -m cooperdata.generation.ingest.rank \\
        --candidates logs/pipeline_runs/flask_task/stage2_filter/candidates.jsonl \\
        --out        logs/pipeline_runs/flask_task/stage2_5_rank/ranked.jsonl

    # Ground-truth eval: how well does the ranker predict promoted PRs?
    python -m cooperdata.generation.ingest.rank eval \\
        --ranked logs/pipeline_runs/flask_task/stage2_5_rank/ranked.jsonl \\
        --known-good 5526,5797,5917
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Entanglement scorer (deterministic)
# ---------------------------------------------------------------------------

_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_FILE_HEADER_RE = re.compile(r"^\+\+\+ b/(.+)$", re.MULTILINE)

# Files that should NOT contribute to entanglement — they're touched by
# dep bumps, version bumps, CI tweaks, and most feature PRs alike, so they
# inflate co-modification scores without signaling real code overlap.
_METADATA_PATH_PATTERNS = (
    # Lockfiles + package manifests
    "Cargo.toml", "Cargo.lock",
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt",
    "go.mod", "go.sum",
    "Gemfile", "Gemfile.lock",
    # CI / workflows
    ".github/", ".circleci/", ".travis.yml", "azure-pipelines.yml",
    # Build / tooling configs
    "Makefile", "build.rs", "tox.ini", ".pre-commit-config.yaml",
    ".gitignore", ".gitattributes",
    # Changelog / docs
    "CHANGELOG.md", "CHANGES.rst", "CHANGES.md", "HISTORY.md",
    "README.md", "README.rst",
)


def _is_metadata_path(path: str) -> bool:
    """True if this file is a metadata/config file that shouldn't count
    toward entanglement (would otherwise inflate dep-bump PRs)."""
    if not path:
        return True
    # Strip leading directories — match basename and known prefixes
    base = path.split("/")[-1]
    for pat in _METADATA_PATH_PATTERNS:
        if pat.endswith("/"):
            if path.startswith(pat) or f"/{pat}" in path:
                return True
        elif base == pat or path.endswith(f"/{pat}"):
            return True
    # docs/, doc/ directories
    if path.startswith("docs/") or path.startswith("doc/"):
        return True
    return False


@dataclass
class PatchHunk:
    """A single (file, line_range) touched by a patch."""
    path: str
    start: int  # in the post-image (right side of diff)
    length: int

    @property
    def end(self) -> int:
        return self.start + max(self.length, 1)


def extract_hunks(patch: str) -> list[PatchHunk]:
    """Extract (file, line_range) tuples from a unified diff.

    Uses the post-image (+++ b/<path>, @@ ... +start,length @@). Files
    added in this patch (start=0) are included with length=0 so they
    still register as "this file is touched".
    """
    hunks: list[PatchHunk] = []
    current_path: str | None = None
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            current_path = line[len("+++ b/"):].strip()
            if current_path == "/dev/null":
                current_path = None
            continue
        if line.startswith("@@") and current_path is not None:
            if _is_metadata_path(current_path):
                # Skip hunks in config/metadata/doc files for entanglement
                continue
            m = _HUNK_HEADER_RE.match(line)
            if not m:
                continue
            post_start = int(m.group(3))
            post_len = int(m.group(4) or "1")
            hunks.append(PatchHunk(
                path=current_path,
                start=post_start,
                length=post_len,
            ))
    return hunks


def _hunks_overlap(a: PatchHunk, b: PatchHunk, tolerance: int = 5) -> bool:
    """Two hunks overlap if same file and their line ranges intersect
    (with ``tolerance`` lines of slop on either side — picks up
    co-modifications of adjacent regions)."""
    if a.path != b.path:
        return False
    return not (a.end + tolerance < b.start or b.end + tolerance < a.start)


def entanglement_score(
    target_hunks: list[PatchHunk],
    corpus_hunks: list[list[PatchHunk]],
) -> tuple[float, int]:
    """Fraction of other PRs in ``corpus_hunks`` that have *any* hunk
    overlapping *any* of the target PR's hunks.

    Returns (fraction, n_overlapping_prs).
    """
    if not corpus_hunks:
        return 0.0, 0
    n_overlap = 0
    for other in corpus_hunks:
        if other is target_hunks:
            continue
        if any(_hunks_overlap(a, b) for a in target_hunks for b in other):
            n_overlap += 1
    denom = max(1, len(corpus_hunks) - 1)  # exclude self
    return n_overlap / denom, n_overlap


def compute_entanglement_scores(
    candidates: list[dict],
) -> list[tuple[float, int]]:
    """Score every candidate against the others in the same corpus.

    Returns a list of (fraction, n_overlapping_prs) in the same order as
    the input. O(N²) in candidates × avg-hunks-per-patch — fine for N≤1000.
    """
    all_hunks: list[list[PatchHunk]] = [
        extract_hunks(c.get("patch", "")) for c in candidates
    ]
    scores: list[tuple[float, int]] = []
    for i, hunks in enumerate(all_hunks):
        if not hunks:
            scores.append((0.0, 0))
            continue
        scores.append(entanglement_score(hunks, all_hunks))
    return scores


# ---------------------------------------------------------------------------
# LLM richness scorer (one call per PR, cached)
# ---------------------------------------------------------------------------

RICHNESS_SYSTEM_PROMPT = """You are scoring a GitHub PR as a *seed* for a multi-feature coding-agent benchmark.

A *good* seed PR is one we can grow into a task with 3-5 interlocking feature variants (each with rigorous tests) that touch overlapping code regions. From the seed alone we extract the agent's *first* feature; we then ask another agent to invent additional features that conflict with the first.

Score the PR 0-10 on overall seed quality and assign a category. Then state why in one sentence.

## Categories (pick exactly one)

- `new_public_api` — adds new public functions/methods/classes. Usually high-value: the new surface gives downstream features hooks to extend.
- `add_param_or_option` — extends an existing public function or config with a new optional parameter. High-value; siblings can vary the parameter.
- `new_config_knob` — adds a config setting / feature flag / env var that changes observable behaviour. High-value if it has non-trivial branches.
- `behaviour_change` — modifies the observable behaviour of an existing public surface (output format, edge-case handling, ordering). Medium-high; depends on whether the change is rich.
- `bugfix_with_test` — fixes a specific bug, with a regression test. Medium; richer bugs (multiple branches, nuanced spec) score higher.
- `error_path` — new exception class, validation, or error-handling branch. Medium; size depends on observable breadth.
- `refactor_behaviour_preserving` — pure refactor; tests assert preserved behaviour. **LOW** value: tests can pass against the unrefactored code too, so noop_is_valid fails.
- `internal_only` — touches only private helpers; no public surface change. Low.
- `dep_or_chore` — version bump, lint fix, CI tweak. Very low.
- `docs_or_typo` — comment/doc change. Very low. Should rarely pass the filter, but flag if it slipped through.
- `test_only` — only test files changed (no feature). Reject.
- `multi_concern` — several unrelated changes bundled. Medium; can still seed if one concern dominates.

## Score rubric

  9-10: Adds new public surface OR new config knob with multiple observable branches; tests pin behaviour against each branch; size is moderate (50-300 line feature, 30-150 line test).
  7-8 : Adds new public surface OR meaningful behaviour change; tests are non-trivial (not just type checks); single feature concern.
  5-6 : Behaviour change OR rich bugfix with a single observable branch; tests are present but thin.
  3-4 : Pure refactor that *happens* to preserve behaviour, OR feature with tautological tests (assert imports, types, default round-trips).
  1-2 : Internal-only changes with tests that don't exercise observable behaviour.
  0   : Test-only, docs-only, dep bumps, or any PR where the patch's observable effect can't be specified.

## Output (JSON, no prose)

{
  "score": <int 0-10>,
  "category": "<one of the labels above>",
  "introduces_new_public_surface": <bool>,
  "has_observable_branches": <bool>,
  "tests_appear_rigorous": <bool>,
  "is_behaviour_preserving_refactor": <bool>,
  "justification": "<one sentence, <=30 words>"
}

Be strict. The default category should be `bugfix_with_test` (most PRs are bugfixes). Reserve 9-10 for clearly rich features."""


def _parse_json_lenient(content: str) -> dict | None:
    """Parse JSON robustly: tolerate code fences, leading prose, trailing prose,
    truncated final brace, and minor formatting drift Gemini sometimes adds."""
    if not content:
        return None
    s = content.strip()
    # Strip code fence
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*\n", "", s)
        if s.endswith("```"):
            s = s[: -3]
        s = s.strip()
    # Plain parse
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    # Locate the first { and the last } and try the slice
    lo = s.find("{")
    hi = s.rfind("}")
    if lo != -1 and hi != -1 and hi > lo:
        try:
            return json.loads(s[lo : hi + 1])
        except json.JSONDecodeError:
            pass
    # Maybe truncated mid-value — try appending closing }
    if lo != -1:
        candidate = s[lo:].rstrip(",\n ")
        for closing in ('"}', "}", '"]}'):
            try:
                return json.loads(candidate + closing)
            except json.JSONDecodeError:
                continue
    return None


def _truncate(text: str, max_lines: int, max_chars: int = 8000) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    if len(lines) > max_lines:
        head = lines[: max_lines * 2 // 3]
        tail = lines[-(max_lines // 3):]
        text = "\n".join(head) + "\n... (truncated) ...\n" + "\n".join(tail)
    if len(text) > max_chars:
        text = text[: max_chars * 2 // 3] + "\n... (truncated) ...\n" + text[-(max_chars // 3):]
    return text


def _build_richness_user_msg(inst: dict) -> str:
    title_body = (inst.get("problem_statement") or "").strip()
    patch = inst.get("patch", "")
    test_patch = inst.get("test_patch", "")
    patch_files = re.findall(r"^\+\+\+ b/(.+)$", patch, re.MULTILINE)
    test_files = re.findall(r"^\+\+\+ b/(.+)$", test_patch, re.MULTILINE)

    parts = []
    parts.append(f"## PR title and body\n\n{title_body or '(empty)'}")
    parts.append(f"## Files touched by feature patch\n\n{', '.join(patch_files) or '(none)'}")
    parts.append(f"## Files touched by test patch\n\n{', '.join(test_files) or '(none)'}")
    parts.append(
        f"## Feature patch ({len(patch.splitlines())} lines)\n\n"
        f"```diff\n{_truncate(patch, max_lines=200)}\n```"
    )
    parts.append(
        f"## Test patch ({len(test_patch.splitlines())} lines)\n\n"
        f"```diff\n{_truncate(test_patch, max_lines=120)}\n```"
    )
    return "\n\n".join(parts)


@dataclass
class RichnessVerdict:
    score: int
    category: str
    introduces_new_public_surface: bool
    has_observable_branches: bool
    tests_appear_rigorous: bool
    is_behaviour_preserving_refactor: bool
    justification: str
    error: str | None = None
    cost_usd: float = 0.0


def llm_richness_score(
    inst: dict,
    model: str = "gemini/gemini-3-flash-preview",
    timeout: int = 60,
) -> RichnessVerdict:
    """Score a single PR with one LLM call."""
    import litellm

    user_msg = _build_richness_user_msg(inst)
    try:
        response = litellm.completion(
            model=model,
            messages=[
                {"role": "system", "content": RICHNESS_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            # Gemini 3 strongly recommends temperature=1.0; we accept some
            # output variance — temperature-0 risks degraded reasoning and
            # JSON formatting glitches. Use a JSON schema to keep output
            # deterministic-shaped instead.
            temperature=1.0,
            max_tokens=1500,
            timeout=timeout,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        return RichnessVerdict(
            score=0,
            category="error",
            introduces_new_public_surface=False,
            has_observable_branches=False,
            tests_appear_rigorous=False,
            is_behaviour_preserving_refactor=False,
            justification="",
            error=str(exc)[:300],
        )

    content = response.choices[0].message.content or ""
    # Cost reporting via litellm if available
    cost = 0.0
    try:
        cost = float(getattr(response, "_hidden_params", {}).get("response_cost", 0.0) or 0.0)
    except Exception:
        cost = 0.0

    # Extract JSON (response_format={"type":"json_object"} should keep this clean)
    data = _parse_json_lenient(content)
    if data is None:
        return RichnessVerdict(
            score=0, category="parse_error",
            introduces_new_public_surface=False,
            has_observable_branches=False,
            tests_appear_rigorous=False,
            is_behaviour_preserving_refactor=False,
            justification="", error=f"non-JSON response: {content[:300]}",
            cost_usd=cost,
        )

    def _b(k: str) -> bool:
        v = data.get(k)
        return bool(v) if isinstance(v, bool) else str(v).lower() == "true"

    return RichnessVerdict(
        score=int(data.get("score", 0)),
        category=str(data.get("category", "unknown")),
        introduces_new_public_surface=_b("introduces_new_public_surface"),
        has_observable_branches=_b("has_observable_branches"),
        tests_appear_rigorous=_b("tests_appear_rigorous"),
        is_behaviour_preserving_refactor=_b("is_behaviour_preserving_refactor"),
        justification=str(data.get("justification", ""))[:300],
        cost_usd=cost,
    )


# ---------------------------------------------------------------------------
# Combined ranker
# ---------------------------------------------------------------------------

# Default weights — these get calibrated empirically; see §validation
RICH_CATEGORIES = frozenset({
    "new_public_api", "new_config_knob", "add_param_or_option",
})
DUD_CATEGORIES = frozenset({
    "dep_or_chore", "docs_or_typo", "refactor_behaviour_preserving",
    "internal_only", "test_only", "parse_error", "error", "skipped_budget",
})


DEFAULT_WEIGHTS = {
    "richness": 1.0,           # 0-10 raw score
    "entanglement": 3.0,       # 0-1 raw score, weighted higher because deterministic and high-signal
    "refactor_penalty": -4.0,  # subtract if category OR boolean flags refactor
    "dud_category_penalty": -5.0,  # heavy: dep/docs/internal-only push below anything substantive
    "no_new_surface_penalty": -1.0,  # subtract if NOT introduces_new_public_surface
}


def combined_score(
    richness: RichnessVerdict,
    ent_fraction: float,
    weights: dict | None = None,
) -> float:
    w = weights or DEFAULT_WEIGHTS
    score = w["richness"] * richness.score
    score += w["entanglement"] * ent_fraction * 10  # rescale 0-1 to 0-10 magnitude
    # Refactor penalty — either the explicit boolean OR the category label
    # qualifies (LLM sometimes sets category but not boolean, or vice versa)
    if (richness.is_behaviour_preserving_refactor
            or richness.category == "refactor_behaviour_preserving"):
        score += w["refactor_penalty"]
    # Hard dud categories: dep bumps, docs, internal-only, test-only, parse errors
    if richness.category in DUD_CATEGORIES and richness.category != "refactor_behaviour_preserving":
        score += w["dud_category_penalty"]
    if not richness.introduces_new_public_surface:
        score += w["no_new_surface_penalty"]
    return round(score, 3)


def _load_cache(cache_path: Path) -> dict[str, dict]:
    if not cache_path.exists():
        return {}
    try:
        return json.loads(cache_path.read_text())
    except Exception:
        return {}


def _save_cache(cache_path: Path, cache: dict[str, dict]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=2, default=str))


def rank_candidates(
    candidates: list[dict],
    model: str = "gemini/gemini-3-flash-preview",
    cache_path: Path | None = None,
    budget_usd: float = 100.0,
    weights: dict | None = None,
    progress_every: int = 5,
    concurrency: int = 8,
) -> list[dict]:
    """Score every candidate and return a list sorted by combined score (desc).

    Each item in the returned list is the original instance dict with an
    added ``rank`` block:
        {"entanglement_fraction": float, "entanglement_overlap_n": int,
         "richness": {..verdict fields..}, "combined_score": float,
         "rank_position": int}
    """
    if not candidates:
        return []

    # 1) entanglement (deterministic, all-at-once)
    t0 = time.time()
    ent = compute_entanglement_scores(candidates)
    logger.info("Entanglement: %d candidates scored in %.2fs",
                len(candidates), time.time() - t0)

    # 2) richness (LLM, cached, budget-bounded, concurrent)
    cache: dict[str, dict] = _load_cache(cache_path) if cache_path else {}
    cache_lock = __import__("threading").Lock()
    cost_lock = __import__("threading").Lock()
    counters = {"cost": 0.0, "cached": 0, "called": 0, "skipped": 0, "errors": 0}

    def _score_one(i: int, inst: dict) -> tuple[int, RichnessVerdict, float, int]:
        ent_frac, ent_n = ent[i]
        repo = inst.get("repo", "")
        pull = inst.get("pull_number")
        key = f"{repo}#{pull}"

        with cache_lock:
            cached_entry = cache.get(key)
        # Re-score if cache entry errored (parse_error / network / budget_skip)
        # — only accept cache hits with no error.
        cached_is_good = (
            cached_entry
            and "score" in cached_entry
            and not cached_entry.get("error")
            and cached_entry.get("category") not in ("parse_error", "error", "skipped_budget")
        )
        if cached_is_good:
            verdict = RichnessVerdict(
                **{k: v for k, v in cached_entry.items()
                   if k in RichnessVerdict.__dataclass_fields__}
            )
            with cost_lock:
                counters["cached"] += 1
            return i, verdict, ent_frac, ent_n

        with cost_lock:
            if counters["cost"] >= budget_usd:
                counters["skipped"] += 1
                return i, RichnessVerdict(
                    score=0, category="skipped_budget",
                    introduces_new_public_surface=False,
                    has_observable_branches=False,
                    tests_appear_rigorous=False,
                    is_behaviour_preserving_refactor=False,
                    justification="budget exceeded",
                    error="budget_exceeded",
                ), ent_frac, ent_n

        verdict = llm_richness_score(inst, model=model)
        with cost_lock:
            counters["cost"] += verdict.cost_usd
            counters["called"] += 1
            if verdict.error:
                counters["errors"] += 1

        if cache_path is not None:
            with cache_lock:
                cache[key] = asdict(verdict)
                _save_cache(cache_path, cache)

        return i, verdict, ent_frac, ent_n

    enriched: list[dict | None] = [None] * len(candidates)
    if concurrency > 1 and len(candidates) > 1:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(_score_one, i, c) for i, c in enumerate(candidates)]
            done = 0
            for fut in as_completed(futures):
                idx, verdict, ent_frac, ent_n = fut.result()
                cscore = combined_score(verdict, ent_frac, weights=weights)
                enriched[idx] = {
                    **candidates[idx],
                    "rank": {
                        "entanglement_fraction": round(ent_frac, 4),
                        "entanglement_overlap_n": ent_n,
                        "richness": asdict(verdict),
                        "combined_score": cscore,
                    },
                }
                done += 1
                if done % progress_every == 0 or done == len(candidates):
                    logger.info(
                        "Rank progress: %d/%d (cached=%d, called=%d, errors=%d, cost=$%.3f)",
                        done, len(candidates),
                        counters["cached"], counters["called"],
                        counters["errors"], counters["cost"],
                    )
    else:
        for i, inst in enumerate(candidates):
            idx, verdict, ent_frac, ent_n = _score_one(i, inst)
            cscore = combined_score(verdict, ent_frac, weights=weights)
            enriched[idx] = {
                **candidates[idx],
                "rank": {
                    "entanglement_fraction": round(ent_frac, 4),
                    "entanglement_overlap_n": ent_n,
                    "richness": asdict(verdict),
                    "combined_score": cscore,
                },
            }
            if (i + 1) % progress_every == 0 or (i + 1) == len(candidates):
                logger.info(
                    "Rank progress: %d/%d (cached=%d, called=%d, errors=%d, cost=$%.3f)",
                    i + 1, len(candidates),
                    counters["cached"], counters["called"],
                    counters["errors"], counters["cost"],
                )

    enriched = [e for e in enriched if e is not None]
    total_cost = counters["cost"]
    n_errors = counters["errors"]
    n_skipped_budget = counters["skipped"]

    # Sort by combined_score desc; ties broken by entanglement, then richness
    enriched.sort(
        key=lambda x: (
            x["rank"]["combined_score"],
            x["rank"]["entanglement_fraction"],
            x["rank"]["richness"]["score"],
        ),
        reverse=True,
    )
    for pos, item in enumerate(enriched):
        item["rank"]["rank_position"] = pos

    logger.info(
        "Rank done: %d candidates, $%.3f spent, %d errors, %d skipped (budget)",
        len(candidates), total_cost, n_errors, n_skipped_budget,
    )
    return enriched


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _cmd_rank(args: argparse.Namespace) -> None:
    cand_path = Path(args.candidates)
    if not cand_path.exists():
        raise SystemExit(f"No candidates file at {cand_path}")
    candidates = [json.loads(l) for l in cand_path.read_text().splitlines() if l.strip()]
    if args.limit:
        candidates = candidates[: args.limit]
    logger.info("Loaded %d candidates from %s", len(candidates), cand_path)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path = Path(args.cache) if args.cache else (out_path.parent / "richness_cache.json")

    ranked = rank_candidates(
        candidates,
        model=args.model,
        cache_path=cache_path,
        budget_usd=args.budget,
        concurrency=getattr(args, "concurrency", 8),
    )

    with open(out_path, "w") as f:
        for item in ranked:
            f.write(json.dumps(item, default=str) + "\n")
    logger.info("Wrote ranked output: %s (%d items)", out_path, len(ranked))

    # Also write a human-readable summary
    summary_path = out_path.with_suffix(".summary.md")
    with open(summary_path, "w") as f:
        f.write(f"# Ranked candidates: {cand_path.name}\n\n")
        f.write(f"Total: {len(ranked)} candidates\n\n")
        f.write("| Rank | PR | Score | Ent | Richness | Cat | NewAPI | Branches | RigTests | Refact | Justification |\n")
        f.write("|---|---|---|---|---|---|---|---|---|---|---|\n")
        for it in ranked:
            r = it["rank"]
            rv = r["richness"]
            f.write(
                f"| {r['rank_position']} | "
                f"#{it.get('pull_number')} | "
                f"{r['combined_score']} | "
                f"{r['entanglement_fraction']:.2f} | "
                f"{rv['score']} | "
                f"{rv['category']} | "
                f"{'✓' if rv['introduces_new_public_surface'] else ''} | "
                f"{'✓' if rv['has_observable_branches'] else ''} | "
                f"{'✓' if rv['tests_appear_rigorous'] else ''} | "
                f"{'✓' if rv['is_behaviour_preserving_refactor'] else ''} | "
                f"{rv['justification'][:90]} |\n"
            )
    logger.info("Wrote ranked summary: %s", summary_path)


def _cmd_quality(args: argparse.Namespace) -> None:
    """Measure rich-vs-dud separation in the ranked output.

    For each K in {5, 10, 20}: count rich-category PRs in the top-K and
    dud-category PRs in the bottom-K. A well-calibrated ranker piles rich
    at the top and duds at the bottom.
    """
    ranked = [
        json.loads(l) for l in Path(args.ranked).read_text().splitlines()
        if l.strip()
    ]
    n = len(ranked)
    print(f"Quality evaluation: {args.ranked}")
    print(f"  Total: {n} PRs")

    cat_counts: dict[str, int] = {}
    for it in ranked:
        cat = it["rank"]["richness"]["category"]
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
    print(f"  Category distribution: {dict(sorted(cat_counts.items(), key=lambda x: -x[1]))}")

    for k in (5, 10, 20):
        if k > n:
            break
        top = ranked[:k]
        bot = ranked[-k:]
        top_rich = sum(1 for it in top if it["rank"]["richness"]["category"] in RICH_CATEGORIES)
        top_dud = sum(1 for it in top if it["rank"]["richness"]["category"] in DUD_CATEGORIES)
        bot_rich = sum(1 for it in bot if it["rank"]["richness"]["category"] in RICH_CATEGORIES)
        bot_dud = sum(1 for it in bot if it["rank"]["richness"]["category"] in DUD_CATEGORIES)
        print(
            f"  K={k:>2}: top-{k} rich={top_rich}/{k} dud={top_dud}/{k} | "
            f"bottom-{k} rich={bot_rich}/{k} dud={bot_dud}/{k}"
        )

    # Refactor flag (separate from category)
    top10 = ranked[: min(10, n)]
    bot10 = ranked[-min(10, n):]
    top10_refactor = sum(
        1 for it in top10
        if it["rank"]["richness"].get("is_behaviour_preserving_refactor")
    )
    bot10_refactor = sum(
        1 for it in bot10
        if it["rank"]["richness"].get("is_behaviour_preserving_refactor")
    )
    print(f"  Refactor flag: top-10={top10_refactor} bottom-10={bot10_refactor}")


def _cmd_eval(args: argparse.Namespace) -> None:
    """Evaluate a ranked output against known-good PR numbers."""
    ranked_path = Path(args.ranked)
    ranked = [json.loads(l) for l in ranked_path.read_text().splitlines() if l.strip()]
    known_good = {int(x) for x in args.known_good.split(",") if x.strip()}
    if not known_good:
        raise SystemExit("--known-good must be a non-empty comma-separated list")

    pulled = [it.get("pull_number") for it in ranked]
    in_corpus = {p for p in pulled if p in known_good}
    missing = known_good - in_corpus
    rankings = {it["pull_number"]: it["rank"]["rank_position"]
                for it in ranked if it["pull_number"] in known_good}

    print(f"Evaluation: {ranked_path}")
    print(f"  Total ranked PRs: {len(ranked)}")
    print(f"  Known-good in corpus: {sorted(in_corpus)} ({len(in_corpus)}/{len(known_good)})")
    if missing:
        print(f"  Known-good NOT in ranked corpus (filtered out earlier): {sorted(missing)}")
    if not rankings:
        print("  No ground-truth PRs present in ranked output.")
        return
    print(f"  Their ranks: {rankings}")

    for k in (5, 10, 20, 50):
        if k > len(ranked):
            break
        hits = sum(1 for p in rankings if rankings[p] < k)
        print(f"  Recall@{k}: {hits}/{len(in_corpus)} known-good in top-{k}")

    if rankings:
        mean_rank = sum(rankings.values()) / len(rankings)
        print(f"  Mean rank of known-good: {mean_rank:.1f}")
        # Compare to random: expected mean rank is (len(ranked)-1)/2
        rand_mean = (len(ranked) - 1) / 2
        print(f"  Random baseline mean rank: {rand_mean:.1f}")
        print(f"  Lift over random: {(rand_mean - mean_rank):+.1f} ranks higher")


def main() -> None:
    parser = argparse.ArgumentParser(description="Per-PR ranker (entanglement + LLM richness)")
    parser.set_defaults(func=None)
    sub = parser.add_subparsers(dest="cmd")

    p_rank = sub.add_parser("rank", help="Rank candidates")
    p_rank.add_argument("--candidates", required=True,
                        help="Path to candidates.jsonl (post-filter)")
    p_rank.add_argument("--out", required=True, help="Output ranked.jsonl path")
    p_rank.add_argument("--cache", default=None,
                        help="Path to richness cache JSON (default: alongside --out)")
    p_rank.add_argument("--model", default="gemini/gemini-3-flash-preview")
    p_rank.add_argument("--budget", type=float, default=100.0,
                        help="Hard $ cap on richness LLM calls in this run")
    p_rank.add_argument("--limit", type=int, default=0,
                        help="If >0, only score the first N candidates (debug)")
    p_rank.add_argument("--concurrency", type=int, default=8,
                        help="Parallel LLM calls in stage 2.5 (default 8). "
                             "Set to 1 to serialize for debugging.")
    p_rank.set_defaults(func=_cmd_rank)

    p_eval = sub.add_parser("eval", help="Evaluate ranking against known-good PRs")
    p_eval.add_argument("--ranked", required=True, help="Path to ranked.jsonl")
    p_eval.add_argument("--known-good", required=True,
                        help="Comma-separated PR numbers known to be promoted")
    p_eval.set_defaults(func=_cmd_eval)

    p_q = sub.add_parser("quality", help="Measure rich-vs-dud separation top-K vs bottom-K")
    p_q.add_argument("--ranked", required=True)
    p_q.set_defaults(func=_cmd_quality)

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.func is None:
        # Default to rank if positional candidates supplied at top-level
        parser.print_help()
        raise SystemExit(1)
    args.func(args)


if __name__ == "__main__":
    main()
