"""Convert cooperbench **team-harness** runs into the coop layout.

Cooperbench's `--setting team` runs N agents with a **lead** and one or
more **members** sharing a Redis-backed task list, a shared scratchpad
volume, and (optionally) typed coordination verbs (``coop-request`` /
``coop-respond`` / ``coop-pending``). The team scorer reads
``logs/<run>/team/<repo>/<task_id>/<f1_fN>/`` and writes per-pair
trajectories, patches, an eval, plus the team's coordination state
(``tasks.json`` + ``task_log.json``).

We reshape one team **pair** (2 agents — lead + 1 member) into a 2-agent
cooperation run laid out exactly like cooperbench's coop runner output,
matching the schema introduced by the SWE-chat converter::

    <out>/<run_name>/coop/<repo>/<task_id>/f1_f2/
        agent1_traj.json   # lead       (litellm message log)
        agent1.patch
        agent2_traj.json   # member     (litellm message log)
        agent2.patch
        conversation.json  # inter-agent messages, sorted by timestamp
        result.json        # cooperbench run summary  (+ a "team" block)
        eval.json          # verified pass/fail from held-out tests
        metadata.json      # tasks.json + task_log.json + agent-id map
    <out>/<run_name>/config.json    # run-level
    <out>/<run_name>/summary.json   # run-level

  * **agent1 = lead** — holds the integration responsibility (the
    asymmetric private information in a team run is *who owns the merge*).
  * **agent2 = member** — implements one feature.

Differences from the SWE-chat converter:

  * **No rollout, no network** — the team scorer already ran. We read
    its on-disk outputs and reshape; ``out/`` is purely a function of
    ``logs/<run>/``.
  * **Inter-agent conversation** is rebuilt from the team's
    ``task_log.json`` events (``create`` / ``claim`` / ``update``) plus
    any ``coop-send`` / ``coop-broadcast`` invocations extracted from
    bash tool calls. Each event becomes a typed
    ``{from, to, message, timestamp, kind, channel, task_id, feature_id}``
    entry. Team mode has no structured conversation log because agents
    message peers by running the Redis-backed CLI; this surfaces that
    traffic.
  * **eval.json is ``verified: true``** — cooperbench runs each feature
    pair against held-out tests in a Docker image (no soft annotation).
  * **mini_swe segments preserved losslessly** — the agent trajectory
    file flattens solver segments into a single litellm message list
    *and* keeps the raw ``mini_swe_segments`` + ``mini_swe_info`` under
    nested keys so the original is recoverable.

Only 2-agent pairs are converted; >2-agent dirs are skipped with a
warning (the coop layout is 2-agent by construction).

Usage::

    # Convert a team run to ./data/<run_name>/coop/...
    python -m cooperdata.cooperation.ingest.convert_team \\
        path/to/logs/<run_name> --out data
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TASK_NAME = "cooperbench_team"
SOURCE = "cooperbench-team"
LEAD = "lead"
MEMBER = "member"
AGENT_FRAMEWORK_DEFAULT = "cooperbench-team"
DEFAULT_OUT = Path("data")
FEATURES = [1, 2]
FEATURE_STR = "f1_f2"

# Match ``coop-send`` / ``coop-broadcast`` invocations inside bash
# commands. Conservative — accepts ``--to <id>`` (optional) followed by
# ``-m | --message`` and a quoted message body. mini_swe wraps bash
# commands in a JSON ``{"command": "..."}`` payload inside ``tool_calls``.
_COOP_SEND_RE = re.compile(
    r"coop-(send|broadcast)\s+(?:--to\s+(\S+)\s+)?(?:-m|--message)\s+"
    r"""(?P<q>['"])(?P<msg>.*?)(?P=q)""",
    re.DOTALL,
)


# ---------------------------------------------------------------------------
# Small helpers (kept tiny so the pure builders below are easy to test)
# ---------------------------------------------------------------------------


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        logger.warning("could not parse %s", path)
        return None


def _dump(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, default=str))


def _to_iso(ts: float | str | None) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, str):
        return ts
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _ts_float(ts: Any) -> float | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        return float(ts)
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Mapping team agents → coop slots (agent1 = lead, agent2 = member)
# ---------------------------------------------------------------------------


def agent_index_by_role(team_result: dict[str, Any]) -> dict[str, int]:
    """Return ``{source_agent_id: 1|2}`` mapping lead→1, member→2.

    Prefers the ``lead_agent`` field; for a 2-agent pair the other slot
    is the member. Falls back to natural-sort order if roles are absent
    or the pair has a different cardinality.
    """
    agents = team_result.get("agents") or {}
    lead = team_result.get("lead_agent")
    if lead and lead in agents:
        members = [a for a in agents if a != lead]
        if len(members) == 1:
            return {lead: 1, members[0]: 2}
    if len(agents) == 2:
        ordered = sorted(agents.keys())
        return {ordered[0]: 1, ordered[1]: 2}
    return {}


def _feature_id_for(agent_summary: dict[str, Any]) -> int | None:
    fid = agent_summary.get("feature_id")
    return int(fid) if fid is not None else None


# ---------------------------------------------------------------------------
# Trajectory flattening (mini_swe segments → single litellm message list)
# ---------------------------------------------------------------------------


def flatten_messages(full_traj: dict[str, Any]) -> list[dict[str, Any]]:
    """All solver-segment messages concatenated, preserving litellm shape.

    mini_swe alternates ``solver`` and ``summarizer`` segments;
    summarizer output is a condensed view of the prior solver, so
    skipping them and concatenating solver messages yields a faithful
    turn-by-turn log. The system message from the first segment is kept
    once; subsequent segments' system messages are dropped.

    Falls back to the top-level ``messages`` field for trajectories that
    don't expose a segments list.
    """
    segments = full_traj.get("segments") or []
    solver_segments = [s for s in segments if s.get("kind") == "solver"]
    if not solver_segments:
        return full_traj.get("messages") or []

    out: list[dict[str, Any]] = []
    for i, seg in enumerate(solver_segments):
        for j, m in enumerate(seg.get("messages", [])):
            if j == 0 and m.get("role") == "system" and i > 0:
                continue
            out.append(m)
    return out


# ---------------------------------------------------------------------------
# Conversation reconstruction (the team-mode equivalent of coop send/recv)
# ---------------------------------------------------------------------------


def extract_coop_sends(traj: dict[str, Any], *, from_agent: str) -> list[dict[str, Any]]:
    """Pull ``coop-send`` / ``coop-broadcast`` calls from bash tool calls.

    Team mode has no structured conversation log — agents message peers
    by running the Redis-backed CLI inside a shell. This surfaces that
    traffic so the coop-style ``conversation.json`` reflects actual
    messaging, not just task-list events.
    """
    out: list[dict[str, Any]] = []
    for m in flatten_messages(traj):
        if m.get("role") != "assistant":
            continue
        ts = ((m.get("extra") or {}).get("timestamp")) or 0.0
        for tc in m.get("tool_calls") or []:
            args_raw = ((tc.get("function") or {}).get("arguments")) or ""
            try:
                cmd = json.loads(args_raw).get("command", "") if args_raw else ""
            except (json.JSONDecodeError, AttributeError):
                cmd = args_raw if isinstance(args_raw, str) else ""
            for match in _COOP_SEND_RE.finditer(cmd or ""):
                kind = match.group(1)
                to = match.group(2) or "*"  # broadcast → "*"
                text = match.group("msg")
                out.append(
                    {
                        "from": from_agent,
                        "to": to,
                        "message": text,
                        "timestamp": _to_iso(ts),
                        "channel": "coop-cli",
                        "kind": kind,
                    }
                )
    return out


def conversation_from_task_log(
    task_log: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    role_by_id: dict[str, int],
) -> list[dict[str, Any]]:
    """Each task event becomes a typed conversation entry.

    ``create`` / ``claim`` / ``update`` events carry natural from→to
    semantics: a create targets the assignee (or ``"*"`` for
    unassigned); claim/update is the actor reporting back to the lead.
    """
    title_by_task = {t.get("id"): t.get("title") for t in (tasks or [])}
    assigned_by_task = {
        t.get("id"): (t.get("metadata") or {}).get("assigned_to") or t.get("owner") for t in (tasks or [])
    }
    lead = next((a for a, idx in role_by_id.items() if idx == 1), None)

    out: list[dict[str, Any]] = []
    for ev in task_log or []:
        actor = ev.get("by") or ""
        tid = ev.get("task_id")
        kind = ev.get("kind")
        ts = _to_iso(ev.get("ts"))
        title = ev.get("title") or title_by_task.get(tid, "")
        assignee = assigned_by_task.get(tid)

        if kind == "create":
            to = assignee or "*"
            msg = f"[task-create #{tid}] {title}"
            if assignee:
                msg += f" → assigned to {assignee}"
        elif kind == "claim":
            to = lead or "*"
            msg = f"[task-claim #{tid}] claimed: {title}"
        elif kind == "update":
            to = lead or "*"
            status = ev.get("status") or ""
            note = ev.get("note") or ""
            msg = f"[task-update #{tid}] status={status}" + (f" — {note}" if note else "")
        else:
            continue

        out.append(
            {
                "from": actor or "bench-runner",
                "to": to,
                "message": msg,
                "timestamp": ts,
                "channel": "task-log",
                "kind": kind,
                "task_id": tid,
                "feature_id": role_by_id.get(actor) if actor in role_by_id else None,
            }
        )
    return out


# ---------------------------------------------------------------------------
# Per-agent trajectory + per-pair coop run
# ---------------------------------------------------------------------------


def agent_traj_doc(
    repo: str,
    task_id: int,
    feature_id: int,
    coop_agent_id: str,
    model: str,
    status: str,
    steps: int,
    cost: float,
    messages: list[dict[str, Any]],
    team_block: dict[str, Any],
) -> dict[str, Any]:
    """cooperbench ``agent{N}_traj.json`` shape + a ``team`` block."""
    return {
        "repo": repo,
        "task_id": task_id,
        "feature_id": feature_id,
        "agent_id": coop_agent_id,
        "model": model,
        "status": status,
        "cost": float(cost or 0.0),
        "steps": int(steps or 0),
        "messages": messages,
        "team": team_block,
    }


def _team_block_common(result: dict[str, Any], source_run: str, source_pair_dir: Path) -> dict[str, Any]:
    return {
        "source_run": source_run,
        "source_pair_dir": str(source_pair_dir),
        "lead_agent": result.get("lead_agent"),
        "team_features": result.get("team_features") or {},
        "metrics": result.get("metrics") or {},
        "setting": result.get("setting") or "team",
        "agent_framework": result.get("agent_framework"),
        "model": result.get("model"),
        "duration_seconds": result.get("duration_seconds"),
        "run_id": result.get("run_id"),
    }


def write_pair(pair_dir: Path, out_root: Path, run_name: str, *, source_run_name: str) -> dict[str, Any] | None:
    """Convert one team pair directory. Returns a summary row, or ``None`` on skip."""
    result = _read_json(pair_dir / "result.json")
    if not result:
        logger.warning("skip %s: no result.json", pair_dir)
        return None

    agents = result.get("agents") or {}
    if len(agents) != 2:
        logger.warning("skip %s: only 2-agent pairs supported (got %d)", pair_dir, len(agents))
        return None

    role_by_id = agent_index_by_role(result)
    if set(role_by_id.values()) != {1, 2}:
        logger.warning("skip %s: could not assign agent1/agent2 mapping", pair_dir)
        return None

    inv_role = {idx: src for src, idx in role_by_id.items()}  # {1: src, 2: src}
    src_agent1, src_agent2 = inv_role[1], inv_role[2]

    repo = result.get("repo") or pair_dir.parents[1].name
    task_id = int(result.get("task_id") or 0)
    out_dir = out_root / run_name / "coop" / repo / str(task_id) / FEATURE_STR
    out_dir.mkdir(parents=True, exist_ok=True)

    eval_doc = _read_json(pair_dir / "eval.json") or {}
    tasks_doc = _read_json(pair_dir / "tasks.json") or []
    task_log_doc = _read_json(pair_dir / "task_log.json") or []

    team_block_common = _team_block_common(result, source_run_name, pair_dir)

    convo: list[dict[str, Any]] = []
    for idx, src_id in inv_role.items():
        summary = agents.get(src_id) or {}
        fid = _feature_id_for(summary)
        # cooperbench writes per-feature_id patch files; rename by index here.
        patch_path = pair_dir / f"agent{fid}.patch" if fid else None
        patch_text = patch_path.read_text() if patch_path and patch_path.exists() else ""
        (out_dir / f"agent{idx}.patch").write_text(patch_text)

        full_traj = _read_json(pair_dir / f"{src_id}_full_traj.json") or {}
        messages = flatten_messages(full_traj)

        agent_doc = agent_traj_doc(
            repo=repo,
            task_id=task_id,
            feature_id=fid or idx,
            coop_agent_id=f"agent{idx}",
            model=result.get("model") or "",
            status=summary.get("status") or "Unknown",
            steps=summary.get("steps") or 0,
            cost=summary.get("cost") or 0.0,
            messages=messages,
            team_block={
                **team_block_common,
                "source_agent_id": src_id,
                "team_role": summary.get("team_role"),
                "source_feature_id": fid,
                "input_tokens": summary.get("input_tokens", 0),
                "output_tokens": summary.get("output_tokens", 0),
                "cache_read_tokens": summary.get("cache_read_tokens", 0),
                "cache_write_tokens": summary.get("cache_write_tokens", 0),
                "patch_lines": summary.get("patch_lines", 0),
            },
        )
        # Preserve the full mini_swe segments / info losslessly.
        agent_doc["mini_swe_segments"] = full_traj.get("segments")
        agent_doc["mini_swe_info"] = full_traj.get("info")
        agent_doc["mini_swe_trajectory_format"] = full_traj.get("trajectory_format")
        _dump(out_dir / f"agent{idx}_traj.json", agent_doc)

        convo.extend(extract_coop_sends(full_traj, from_agent=f"agent{idx}"))

    convo.extend(conversation_from_task_log(task_log_doc, tasks_doc, role_by_id))
    convo.sort(key=lambda m: (_ts_float(m.get("timestamp")) or 0.0))
    _dump(out_dir / "conversation.json", convo)

    correct = bool(eval_doc.get("both_passed"))
    apply_status = eval_doc.get("apply_status") or {}
    merge = eval_doc.get("merge") or {}

    def _coop_agent_summary(idx: int) -> dict[str, Any]:
        src = inv_role[idx]
        summary = agents.get(src) or {}
        return {
            "feature_id": _feature_id_for(summary) or idx,
            "status": summary.get("status") or "Unknown",
            "cost": float(summary.get("cost") or 0.0),
            "steps": int(summary.get("steps") or 0),
            "input_tokens": int(summary.get("input_tokens") or 0),
            "output_tokens": int(summary.get("output_tokens") or 0),
            "cache_read_tokens": int(summary.get("cache_read_tokens") or 0),
            "cache_write_tokens": int(summary.get("cache_write_tokens") or 0),
            "patch_lines": int(summary.get("patch_lines") or 0),
            "error": summary.get("error"),
        }

    log_dir_rel = str(Path(run_name) / "coop" / repo / str(task_id) / FEATURE_STR)
    coop_result = {
        "repo": repo,
        "task_id": task_id,
        "features": FEATURES,
        "setting": "coop",
        "run_id": result.get("run_id"),
        "run_name": run_name,
        "agent_framework": result.get("agent_framework"),
        "model": result.get("model"),
        "started_at": result.get("started_at"),
        "ended_at": result.get("ended_at"),
        "duration_seconds": result.get("duration_seconds") or 0.0,
        "agents": {f"agent{idx}": _coop_agent_summary(idx) for idx in (1, 2)},
        "total_cost": float(result.get("total_cost") or 0.0),
        "total_steps": int(result.get("total_steps") or 0),
        "messages_sent": len(convo),
        "log_dir": log_dir_rel,
        "team": {
            **team_block_common,
            "source_features": [
                _feature_id_for(agents.get(src_agent1) or {}),
                _feature_id_for(agents.get(src_agent2) or {}),
            ],
            "apply_status": apply_status,
            "merge_status": merge.get("status"),
            "merge_strategy": merge.get("strategy"),
        },
    }
    _dump(out_dir / "result.json", coop_result)

    coop_eval = {
        "correct": correct,
        "score": 1.0 if correct else 0.0,
        "eval": "pass" if correct else "fail",
        "verified": True,
        "eval_source": "cooperbench_held_out_tests",
        "both_passed": correct,
        "feature1": eval_doc.get("feature1"),
        "feature2": eval_doc.get("feature2"),
        "apply_status": apply_status,
        "merge": merge,
        "error": eval_doc.get("error"),
        "evaluated_at": eval_doc.get("evaluated_at"),
    }
    _dump(out_dir / "eval.json", coop_eval)

    metadata = {
        "source": SOURCE,
        "source_run": source_run_name,
        "source_pair_dir": str(pair_dir),
        "task_name": TASK_NAME,
        "repo": repo,
        "task_id": task_id,
        "features": FEATURES,
        "source_features": [
            _feature_id_for(agents.get(src_agent1) or {}),
            _feature_id_for(agents.get(src_agent2) or {}),
        ],
        "team_features": result.get("team_features") or {},
        "lead_agent": result.get("lead_agent"),
        "metrics": result.get("metrics") or {},
        "agent_framework": result.get("agent_framework"),
        "model": result.get("model"),
        "started_at": result.get("started_at"),
        "ended_at": result.get("ended_at"),
        "duration_seconds": result.get("duration_seconds"),
        "agent_id_mapping": {f"agent{idx}": inv_role[idx] for idx in (1, 2)},
        "tasks": tasks_doc,
        "task_log": task_log_doc,
        "converted_at": datetime.now(tz=timezone.utc).isoformat(),
    }
    _dump(out_dir / "metadata.json", metadata)

    return {
        "task": f"{repo}/{task_id}/{','.join(str(f) for f in FEATURES)}",
        "source_pair_dir": str(pair_dir),
        "status": "completed",
        "cost": float(result.get("total_cost") or 0.0),
        "eval": "pass" if correct else "fail",
        "score": 1.0 if correct else 0.0,
    }


# ---------------------------------------------------------------------------
# Run-level + driver
# ---------------------------------------------------------------------------


def _iter_pair_dirs(team_root: Path):
    """Yield ``<repo>/<task_id>/<f1_fN>/`` directories in stable order."""
    for repo_dir in sorted(p for p in team_root.iterdir() if p.is_dir()):
        for task_dir in sorted(p for p in repo_dir.iterdir() if p.is_dir()):
            yield from sorted(p for p in task_dir.iterdir() if p.is_dir())


def write_run_level(
    out_root: Path,
    run_name: str,
    *,
    source_config: dict[str, Any],
    source_summary: dict[str, Any],
    source_run_name: str,
    started_at: str,
    rows: list[dict[str, Any]],
) -> None:
    """Write run-level ``config.json`` + ``summary.json`` (cooperbench shape)."""
    run_root = out_root / run_name
    run_root.mkdir(parents=True, exist_ok=True)
    _dump(
        run_root / "config.json",
        {
            "run_name": run_name,
            "agent_framework": source_config.get("agent_framework") or AGENT_FRAMEWORK_DEFAULT,
            "model": source_config.get("model"),
            "setting": "coop",
            "source": SOURCE,
            "source_run": source_run_name,
            "source_config": source_config,
            "total_tasks": len(rows),
            "started_at": started_at,
        },
    )
    graded = [r for r in rows if r["eval"] in ("pass", "fail")]
    passed = sum(1 for r in rows if r["eval"] == "pass")
    _dump(
        run_root / "summary.json",
        {
            "run_name": run_name,
            "completed_at": datetime.now(tz=timezone.utc).isoformat(),
            "source": SOURCE,
            "source_run": source_run_name,
            "total_tasks": len(rows),
            "completed": len(rows),
            "pass_rate": (passed / len(graded)) if graded else None,
            "total_cost": sum(r["cost"] for r in rows),
            "results": rows,
            "source_summary": source_summary,
        },
    )


def convert_run(source_run: Path, out_root: Path, *, run_name: str | None = None) -> dict[str, Any]:
    """Convert every pair under ``logs/<run>/team/`` into the coop layout."""
    team_root = source_run / "team"
    if not team_root.is_dir():
        raise SystemExit(f"no team dir: {team_root}")

    run_name = run_name or source_run.name
    source_run_name = source_run.name
    started_at = datetime.now(tz=timezone.utc).isoformat()

    rows: list[dict[str, Any]] = []
    for pair_dir in _iter_pair_dirs(team_root):
        row = write_pair(pair_dir, out_root, run_name, source_run_name=source_run_name)
        if row:
            rows.append(row)
            logger.info("converted %s → %s (%s)", pair_dir, row["task"], row["eval"])

    write_run_level(
        out_root,
        run_name,
        source_config=_read_json(source_run / "config.json") or {},
        source_summary=_read_json(source_run / "summary.json") or {},
        source_run_name=source_run_name,
        started_at=started_at,
        rows=rows,
    )

    graded = [r for r in rows if r["eval"] in ("pass", "fail")]
    passed = sum(1 for r in rows if r["eval"] == "pass")
    return {
        "run_name": run_name,
        "rows": rows,
        "pass_rate": (passed / len(graded)) if graded else None,
    }


def run(args: argparse.Namespace) -> int:
    res = convert_run(args.source_run, args.out, run_name=args.run_name)
    print(json.dumps(res, indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_run", type=Path, help="path to logs/<run>/ (must contain team/)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output root (default: ./data)")
    parser.add_argument(
        "--run-name",
        type=str,
        default=None,
        help="override run name in output (default: source dir name)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
