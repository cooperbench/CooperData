"""Per-run funnel logger.

Aggregates per-stage counts and failure-class buckets across a pipeline run.
The default run dir layout already writes ``stage{N}_<name>/result.json``;
this module reads each of those, builds a single ``funnel.json`` + a
human-readable ``funnel.md`` at the run-dir root, and supports a cross-run
roll-up.

Failure classes (post-v1.3) sourced from PIPELINE.md:

  Stage 3 seed:    convert_failed | validation_failed | onboarded
  Stage 4 generate: ok | timeout | controller_error | <2 features (pruned)
  Stage 5 combine: ok | combined_collection_error | combined_test_failure |
                   combined_regressed_parametrization | combined_breaks_base_suite |
                   some_feature_invalid | agent_exception | *_after_strong_retry |
                   (v1.5) combined_test_gaming | combined_declared_contradiction |
                   feature_breaks_pass_to_pass  (+ per-task dropped_features)

Usage::

    # Roll up one run dir
    python -m cooperdata.generation.funnel summarize \\
        --run-dir logs/pipeline_runs/flask_task

    # Cross-run table
    python -m cooperdata.generation.funnel roll-up \\
        --runs-root logs/pipeline_runs
"""
from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
from dataclasses import dataclass, field, asdict
from pathlib import Path

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Single-run funnel
# ---------------------------------------------------------------------------

@dataclass
class StageCounts:
    name: str
    total: int = 0
    classes: dict[str, int] = field(default_factory=dict)


@dataclass
class RunFunnel:
    repo_name: str
    run_dir: str
    stages: list[StageCounts] = field(default_factory=list)
    promoted: int = 0
    total_cost_usd: float = 0.0
    notes: list[str] = field(default_factory=list)


def _safe_load_json(p: Path) -> dict | None:
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception as e:
        logger.warning("Failed to parse %s: %s", p, e)
        return None


def _count_seed(stage_dir: Path) -> StageCounts:
    """Stage 3 seed result.json has a "tasks" or top-level list with per-PR status."""
    res = _safe_load_json(stage_dir / "result.json") or {}
    sc = StageCounts(name="seed")
    items = res.get("tasks") or res.get("results") or res.get("entries") or []
    if not items and isinstance(res, list):
        items = res
    classes: Counter[str] = Counter()
    for it in items:
        status = it.get("status", "unknown")
        classes[status] += 1
    # If result.json itself doesn't keep per-entry detail, fall back to seed dir
    # (no per-PR jsonl exists in current pipeline; rely on dataset_unverified for truth)
    sc.classes = dict(classes)
    sc.total = sum(classes.values())
    return sc


def _count_filter(stage_dir: Path) -> StageCounts:
    res = _safe_load_json(stage_dir / "result.json") or {}
    sc = StageCounts(name="filter")
    sc.total = res.get("total_candidates", 0)
    classes: dict[str, int] = {}
    if "candidates_with_images" in res:
        classes["with_image"] = res["candidates_with_images"]
    sc.classes = classes
    return sc


def _count_collect(stage_dir: Path) -> StageCounts:
    res = _safe_load_json(stage_dir / "result.json") or {}
    sc = StageCounts(name="collect")
    sc.total = res.get("total_instances", 0)
    sc.classes = {"prs_fetched": res.get("total_prs", 0)}
    return sc


def _count_rank(stage_dir: Path) -> StageCounts:
    """Optional stage 2.5 rank output."""
    sc = StageCounts(name="rank")
    if not stage_dir.exists():
        sc.total = 0
        return sc
    ranked_path = stage_dir / "ranked.jsonl"
    if not ranked_path.exists():
        return sc
    classes: Counter[str] = Counter()
    n = 0
    for line in ranked_path.read_text().splitlines():
        if not line.strip():
            continue
        n += 1
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        cat = obj.get("rank", {}).get("richness", {}).get("category", "unknown")
        classes[cat] += 1
    sc.total = n
    sc.classes = dict(classes)
    return sc


def _count_generate(stage_dir: Path) -> StageCounts:
    """Per-task expand/decompose outcomes.

    The current pipeline writes per-task result dicts; aggregate by:
      - features >= 2 (passed prune)
      - features < 2 (pruned, "single-feature")
      - error (controller exception)
    """
    res = _safe_load_json(stage_dir / "result.json") or {}
    sc = StageCounts(name="generate")
    classes: Counter[str] = Counter()
    tasks = res.get("tasks") or res.get("results") or []
    for t in tasks:
        if t.get("error"):
            classes["controller_error"] += 1
        elif (t.get("features") or 0) < 2:
            classes["pruned_single_feature"] += 1
        else:
            classes[f"{t.get('features')}_features"] += 1
    sc.classes = dict(classes)
    sc.total = sum(classes.values())
    return sc


def _count_combine(stage_dir: Path) -> StageCounts:
    """Stage 5 combine: surface failure_reason buckets."""
    res = _safe_load_json(stage_dir / "result.json") or {}
    sc = StageCounts(name="combine")
    classes: Counter[str] = Counter()
    tasks = res.get("tasks") or []
    for t in tasks:
        reason = t.get("failure_reason") or ("ok" if t.get("combined_ok") else "unknown")
        classes[reason] += 1
    sc.classes = dict(classes)
    sc.total = sum(classes.values())
    return sc


def _count_promoted(repo_name: str) -> int:
    """How many tasks for this repo are in the canonical dataset/ dir."""
    p = Path("dataset") / repo_name
    if not p.exists():
        return 0
    return sum(1 for child in p.iterdir() if child.is_dir() and child.name.startswith("task"))


def summarize_run(run_dir: Path) -> RunFunnel:
    """Build a single-run funnel from a pipeline run dir."""
    run_dir = Path(run_dir)
    cfg = _safe_load_json(run_dir / "pipeline_config.json") or {}
    repo_name = cfg.get("repo_name") or run_dir.name

    funnel = RunFunnel(
        repo_name=repo_name,
        run_dir=str(run_dir),
        stages=[
            _count_collect(run_dir / "stage1_collect"),
            _count_filter(run_dir / "stage2_filter"),
            _count_rank(run_dir / "stage2_5_rank"),
            _count_seed(run_dir / "stage3_seed"),
            _count_generate(run_dir / "stage4_generate"),
            _count_combine(run_dir / "stage5_combine"),
        ],
        promoted=_count_promoted(repo_name),
    )
    return funnel


def render_run_md(funnel: RunFunnel) -> str:
    lines = [
        f"# Funnel: {funnel.repo_name}",
        f"",
        f"Run dir: `{funnel.run_dir}`",
        f"",
        f"## Stage totals",
        f"",
        f"| Stage | Total | Failure / category breakdown |",
        f"|---|---|---|",
    ]
    for s in funnel.stages:
        if s.total == 0 and not s.classes:
            continue  # skip stages not yet run
        cls_str = ", ".join(f"{k}={v}" for k, v in sorted(s.classes.items()))
        lines.append(f"| {s.name} | {s.total} | {cls_str or '—'} |")
    lines.append(f"| **promoted to dataset/** | **{funnel.promoted}** | — |")
    return "\n".join(lines) + "\n"


def write_run_funnel(run_dir: Path) -> RunFunnel:
    funnel = summarize_run(run_dir)
    (run_dir / "funnel.json").write_text(json.dumps(asdict(funnel), indent=2, default=str))
    (run_dir / "funnel.md").write_text(render_run_md(funnel))
    return funnel


# ---------------------------------------------------------------------------
# Cross-run roll-up
# ---------------------------------------------------------------------------

def roll_up(runs_root: Path) -> str:
    """Aggregate every run dir under runs_root into one table."""
    runs_root = Path(runs_root)
    rows: list[RunFunnel] = []
    for child in sorted(runs_root.iterdir()):
        if not child.is_dir():
            continue
        if not (child / "pipeline_config.json").exists():
            continue
        rows.append(summarize_run(child))

    if not rows:
        return f"No runs found under {runs_root}\n"

    def by(name: str, f: RunFunnel) -> int:
        for s in f.stages:
            if s.name == name:
                return s.total
        return 0

    lines = [
        "# CooperData pipeline — cross-run funnel",
        "",
        f"Runs root: `{runs_root}`",
        "",
        "| Repo | Collected | Filtered | Ranked | Seeded | Generated ≥2f | Combined OK | Promoted |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for f in rows:
        # generated_ok = sum of N_features for N>=2
        gen_ok = 0
        for s in f.stages:
            if s.name == "generate":
                for k, v in s.classes.items():
                    if k.endswith("_features"):
                        gen_ok += v
        combine_ok = next((s.classes.get("ok", 0) for s in f.stages if s.name == "combine"), 0)
        lines.append(
            f"| {f.repo_name} | "
            f"{by('collect', f)} | "
            f"{by('filter', f)} | "
            f"{by('rank', f) or '—'} | "
            f"{by('seed', f)} | "
            f"{gen_ok} | "
            f"{combine_ok} | "
            f"{f.promoted} |"
        )
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Funnel aggregation for pipeline runs")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_one = sub.add_parser("summarize", help="Summarize one run dir")
    p_one.add_argument("--run-dir", required=True)
    p_one.add_argument("--write", action="store_true",
                       help="Also write funnel.json + funnel.md into the run dir")

    p_roll = sub.add_parser("roll-up", help="Roll up every run dir")
    p_roll.add_argument("--runs-root", default="logs/pipeline_runs")
    p_roll.add_argument("--out", default=None,
                        help="If set, write to this path; default print to stdout")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.cmd == "summarize":
        f = summarize_run(Path(args.run_dir))
        if args.write:
            write_run_funnel(Path(args.run_dir))
        print(render_run_md(f))
    else:
        out = roll_up(Path(args.runs_root))
        if args.out:
            Path(args.out).write_text(out)
            logger.info("Wrote %s", args.out)
        else:
            print(out)


if __name__ == "__main__":
    main()
