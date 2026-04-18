"""Stage 6 — agent-run validation.

For each task that has a verified ``combined.patch``, run the cooperbench
``mini_swe_agent_v2`` framework against the baseline endpoint and record
pass@N rates for both the solo and coop settings.  Results are aggregated
into a per-task ``baseline.json`` and rendered into the promotion PR body.

Every trial's full cooperbench log tree (``result.json``, ``solo.patch``,
``solo_traj.json`` or the coop equivalents, plus ``eval.json``) is moved
into ``stage_dir/<run_name>/`` after the run finishes.  The default in
``pipeline.py`` points this at ``logs/validate/``, so all trajectories
from every task land under one flat tree — easy to harvest later as SFT
data.

Env vars (picked up via ``load_dotenv`` in ``pipeline.py``):

  * ``BASELINE_URL`` — OpenAI-compatible endpoint, e.g. the Modal
    deployment from ``src/cooperdata/eval/serve/qwen_modal.py`` with
    the ``/v1`` suffix.
  * ``BASELINE_MODEL`` — LiteLLM model string.
  * ``BASELINE_API_KEY`` — optional; vLLM accepts any non-empty
    string, defaults to ``"EMPTY"``.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from threading import Lock

import yaml

logger = logging.getLogger(__name__)

SETTINGS = ("solo", "coop")


@dataclass
class TrialResult:
    """One cooperbench run for one (setting, pair, trial) tuple."""
    setting: str
    pair: tuple[int, int]
    trial: int
    passed: bool
    cost: float = 0.0
    error: str | None = None


@dataclass
class TaskBaseline:
    task: str
    model: str
    n_trials: int
    pairs: list[tuple[int, int]] = field(default_factory=list)
    trials: list[TrialResult] = field(default_factory=list)
    total_cost: float = 0.0

    def pass_at_k_per_pair(self, setting: str) -> dict[tuple[int, int], int]:
        """For each pair, count how many of the ``n_trials`` trials passed."""
        out: dict[tuple[int, int], int] = {p: 0 for p in self.pairs}
        for t in self.trials:
            if t.setting == setting and t.passed:
                out[t.pair] = out.get(t.pair, 0) + 1
        return out

    def any_pass(self, setting: str) -> bool:
        """True iff any pair in this setting was solved at least once."""
        return any(t.passed for t in self.trials if t.setting == setting)

    def to_dict(self) -> dict:
        return {
            "task": self.task,
            "model": self.model,
            "n_trials": self.n_trials,
            "pairs": [list(p) for p in self.pairs],
            "total_cost": self.total_cost,
            "solo_pass_at_k": {
                f"{a},{b}": n
                for (a, b), n in self.pass_at_k_per_pair("solo").items()
            },
            "coop_pass_at_k": {
                f"{a},{b}": n
                for (a, b), n in self.pass_at_k_per_pair("coop").items()
            },
            "solo_any_pass": self.any_pass("solo"),
            "coop_any_pass": self.any_pass("coop"),
            "trials": [
                {
                    "setting": t.setting,
                    "pair": list(t.pair),
                    "trial": t.trial,
                    "passed": t.passed,
                    "cost": t.cost,
                    "error": t.error,
                }
                for t in self.trials
            ],
        }


def _feature_pairs(task_dir: Path) -> list[tuple[int, int]]:
    fids = sorted(
        int(p.name.removeprefix("feature"))
        for p in task_dir.iterdir()
        if p.is_dir() and p.name.startswith("feature")
    )
    return [(a, b) for a, b in combinations(fids, 2)]


def _write_agent_config(dest: Path) -> None:
    """Write a cooperbench agent-config YAML that routes to our baseline endpoint."""
    api_base = os.environ.get("BASELINE_URL", "").rstrip("/")
    if not api_base:
        raise RuntimeError(
            "BASELINE_URL not set. Add it to .env pointing at the OpenAI-"
            "compatible endpoint (e.g. the Modal vLLM deployment URL with "
            "/v1 suffix)."
        )
    cfg = {
        # Trigger context compaction well before the 32K server ceiling so
        # a single large observation (e.g. a recursive `ls` dump) can't
        # push us past the limit between turns.  Default is 28000.
        "agent": {
            "compaction_token_trigger": 26000,
        },
        "model": {
            # LiteLLM has no pricing entry for ``openai/Qwen/Qwen3.5-9B``
            # (our self-hosted vLLM endpoint), so mini_swe_agent_v2's cost
            # calculator raises a RuntimeError every turn and kills the run.
            # We don't care about $$ for a self-hosted model — suppress the
            # error so the agent loop actually processes responses.
            "cost_tracking": "ignore_errors",
            "model_kwargs": {
                "api_base": api_base,
                "api_key": os.environ.get("BASELINE_API_KEY", "EMPTY"),
                "drop_params": True,
                "allowed_openai_params": ["tools", "tool_choice"],
                # mini_swe_agent_v2 requires every turn to emit a tool
                # call (its error template literally says so).  Force it
                # — with tool_choice=auto the small Qwen sometimes
                # answers in prose and we'd retry until context blows.
                "tool_choice": "required",
                "chat_template_kwargs": {"enable_thinking": False},
            }
        }
    }
    dest.write_text(yaml.safe_dump(cfg, sort_keys=False))


def _cooperbench_binary() -> str:
    """Resolve the ``cooperbench`` entrypoint from the current venv.

    We call the script directly (instead of ``uv run cooperbench``) so
    the subprocess doesn't need a pyproject in its CWD — we run it from
    a scratch directory with a ``dataset/`` symlink.
    """
    # sys.executable is python inside the active venv; the script sits
    # next to it in bin/.
    import sys
    bindir = Path(sys.executable).parent
    candidate = bindir / "cooperbench"
    if not candidate.exists():
        raise RuntimeError(
            f"cooperbench binary not found at {candidate} — is the package installed?"
        )
    return str(candidate)


def _run_cooperbench(
    *,
    repo_name: str,
    task_id: int,
    features: tuple[int, int],
    setting: str,
    run_name: str,
    model: str,
    agent_config: Path,
    dataset_root: Path,
    logs_root: Path,
    timeout: int,
) -> subprocess.CompletedProcess:
    """Invoke ``cooperbench run`` for one (setting, pair) and return the result."""
    cmd = [
        _cooperbench_binary(), "run",
        "-r", repo_name,
        "-t", str(task_id),
        "-f", f"{features[0]},{features[1]}",
        "--setting", setting,
        "--backend", "docker",
        "-a", "mini_swe_agent_v2",
        "-m", model,
        "--agent-config", str(agent_config),
        "--dataset-dir", str(dataset_root),
        "--log-dir", str(logs_root),
        "-n", run_name,
        "--force",
    ]
    if setting == "coop":
        cmd.append("--git")
    logger.debug("$ %s", " ".join(cmd))
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _parse_trial_result(logs_root: Path, run_name: str) -> tuple[bool, float, str | None]:
    """Read ``<logs_root>/<run_name>/.../eval.json`` and ``result.json``.

    Single (pair, setting, trial) invocation, so there is exactly one
    eval.json somewhere in the run's subtree.
    """
    log_dir = logs_root / run_name
    if not log_dir.exists():
        return False, 0.0, f"{log_dir} missing"

    eval_path = next(log_dir.rglob("eval.json"), None)
    if eval_path is None:
        return False, 0.0, "eval.json not found"

    try:
        ev = json.loads(eval_path.read_text())
    except Exception as e:
        return False, 0.0, f"bad eval.json: {e}"

    passed = bool(ev.get("both_passed"))

    cost = 0.0
    result_path = eval_path.parent / "result.json"
    if result_path.exists():
        try:
            r = json.loads(result_path.read_text())
            cost = float(r.get("total_cost", 0.0) or 0.0)
        except Exception:
            pass

    err = ev.get("error") if not passed else None
    return passed, cost, err


def validate_task(
    task_dir: Path,
    repo_name: str,
    task_id: int,
    *,
    n_trials: int = 3,
    model: str | None = None,
    timeout: int = 1800,
    stage_dir: Path | None = None,
    concurrency: int = 6,
) -> TaskBaseline:
    """Run pass@``n_trials`` solo + coop validation for one task.

    Writes ``baseline.json`` to *task_dir* and returns a ``TaskBaseline``.
    """
    model = model or os.environ.get("BASELINE_MODEL")
    if not model:
        raise RuntimeError(
            "BASELINE_MODEL not set. Add it to .env "
            "(e.g. openai/Qwen/Qwen3.5-9B for a vLLM endpoint)."
        )
    pairs = _feature_pairs(task_dir)
    baseline = TaskBaseline(
        task=f"{repo_name}/task{task_id}",
        model=model,
        n_trials=n_trials,
        pairs=pairs,
    )

    if not pairs:
        logger.warning("%s: no feature pairs, skipping validation", baseline.task)
        (task_dir / "baseline.json").write_text(
            json.dumps(baseline.to_dict(), indent=2)
        )
        return baseline

    # ``task_dir`` is expected to be ``<dataset_root>/<repo_name>/task<id>``.
    # cooperbench's --dataset-dir flag wants the *root* (parent of per-repo
    # dirs); we derive it by going up two levels.
    dataset_root = task_dir.resolve().parent.parent

    # Where cooperbench should write run logs.  Default to logs/validate/
    # so every trial for every task lands in one flat place — easy to
    # harvest later as SFT data.
    logs_root = stage_dir if stage_dir is not None else Path("logs/validate")
    logs_root.mkdir(parents=True, exist_ok=True)

    # Transient agent-config YAML points at the baseline endpoint.
    tmp = Path(tempfile.mkdtemp(prefix="cooperdata-validate-"))
    cfg_path = tmp / "baseline_agent.yaml"
    lock = Lock()
    try:
        _write_agent_config(cfg_path)
        # Pre-start Redis once (coop mode needs it); cooperbench's
        # ensure_redis is a no-op if already running, and racing N threads
        # to start it simultaneously can create duplicate containers.
        try:
            from cooperbench.infra.redis import ensure_redis
            ensure_redis()
        except Exception as e:
            logger.warning("ensure_redis failed (coop runs may retry): %s", e)

        jobs = [
            (setting, pair, trial)
            for setting in SETTINGS
            for pair in pairs
            for trial in range(1, n_trials + 1)
        ]

        def _run_one(job: tuple[str, tuple[int, int], int]) -> TrialResult:
            setting, pair, trial = job
            run_name = (
                f"{repo_name}-t{task_id}-{setting}"
                f"-f{pair[0]}_{pair[1]}-trial{trial}"
            )
            logger.info("%s: %s pair=%s trial=%d …",
                        baseline.task, setting, pair, trial)
            try:
                r = _run_cooperbench(
                    repo_name=repo_name,
                    task_id=task_id,
                    features=pair,
                    setting=setting,
                    run_name=run_name,
                    model=model,
                    agent_config=cfg_path,
                    dataset_root=dataset_root,
                    logs_root=logs_root,
                    timeout=timeout,
                )
                passed, cost, err = _parse_trial_result(logs_root, run_name)
                if not passed and err is None and r.returncode != 0:
                    err = (r.stderr or r.stdout or "")[-500:].strip() or f"exit={r.returncode}"
            except subprocess.TimeoutExpired:
                passed, cost, err = False, 0.0, "timeout"
            except Exception as e:
                passed, cost, err = False, 0.0, f"exception: {e}"

            return TrialResult(
                setting=setting, pair=pair, trial=trial,
                passed=passed, cost=cost, error=err,
            )

        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(_run_one, j) for j in jobs]
            for fut in as_completed(futures):
                t = fut.result()
                with lock:
                    baseline.trials.append(t)
                    baseline.total_cost += t.cost
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    (task_dir / "baseline.json").write_text(
        json.dumps(baseline.to_dict(), indent=2)
    )
    logger.info(
        "%s: pass@%d  solo_any=%s coop_any=%s  cost=$%.2f",
        baseline.task, n_trials,
        baseline.any_pass("solo"), baseline.any_pass("coop"),
        baseline.total_cost,
    )
    return baseline


__all__ = ["TaskBaseline", "TrialResult", "validate_task"]
