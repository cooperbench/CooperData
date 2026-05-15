"""CLI for the cooperation track.

Two subcommands:

  * ``generate``  — write N instance specs to disk, no LLM calls.
  * ``rollout``   — run rollouts on existing instances; writes
                    trajectories alongside.

Combined::

  python -m cooperdata.cooperation.cli generate asym_grid -n 50
  python -m cooperdata.cooperation.cli rollout asym_grid \\
      --models alice=gpt-4o,bob=gpt-4o --max-turns 12
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from cooperdata.cooperation.registry import get_task_harness, list_tasks
from cooperdata.cooperation.task import CoopTask

DEFAULT_ROOT = Path("logs")

logger = logging.getLogger("cooperdata.cooperation.cli")


def _parse_models(s: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in s.split(","):
        k, _, v = part.strip().partition("=")
        if not k or not v:
            raise argparse.ArgumentTypeError(
                f"--models entries must look like agent=model, got {part!r}"
            )
        out[k] = v
    return out


def _cmd_generate(args: argparse.Namespace) -> int:
    harness = get_task_harness(args.task, **(args.harness_kwargs or {}))
    out_root = Path(args.out) / args.task
    out_root.mkdir(parents=True, exist_ok=True)
    for i in range(args.n):
        seed = args.seed_start + i
        task = harness.generate(seed=seed, instance_id=f"instance_{seed:04d}")
        path = task.to_dir(out_root)
        print(f"wrote {path}")
    return 0


def _cmd_rollout(args: argparse.Namespace) -> int:
    harness = get_task_harness(args.task, **(args.harness_kwargs or {}))
    root = Path(args.root) / args.task
    instance_dirs = sorted(d for d in root.iterdir() if d.is_dir())
    if args.limit:
        instance_dirs = instance_dirs[: args.limit]
    if not instance_dirs:
        logger.error("no instances under %s", root)
        return 2

    for d in instance_dirs:
        task = CoopTask.from_dir(d)
        logger.info("rollout %s on %s", args.task, task.instance_id)
        traj = harness.rollout(task, models=args.models, max_turns=args.max_turns)
        out = traj.to_dir(d)
        print(
            f"  -> {out} | correct={traj.correct} score={traj.score:.2f} "
            f"turns={len(traj.turns)} cost=${traj.total_cost_usd:.4f}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s | %(message)s")
    p = argparse.ArgumentParser(prog="cooperdata.cooperation")
    sub = p.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("task", choices=list_tasks() or None, help="registered task name")
    common.add_argument(
        "--harness-kwargs",
        type=lambda s: dict(kv.split("=", 1) for kv in s.split(",") if kv),
        default=None,
        help="comma-separated harness ctor kwargs, e.g. n=4",
    )

    g = sub.add_parser("generate", parents=[common], help="generate instance specs")
    g.add_argument("-n", type=int, default=10)
    g.add_argument("--seed-start", type=int, default=0)
    g.add_argument("--out", default=str(DEFAULT_ROOT))
    g.set_defaults(func=_cmd_generate)

    r = sub.add_parser("rollout", parents=[common], help="run agent rollouts on existing instances")
    r.add_argument("--models", type=_parse_models, required=True, help="agent=model[,agent=model...]")
    r.add_argument("--max-turns", type=int, default=16)
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--root", default=str(DEFAULT_ROOT))
    r.set_defaults(func=_cmd_rollout)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
