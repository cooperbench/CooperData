from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

console = Console()


# ── helpers ──────────────────────────────────────────────────────────────────

def _workspace() -> Path:
    # src/cooperhelp/cli.py -> src/cooperhelp -> src -> cooperhelp -> workspace
    return Path(__file__).resolve().parent.parent.parent.parent


def _default_coop_dir() -> str:
    import os
    return os.environ.get("COOP_DIR") or str(_workspace() / "datasets" / "qwen9b-coop-mini-swe-agent" / "coop")


def _default_cooperbench_dataset() -> str:
    import os
    return os.environ.get("COOPERBENCH_DATASET_DIR") or str(_workspace() / "cooperdata" / "dataset")


# ── CLI root ─────────────────────────────────────────────────────────────────

@click.group()
def main() -> None:
    """cooperhelp — SFT data pipeline for cooperative coding agents."""


# ── analyze ──────────────────────────────────────────────────────────────────

@main.command()
@click.option("--coop-dir", "coop_dir", default=_default_coop_dir, show_default=True,
              type=click.Path(exists=True, file_okay=False), help="Root coop directory (e.g. datasets/qwen9b-coop-mini-swe-agent/coop)")
@click.option("--output", "-o", default="cases.json", show_default=True,
              type=click.Path(), help="Output JSON manifest")
def analyze(coop_dir: str, output: str) -> None:
    """Find regression cases: both_passed=false AND agents communicated."""
    from cooperhelp.analyze.regressions import load_regressions

    with console.status("Scanning trajectories…"):
        cases = load_regressions(Path(coop_dir))

    out = Path(output)
    out.write_text(json.dumps([c.model_dump(mode="json") for c in cases], indent=2))

    table = Table(title=f"Regression cases → {out}")
    table.add_column("repo"); table.add_column("task"); table.add_column("pair")
    table.add_column("model"); table.add_column("failure_point")
    for c in cases:
        fp = "yes" if c.failure_point else "no"
        table.add_row(c.repo, str(c.task_id), f"f{c.feature1_id}_f{c.feature2_id}",
                      c.model, fp)
    console.print(table)
    console.print(f"[green]Found {len(cases)} regression cases → {out}[/]")


# ── generate ─────────────────────────────────────────────────────────────────

@main.command()
@click.option("--cases", required=True, type=click.Path(exists=True),
              help="cases.json from `analyze`")
@click.option("--cooperbench-dataset", default=_default_cooperbench_dataset,
              show_default=True, type=click.Path(exists=True, file_okay=False))
@click.option("--model", "-m", required=True,
              help="litellm model string, e.g. anthropic/claude-sonnet-4-6")
@click.option("--output", "-o", default="memos.json", show_default=True,
              type=click.Path(), help="Output JSON manifest")
@click.option("--concurrency", default=4, show_default=True)
@click.option("--limit", default=None, type=int,
              help="Process only the first N cases (useful for test runs)")
@click.option("--classify-model", default=None,
              help="litellm model for error classification; if omitted classification is skipped")
def generate(cases: str, cooperbench_dataset: str, model: str,
             output: str, concurrency: int, limit: int | None,
             classify_model: str | None) -> None:
    """Generate synthetic coordination memos for each regression case."""
    from cooperhelp.generate.memo import generate_memo
    from cooperhelp.models import RegressionCase

    raw_cases = json.loads(Path(cases).read_text())
    regression_cases = [RegressionCase(**c) for c in raw_cases]
    if limit is not None:
        regression_cases = regression_cases[:limit]
    dataset_dir = Path(cooperbench_dataset)
    memos: list[dict] = []
    errors: list[str] = []

    def _gen(case: RegressionCase) -> dict | None:
        task_dir = dataset_dir / case.repo / f"task{case.task_id}"
        f1_dir = task_dir / f"feature{case.feature1_id}"
        f2_dir = task_dir / f"feature{case.feature2_id}"

        for p in [f1_dir / "feature.md", f2_dir / "feature.md", f2_dir / "feature.patch"]:
            if not p.exists():
                return None

        memo = generate_memo(
            case=case,
            agent2_patch=case.coop_wo_comm_patch_f2.read_text(),
            gt_patch_f2=(f2_dir / "feature.patch").read_text(),
            feature1_md=(f1_dir / "feature.md").read_text(),
            feature2_md=(f2_dir / "feature.md").read_text(),
            model=model,
            classify_model=classify_model,
        )
        return memo.model_dump(mode="json")

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:
        task = p.add_task(f"Generating {len(regression_cases)} memos…", total=len(regression_cases))
        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            futures = {ex.submit(_gen, c): c for c in regression_cases}
            for fut in as_completed(futures):
                p.advance(task)
                try:
                    result = fut.result()
                    if result:
                        memos.append(result)
                except Exception as e:
                    errors.append(str(e))

    Path(output).write_text(json.dumps(memos, indent=2))
    console.print(f"[green]Generated {len(memos)} memos → {output}[/]")
    if errors:
        console.print(f"[yellow]{len(errors)} errors[/]")


# ── rerun ─────────────────────────────────────────────────────────────────────

@main.command()
@click.option("--memos", required=True, type=click.Path(exists=True),
              help="memos.json from `generate`")
@click.option("--cooperbench-dataset", default=_default_cooperbench_dataset,
              show_default=True, type=click.Path(exists=True, file_okay=False))
@click.option("--agent", default="mini_swe_agent", show_default=True,
              help="cooperbench agent runner name")
@click.option("--agent-model", required=True,
              help="litellm model for the agent, e.g. anthropic/claude-sonnet-4-6")
@click.option("--redis-url", default="redis://localhost:6379", show_default=True)
@click.option("--backend", default="docker", show_default=True,
              type=click.Choice(["docker", "modal", "gcp"]))
@click.option("--output", "-o", default="./reruns", show_default=True, type=click.Path())
@click.option("--concurrency", default=2, show_default=True)
@click.option("--limit", default=None, type=int,
              help="Process only the first N memos (useful for test runs)")
@click.option("--force", is_flag=True, default=False,
              help="Overwrite existing rerun results")
def rerun(memos: str, cooperbench_dataset: str, agent: str, agent_model: str,
          redis_url: str, backend: str, output: str, concurrency: int,
          limit: int | None, force: bool) -> None:
    """Re-run Agent 1 for each case with the synthetic memo pre-seeded in Redis."""
    from cooperhelp.models import Memo, RegressionCase
    from cooperhelp.rerun.runner import run_with_injected_memo

    raw_memos = json.loads(Path(memos).read_text())
    memo_objects = [Memo(**m) for m in raw_memos]
    if limit is not None:
        memo_objects = memo_objects[:limit]
    dataset_dir = Path(cooperbench_dataset)
    output_dir = Path(output)
    results: list[dict] = []
    errors: list[str] = []

    def _run(memo_obj: Memo) -> dict | None:
        from cooperhelp.models import RerunResult
        c = memo_obj.case
        case_out = output_dir / c.repo / f"task{c.task_id}" / f"feature{c.feature1_id}_feature{c.feature2_id}"
        result_file = case_out / "rerun_result.json"
        if result_file.exists() and not force:
            return json.loads(result_file.read_text())

        try:
            rerun_result = run_with_injected_memo(
                case=c,
                memo=memo_obj.content,
                cooperbench_dataset_dir=dataset_dir,
                agent_runner=agent,
                agent_model=agent_model,
                redis_url=redis_url,
                output_dir=case_out,
            )
        except Exception as e:
            rerun_result = RerunResult(
                case=c,
                memo=memo_obj.content,
                agent1_patch="",
                agent2_patch="",
                traj_path=case_out / "midtraining_traj_agent1.json",
                cost=0.0,
                status=f"Error: {e}",
            )
        data = rerun_result.model_dump(mode="json")
        case_out.mkdir(parents=True, exist_ok=True)
        result_file.write_text(json.dumps(data, indent=2))
        return data

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:
        task = p.add_task(f"Re-running {len(memo_objects)} cases…", total=len(memo_objects))
        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            futures = {ex.submit(_run, m): m for m in memo_objects}
            for fut in as_completed(futures):
                p.advance(task)
                try:
                    r = fut.result()
                    if r:
                        results.append(r)
                except Exception as e:
                    errors.append(str(e))
                    console.print(f"[red]Error: {e}[/]")

    console.print(f"[green]{len(results)} reruns completed → {output}[/]")
    if errors:
        console.print(f"[yellow]{len(errors)} errors[/]")


# ── export ────────────────────────────────────────────────────────────────────

@main.command()
@click.option("--reruns", required=True, type=click.Path(exists=True),
              help="Output directory from `rerun`")
@click.option("--output", "-o", default="./midtraining_output", show_default=True, type=click.Path())
@click.option("--backend", default="docker", show_default=True,
              type=click.Choice(["docker", "modal", "gcp"]))
@click.option("--concurrency", default=4, show_default=True)
def export(reruns: str, output: str, backend: str, concurrency: int) -> None:
    """Evaluate rerun patches and export passing cases as SFT data."""
    from cooperhelp.models import RerunResult
    from cooperhelp.midtraining.export import evaluate_and_export

    reruns_dir = Path(reruns)
    output_dir = Path(output)
    rerun_files = list(reruns_dir.rglob("rerun_result.json"))

    passed = failed = 0

    def _export(result_file: Path) -> bool:
        rerun = RerunResult(**json.loads(result_file.read_text()))
        c = rerun.case
        case_out = output_dir / c.repo / f"task{c.task_id}" / f"feature{c.feature1_id}_feature{c.feature2_id}"
        if (case_out / "eval.json").exists():
            return True
        return evaluate_and_export(rerun, case_out, backend=backend)

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:
        task = p.add_task(f"Evaluating {len(rerun_files)} reruns…", total=len(rerun_files))
        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            futures = {ex.submit(_export, f): f for f in rerun_files}
            for fut in as_completed(futures):
                p.advance(task)
                if fut.result():
                    passed += 1
                else:
                    failed += 1

    console.print(f"[green]Exported {passed} SFT trajectories → {output}[/]")
    console.print(f"[yellow]{failed} failed evaluation[/]")


# ── synthesize ────────────────────────────────────────────────────────────────

@main.command()
@click.option("--cases", required=True, type=click.Path(exists=True),
              help="cases.json from `analyze`")
@click.option("--cooperbench-dataset", default=_default_cooperbench_dataset,
              show_default=True, type=click.Path(exists=True, file_okay=False))
@click.option("--model", "-m", required=True,
              help="litellm model string for memo generation, e.g. gemini/gemini-3-flash-preview")
@click.option("--output", "-o", default="./midtraining_output", show_default=True,
              type=click.Path(), help="Output directory for SFT trajectories")
@click.option("--concurrency", default=4, show_default=True)
@click.option("--limit", default=None, type=int,
              help="Process only the first N cases (useful for test runs)")
@click.option("--force", is_flag=True, default=False,
              help="Overwrite existing results")
def synthesize(cases: str, cooperbench_dataset: str, model: str,
               output: str, concurrency: int, limit: int | None, force: bool) -> None:
    """Build corrected SFT trajectories offline — no Docker or agent reruns needed."""
    from cooperhelp.models import RegressionCase
    from cooperhelp.synthesize.core import synthesize_agent2_case, synthesize_case

    raw_cases = json.loads(Path(cases).read_text())
    regression_cases = [RegressionCase(**c) for c in raw_cases]
    if limit is not None:
        regression_cases = regression_cases[:limit]

    dataset_dir = Path(cooperbench_dataset)
    output_dir = Path(output)
    succeeded: list[dict] = []
    errors: list[str] = []

    def _synth(case: RegressionCase) -> dict | None:
        c = case
        case_out = output_dir / c.repo / f"task{c.task_id}" / f"feature{c.feature1_id}_feature{c.feature2_id}"
        agent1_done = (case_out / "agent1_traj.json").exists()
        agent2_done = (case_out / "agent2_traj.json").exists()

        if agent1_done and agent2_done and not force:
            return json.loads((case_out / "meta.json").read_text())
        try:
            if not agent1_done or force:
                result = synthesize_case(
                    case=c,
                    dataset_dir=dataset_dir,
                    memo_model=model,
                    output_dir=case_out,
                )
            else:
                result = None  # agent1 already exists, skip LLM calls

            # Always attempt agent2 if missing (no LLM calls needed — reads memo.json)
            if not agent2_done or force:
                synthesize_agent2_case(
                    case=c,
                    dataset_dir=dataset_dir,
                    memo_model=model,
                    output_dir=case_out,
                )

            return result.model_dump(mode="json") if result else json.loads((case_out / "meta.json").read_text())
        except Exception as e:
            raise RuntimeError(f"{c.repo} task{c.task_id} f{c.feature1_id}_f{c.feature2_id}: {e}") from e

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:
        task = p.add_task(f"Synthesising {len(regression_cases)} trajectories…", total=len(regression_cases))
        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            futures = {ex.submit(_synth, c): c for c in regression_cases}
            for fut in as_completed(futures):
                p.advance(task)
                try:
                    r = fut.result()
                    if r:
                        succeeded.append(r)
                except Exception as e:
                    errors.append(str(e))
                    console.print(f"[red]{e}[/]")

    console.print(f"[green]{len(succeeded)} trajectories synthesised → {output}[/]")
    if errors:
        console.print(f"[yellow]{len(errors)} errors[/]")


# ── evaluate ──────────────────────────────────────────────────────────────────

@main.command()
@click.option("--cases", required=True, type=click.Path(exists=True),
              help="cases.json from `analyze`")
@click.option("--cooperbench-dataset", default=_default_cooperbench_dataset,
              show_default=True, type=click.Path(exists=True, file_okay=False))
@click.option("--output", "-o", default="./midtraining_output", show_default=True,
              type=click.Path(), help="Output directory used by `synthesize`")
@click.option("--concurrency", default=2, show_default=True,
              help="Parallel Docker evaluations (keep low to avoid resource contention)")
@click.option("--limit", default=None, type=int)
@click.option("--force", is_flag=True, default=False, help="Re-evaluate even if result.json exists")
@click.option("--no-auto-build", is_flag=True, default=False,
              help="Skip Docker image builds; skip cases whose image is missing")
@click.option("--timeout", default=600, show_default=True, help="Per-case Docker timeout in seconds")
def evaluate(cases: str, cooperbench_dataset: str, output: str, concurrency: int,
             limit: int | None, force: bool, no_auto_build: bool, timeout: int) -> None:
    """Merge-test synthesized trajectories against Agent 2's patch in Docker."""
    from cooperhelp.models import RegressionCase
    from cooperhelp.synthesize.evaluate import evaluate_case

    raw_cases = json.loads(Path(cases).read_text())
    regression_cases = [RegressionCase(**c) for c in raw_cases]
    if limit is not None:
        regression_cases = regression_cases[:limit]

    dataset_dir = Path(cooperbench_dataset)
    output_dir = Path(output)
    passed = failed = skipped = 0
    errors: list[str] = []

    def _eval(case: RegressionCase) -> dict | None:
        c = case
        case_out = output_dir / c.repo / f"task{c.task_id}" / f"feature{c.feature1_id}_feature{c.feature2_id}"
        if not (case_out / "agent1_traj.json").exists():
            return None  # not synthesized yet
        if (case_out / "result.json").exists() and not force:
            return json.loads((case_out / "result.json").read_text())
        return evaluate_case(
            case=c,
            output_dir=case_out,
            dataset_dir=dataset_dir,
            auto_build=not no_auto_build,
            timeout=timeout,
        )

    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:
        task = p.add_task(f"Evaluating {len(regression_cases)} cases…", total=len(regression_cases))
        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            futures = {ex.submit(_eval, c): c for c in regression_cases}
            for fut in as_completed(futures):
                p.advance(task)
                try:
                    r = fut.result()
                    if r is None:
                        skipped += 1
                    elif r.get("error"):
                        failed += 1
                        errors.append(r["error"])
                    elif r.get("both_passed"):
                        passed += 1
                    else:
                        failed += 1
                except Exception as e:
                    failed += 1
                    errors.append(str(e))
                    console.print(f"[red]{e}[/]")

    console.print(f"[green]{passed} both-passed[/]  [red]{failed} failed[/]  [dim]{skipped} skipped (not synthesized)[/]")
    if errors:
        for e in errors[:5]:
            console.print(f"[yellow]  {e}[/]")
        if len(errors) > 5:
            console.print(f"[yellow]  … and {len(errors) - 5} more[/]")


# ── pipeline (all stages) ─────────────────────────────────────────────────────

@main.command()
@click.option("--coop-dir", default=_default_coop_dir, show_default=True,
              type=click.Path(exists=True, file_okay=False))
@click.option("--cooperbench-dataset", default=_default_cooperbench_dataset,
              show_default=True, type=click.Path(exists=True, file_okay=False))
@click.option("--model", "-m", required=True,
              help="litellm model for memo generation, e.g. gemini/gemini-3-flash-preview")
@click.option("--output", "-o", default="./midtraining_output", show_default=True, type=click.Path())
@click.option("--concurrency", default=4, show_default=True)
@click.option("--work-dir", default="./cooperhelp_work", show_default=True, type=click.Path(),
              help="Intermediate working directory for cases.json")
@click.option("--limit", default=None, type=int,
              help="Process only the first N cases (useful for test runs)")
@click.option("--skip-evaluate", is_flag=True, default=False,
              help="Skip the evaluate stage (useful when Docker is not available)")
@click.option("--eval-concurrency", default=2, show_default=True,
              help="Parallel Docker evaluations in the evaluate stage")
def pipeline(coop_dir: str, cooperbench_dataset: str, model: str,
             output: str, concurrency: int, work_dir: str, limit: int | None,
             skip_evaluate: bool, eval_concurrency: int) -> None:
    """Run the full pipeline: analyze → synthesize → evaluate."""
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    cases_file = work / "cases.json"

    console.rule("[bold]Step 1 / 3 — analyze[/]")
    ctx = click.get_current_context()
    ctx.invoke(analyze, coop_dir=coop_dir, output=str(cases_file))

    if not json.loads(cases_file.read_text()):
        console.print("[yellow]No regression cases found. Exiting.[/]")
        sys.exit(0)

    console.rule("[bold]Step 2 / 3 — synthesize[/]")
    ctx.invoke(synthesize, cases=str(cases_file), cooperbench_dataset=cooperbench_dataset,
               model=model, output=output, concurrency=concurrency, limit=limit, force=False)

    if skip_evaluate:
        console.rule("[bold green]Done (evaluate skipped)[/]")
        return

    console.rule("[bold]Step 3 / 3 — evaluate[/]")
    ctx.invoke(evaluate, cases=str(cases_file), cooperbench_dataset=cooperbench_dataset,
               output=output, concurrency=eval_concurrency, limit=limit,
               force=False, no_auto_build=False, timeout=600)

    console.rule("[bold green]Done[/]")
