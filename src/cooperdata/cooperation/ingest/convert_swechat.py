"""Convert SWE-chat sessions into cooperbench coop run logs.

SWE-chat (``SALT-NLP/SWE-chat``) records **real human↔AI coding
sessions**: one developer and one AI coding assistant (Claude Code,
Codex, Gemini CLI, …) working in a repo. Each session is a transcript
of user prompts, assistant responses, thinking, tool calls, and the git
diff that resulted.

We reshape one session into a 2-agent cooperation run laid out exactly
like cooperbench's coop runner output::

    <out>/<run_name>/coop/<repo>_task/<task_id>/f1_f2/
        agent1_traj.json   # human    (feature 1)
        agent1.patch
        agent2_traj.json   # assistant (feature 2)  — litellm message log
        agent2.patch
        conversation.json  # inter-agent messages, sorted by timestamp
        result.json        # cooperbench run summary  (+ a "swechat" block)
        eval.json          # soft grade from session_success (unverified)
        metadata.json      # full SWE-chat metadata for this session
    <out>/<run_name>/config.json    # run-level
    <out>/<run_name>/summary.json   # run-level

  * **agent1 = human** — holds the task intent and acceptance criteria
    (the asymmetric private information).
  * **agent2 = assistant** — has tool access and does the editing.

The two communicate the way cooperbench's coop agents do: by messages.
Every human ``user_prompt`` is injected into the assistant's message log
as ``[Message from human]: …``; every assistant ``assistant_response``
is a reply the human receives as ``[Message from assistant]: …``. The
assistant's tool calls and thinking become standard litellm
``assistant``/``tool`` messages (``tool_calls`` + ``extra.actions`` +
``tool``-role results) — its private work between messages.

Three things are grounded in the actual dataset rather than guessed
(verified against the parquet tables, not invented heuristics):

  * **Agent asked the human something** — agents have no ask-user tool,
    so a genuine question surfaces as a response ending in '?'
    (``asked_question``; ~17.6% of responses). Status reports don't.
  * **What the human's reply is** — carried straight from SWE-chat's own
    ``prompt_intent`` / ``prompt_pushback`` annotations (e.g. ~30% of all
    prompts are ``correction``s — the main steering signal).
  * **Injected pseudo-prompts** — ~13% of ``user_prompt`` rows are slash-
    command expansions (``<command-message>…``), queued
    ``<task-notification>`` payloads, or ``[Request interrupted …]``
    markers, not the human talking. These are dropped from the dialogue
    and counted in ``metadata["injected_prompts_skipped"]``.

There is **no rollout** — the session already happened. We grade from
SWE-chat's LLM-annotated ``session_success`` (0–100): ``score`` is that
value scaled to ``[0, 1]``; ``correct`` is ``success >= threshold``.
This is a soft label, not a verified test pass — SWE-chat ships no
held-out tests, so ``eval.json`` is marked ``verified: false``.

The pure builders take already-fetched rows so they're testable with no
network. The duckdb layer reads the Hugging Face parquet tables *with
predicate pushdown* (or a local ``--data-dir`` cache).

Usage::

    # Convert 20 successful Claude Code sessions into ./data/swechat/
    python -m cooperdata.cooperation.ingest.convert_swechat \\
        --agent "Claude Code" --min-success 70 --limit 20

    # From a locally-downloaded parquet cache (much faster)
    python -m cooperdata.cooperation.ingest.convert_swechat \\
        --data-dir .scratch_swechat --session-id <uuid>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import os
import re
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from cooperdata.cooperation.task import CoopTask

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TASK_NAME = "swechat"
SOURCE = "swe-chat"
HUMAN = "human"
ASSISTANT = "assistant"
AGENT_FRAMEWORK = "swe-chat-recorded"
DEFAULT_DATASET = "SALT-NLP/SWE-chat"
DEFAULT_OUT = Path("data")
DEFAULT_RUN_NAME = "swechat"
DEFAULT_SUCCESS_THRESHOLD = 70.0
FEATURES = [1, 2]              # 1 = human, 2 = assistant
FEATURE_STR = "f1_f2"
# tool_use input and tool_result text can be large; truncate in the rendered
# message log (full structured tool input is kept in extra.actions).
MAX_TOOL_CHARS = 4000

# Columns we pull per conversation turn.
_TURN_COLS = (
    "turn_number",
    "role",
    "turn_type",
    "is_conversational",
    "content",
    "model",
    "tool_name",
    "tool_call_id",
    "tool_input_json",
    "file_path",
    "command",
    "input_tokens",
    "output_tokens",
    "timestamp",
    # SWE-chat's own LLM annotations on user prompts — authoritative
    # characterization of what the human's message *is*. ~97%/93% coverage.
    "prompt_intent",
    "prompt_pushback",
)

# Some rows are tagged turn_type=user_prompt + is_conversational but are not
# the human speaking: slash-command expansions, queued task-notification
# payloads, and interrupt markers (~13% of user_prompt rows in the dataset).
# They double-count or inject machine text into the dialogue, so we drop them
# from the inter-agent conversation (and count them in metadata). A bare slash
# command the human typed ("/implement_plan @plan.md") is genuine and kept;
# only its "<command-message>…" expansion twin is dropped.
_INJECTED_PROMPT_PREFIXES = (
    "<command-message>",
    "<command-name>",
    "<local-command",
    "<task-notification>",
    "[Request interrupted",
)


def _is_injected_prompt(content: str) -> bool:
    """True if a user_prompt row is system-injected, not a human message."""
    return (content or "").lstrip().startswith(_INJECTED_PROMPT_PREFIXES)


def _asked_question(content: str) -> bool:
    """Empirical 'the agent asked the human something' detector.

    In SWE-chat, agents have no explicit ask-user tool — a genuine
    question shows up as a response ending in '?'. This fires on ~17.6%
    of assistant responses (e.g. "Want me to also run the build?"),
    versus status reports ("All done.", "Merged.") which don't.
    """
    return (content or "").rstrip().endswith("?")


# ---------------------------------------------------------------------------
# Small data hygiene helpers
# ---------------------------------------------------------------------------

def _clean_scalar(v: Any) -> Any:
    """Map pandas null sentinels (NaN/NaT) to ``None`` (NaN is invalid JSON)."""
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    try:
        import pandas as pd

        res = pd.isna(v)
        if isinstance(res, bool) and res:
            return None
    except (ImportError, ValueError, TypeError):
        pass
    return v


def _clean_record(rec: dict[str, Any]) -> dict[str, Any]:
    return {k: _clean_scalar(v) for k, v in rec.items()}


def _as_list(v: Any) -> list:
    if v is None:
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, str):
        try:
            parsed = json.loads(v)
            return parsed if isinstance(parsed, list) else [v]
        except json.JSONDecodeError:
            return [v]
    try:
        return list(v)
    except TypeError:
        return [v]


def _truncate(s: str | None, limit: int = MAX_TOOL_CHARS) -> str:
    s = s or ""
    return s if len(s) <= limit else s[:limit] + f"… [+{len(s) - limit} chars]"


def _to_iso(ts: Any) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, str):
        return ts
    try:
        return ts.isoformat()
    except AttributeError:
        return str(ts)


def _ts_float(ts: Any) -> float | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        return float(ts)
    try:
        return ts.timestamp()
    except AttributeError:
        try:
            return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None


def repo_name_for(repo_id: str) -> str:
    """``owner/repo`` → cooperbench repo dir, e.g. ``dottxt-ai/outlines`` →
    ``dottxt_ai_outlines_task`` (owner kept; SWE-chat spans many owners)."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (repo_id or "unknown_unknown")).strip("_").lower()
    return f"{slug}_task"


def task_id_for(session_id: str) -> int:
    """Stable integer task id derived from the session UUID (32-bit)."""
    return int(hashlib.sha1(session_id.encode()).hexdigest()[:8], 16)


def run_dir_for(out_root: Path, run_name: str, repo_id: str, session_id: str) -> Path:
    """The run directory a session writes to (used for resume / dedup)."""
    return (out_root / run_name / "coop" / repo_name_for(repo_id)
            / str(task_id_for(session_id)) / FEATURE_STR)


def patch_attribution(files_touched: list[str], patch_files: list[str]) -> tuple[float | None, str]:
    """How well the commit patch matches what the agent actually edited.

    The Entire CLI commits the whole working-tree diff at checkpoint time, so
    the patch can include pre-existing uncommitted work the session never
    touched (or, occasionally, miss the session's edits). We compare the
    agent's ``files_touched`` against the patch's files and label the result:
    ``matched`` (≥80% of touched files are in the patch), ``partial`` (>0),
    ``mismatch`` (0 — patch is unrelated, ~3% of sessions), ``no_patch`` /
    ``unknown`` when either side is empty. ~90% of sessions are ``matched``.
    """
    touched, patch = set(files_touched or []), set(patch_files or [])
    if not patch:
        return None, "no_patch"
    if not touched:
        return None, "unknown"
    overlap = len(touched & patch) / len(touched)
    label = "matched" if overlap >= 0.8 else ("mismatch" if overlap == 0 else "partial")
    return round(overlap, 3), label


# ---------------------------------------------------------------------------
# Grading (soft label from session_success)
# ---------------------------------------------------------------------------

def grade_success(
    session_success: float | None,
    *,
    threshold: float = DEFAULT_SUCCESS_THRESHOLD,
) -> tuple[bool | None, float | None]:
    """Map SWE-chat ``session_success`` (0–100) to ``(correct, score)``.

    ``score`` is the annotation scaled to ``[0, 1]``; ``correct`` is
    ``success >= threshold``. Returns ``(None, None)`` for unannotated
    sessions so the run carries a missing grade rather than a fake one.
    """
    if session_success is None:
        return None, None
    val = float(session_success)
    score = max(0.0, min(1.0, val / 100.0))
    return val >= threshold, score


# ---------------------------------------------------------------------------
# System prompts (asymmetry lives here) + CoopTask
# ---------------------------------------------------------------------------

_COMM_NOTE = (
    "The human and assistant communicate by messages. The assistant receives "
    "the human's instructions as '[Message from human]: ...' and replies with "
    "messages the human reads as '[Message from assistant]: ...'. The "
    "assistant's tool calls and thinking are its private work between messages."
)


def _human_system_prompt(repo_id: str, branch: str, persona: str | None) -> str:
    persona_line = f"\nYour observed interaction style: {persona}." if persona else ""
    return (
        f"You are the human developer on the repository {repo_id} "
        f"(branch {branch}). You have a coding goal and you direct an AI "
        "coding assistant to carry it out. You hold the private information "
        "the assistant lacks: the intent behind each request, your knowledge "
        "of the codebase, and the criteria for when the work is done. "
        "You do not edit files yourself — you instruct the assistant, answer "
        "its questions, and judge whether it succeeded.\n"
        f"{_COMM_NOTE}{persona_line}"
    )


def _assistant_system_prompt(
    repo_id: str, branch: str, agent: str, model: str, tools: list[str]
) -> str:
    tool_line = f" Tools available this session: {', '.join(tools)}." if tools else ""
    return (
        f"You are {agent} (model {model}), an AI coding assistant working in "
        f"the repository {repo_id} (branch {branch}). You have direct access "
        "to the codebase through tools: reading and editing files, running "
        f"shell commands, and searching.{tool_line} You collaborate with a "
        "human developer who holds the task intent and the acceptance "
        "criteria. Carry out their requests with your tools and report back "
        "or ask clarifying questions by messaging the human.\n"
        f"{_COMM_NOTE}\n"
        "This is a faithful recording of a real session; treat the human's "
        "messages as the ground-truth task specification."
    )


def build_coop_task(
    session: dict[str, Any],
    *,
    patch: str = "",
    commit_shas: list[str] | None = None,
    files_changed: list[str] | None = None,
    total_additions: int | None = None,
    total_deletions: int | None = None,
    tools_used: list[str] | None = None,
    dataset: str = DEFAULT_DATASET,
    revision: str = "main",
    success_threshold: float = DEFAULT_SUCCESS_THRESHOLD,
) -> CoopTask:
    """Build a :class:`CoopTask` from a SWE-chat ``sessions`` row.

    Used internally to hold the per-agent system prompts, the held-back
    solution (the diff + ``session_success``), and the full SWE-chat
    metadata. The instance_id is the SWE-chat ``session_id``.
    """
    sid = str(session["session_id"])
    repo_id = session.get("repo_id") or "unknown/unknown"
    branch = session.get("branch") or "unknown"
    agent = session.get("agent") or "AI assistant"
    model = session.get("model") or "unknown"
    tools_used = tools_used or []
    success = session.get("session_success")

    solution = {
        "patch": patch,
        "commit_shas": commit_shas or [],
        "files_changed": files_changed or [],
        "total_additions": total_additions,
        "total_deletions": total_deletions,
        "session_success": success,
        "agent_percentage": session.get("agent_percentage"),
    }

    return CoopTask(
        instance_id=sid,
        task_name=TASK_NAME,
        agents=[HUMAN, ASSISTANT],
        system_prompts={
            HUMAN: _human_system_prompt(repo_id, branch, session.get("user_persona")),
            ASSISTANT: _assistant_system_prompt(repo_id, branch, agent, model, tools_used),
        },
        public_obs={
            "repo_id": repo_id,
            "branch": branch,
            "agent": agent,
            "model": model,
            "strategy": session.get("strategy"),
            "cli_version": session.get("cli_version"),
            "files_touched": _as_list(session.get("files_touched")),
            "tools_used": tools_used,
            "communication": _COMM_NOTE,
        },
        solution=solution,
        metadata={
            # Not a seed-generated instance: SWE-chat sessions are recorded,
            # so we key on the immutable session_id instead of a seed.
            "source": SOURCE,
            "dataset": dataset,
            "revision": revision,
            "session_id": sid,
            "repo_id": repo_id,
            "agent": agent,
            "model": model,
            "strategy": session.get("strategy"),
            "cli_version": session.get("cli_version"),
            "created_at": _to_iso(session.get("created_at")),
            "duration_seconds": session.get("duration_seconds"),
            "turn_count": session.get("turn_count"),
            "prompt_count": session.get("prompt_count"),
            "tool_call_count": session.get("tool_call_count"),
            "files_touched_count": session.get("files_touched_count"),
            "agent_percentage": session.get("agent_percentage"),
            "session_success": success,
            "user_persona": session.get("user_persona"),
            "input_tokens": session.get("input_tokens"),
            "output_tokens": session.get("output_tokens"),
            "success_threshold": success_threshold,
            "converted_at": datetime.now().isoformat(),
        },
    )


# ---------------------------------------------------------------------------
# Session parser: SWE-chat turns → litellm message logs + conversation
# ---------------------------------------------------------------------------

def resolve_assistant_model(turns: list[dict[str, Any]], session: dict[str, Any]) -> str:
    """The assistant's model: the most common one across its responses.

    SWE-chat stores ``model`` per turn (a session can switch models), so
    the session row's ``model`` is often null — read it off the
    ``assistant_response`` rows instead.
    """
    seen = Counter(
        r.get("model")
        for r in turns
        if r.get("turn_type") == "assistant_response" and r.get("model")
    )
    if seen:
        return seen.most_common(1)[0][0]
    return session.get("model") or "unknown"


def parse_session(
    task: CoopTask,
    turns: list[dict[str, Any]],
    session: dict[str, Any],
    *,
    success_threshold: float = DEFAULT_SUCCESS_THRESHOLD,
    tool_inputs: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Walk the turns once → litellm message logs + conversation + signals.

    ``tool_inputs`` maps ``tool_call_id`` → ``{"name", "arguments"}`` recovered
    from the raw transcript. It fills in the real tool arguments that
    ``conversations.parquet`` drops for ~19% of calls (parallel tool calls keep
    only one ``tool_use`` row). Falls back to the conversations row, then to a
    synthesized empty call, when a transcript entry is missing.

    Returns a dict with: ``agent1_messages`` (human), ``agent2_messages``
    (assistant, litellm tool-calling format), ``conversation``, the grade
    (``correct``/``score``), the resolved ``assistant_model``, per-agent
    ``steps``, timing, and derived cooperation ``signals``.
    """
    turns = sorted(turns, key=lambda r: r.get("turn_number", 0))
    tool_inputs = tool_inputs or {}
    assistant_model = resolve_assistant_model(turns, session)

    a_msgs: list[dict[str, Any]] = [{"role": "system", "content": task.system_prompts[ASSISTANT]}]
    h_msgs: list[dict[str, Any]] = [{"role": "system", "content": task.system_prompts[HUMAN]}]
    conversation: list[dict[str, Any]] = []

    injected_skipped = 0
    pushback_counts: Counter[str] = Counter()
    intent_counts: Counter[str] = Counter()
    n_questions = 0

    last_prompt_tn = max(
        (r["turn_number"] for r in turns
         if r.get("turn_type") == "user_prompt" and not _is_injected_prompt(r.get("content") or "")),
        default=-1,
    )

    # Tool batch: Claude Code issues several tool calls in one assistant turn
    # (parallel), answered by a run of tool_results. SWE-chat sometimes records
    # fewer tool_use rows than results, so we collect a whole batch and emit ONE
    # assistant message whose `tool_calls` array covers every result id (calls
    # missing a tool_use row are synthesized), keeping the litellm log valid.
    thinking_buf: list[str] = []
    calls_buf: list[dict[str, Any]] = []
    results_buf: list[dict[str, Any]] = []

    def _flush_batch() -> None:
        nonlocal thinking_buf, calls_buf, results_buf
        if not calls_buf and not results_buf:
            if thinking_buf:  # thinking with no tool calls → a plain assistant message
                a_msgs.append({"role": "assistant", "content": "\n".join(thinking_buf)})
                thinking_buf = []
            return
        calls_by_id = {c.get("tool_call_id") or f"call_{c.get('turn_number')}": c for c in calls_buf}
        # Fall back to the batch's known tool name for synthesized calls.
        known = Counter(c.get("tool_name") for c in calls_buf if c.get("tool_name"))
        default_name = known.most_common(1)[0][0] if known else "tool"

        tool_calls: list[dict[str, Any]] = []
        seen: set[str] = set()

        def _emit_call(cid: str, src: dict | None, res: dict | None) -> None:
            seen.add(cid)
            ti = tool_inputs.get(cid)
            name = (
                (ti.get("name") if ti else None)
                or (src.get("tool_name") if src else None)
                or (res.get("tool_name") if res else None)
                or default_name
            )
            # Prefer the transcript's full input; fall back to the conversations
            # row; "{}" only when neither source has it.
            args = (ti.get("arguments") if ti else None) or (src.get("tool_input_json") if src else None) or "{}"
            tool_calls.append({"id": cid, "type": "function",
                               "function": {"name": name, "arguments": args}})

        for res in results_buf:
            rid = res.get("tool_call_id") or ""
            _emit_call(rid, calls_by_id.get(rid), res)
        # Real calls that never got a result still need to appear (with a
        # placeholder result) so each tool_call is answered.
        orphan_calls = [(cid, c) for cid, c in calls_by_id.items() if cid not in seen]
        for cid, c in orphan_calls:
            _emit_call(cid, c, None)

        a_msgs.append({
            "role": "assistant",
            "content": ("\n".join(thinking_buf) or None),
            "tool_calls": tool_calls,
        })
        for res in results_buf:
            a_msgs.append({"role": "tool", "tool_call_id": res.get("tool_call_id") or "",
                           "content": _truncate(res.get("content"))})
        for cid, _c in orphan_calls:
            a_msgs.append({"role": "tool", "tool_call_id": cid,
                           "content": "(no tool result recorded)"})
        thinking_buf, calls_buf, results_buf = [], [], []

    for r in turns:
        tt = r.get("turn_type")
        content = r.get("content") or ""
        ts = _to_iso(r.get("timestamp"))

        if tt == "user_prompt":
            if _is_injected_prompt(content):
                injected_skipped += 1
                continue
            _flush_batch()
            intent = r.get("prompt_intent")
            pushback = r.get("prompt_pushback")
            if pushback:
                pushback_counts[pushback] += 1
            if intent:
                intent_counts[intent] += 1
            a_msgs.append({"role": "user", "content": f"[Message from {HUMAN}]: {content}"})
            h_msgs.append({"role": "assistant", "content": content,
                           "extra": {"intent": intent, "pushback": pushback}})
            conversation.append({
                "from": HUMAN, "to": ASSISTANT, "message": content,
                "timestamp": ts, "feature_id": 1, "intent": intent, "pushback": pushback,
            })

        elif tt == "assistant_thinking":
            if results_buf:           # thinking after results starts a new step
                _flush_batch()
            thinking_buf.append(content)

        elif tt == "tool_use":
            if results_buf:           # a new call batch begins after the prior results
                _flush_batch()
            calls_buf.append(r)

        elif tt == "tool_result":
            results_buf.append(r)

        elif tt == "assistant_response":
            _flush_batch()
            wait = r["turn_number"] < last_prompt_tn
            asked = _asked_question(content)
            if asked:
                n_questions += 1
            a_msgs.append({"role": "assistant", "content": content,
                           "extra": {"asked_question": asked, "wait": wait}})
            h_msgs.append({"role": "user", "content": f"[Message from {ASSISTANT}]: {content}"})
            conversation.append({
                "from": ASSISTANT, "to": HUMAN, "message": content,
                "timestamp": ts, "feature_id": 2, "wait": wait, "asked_question": asked,
            })

        # other turn_types (system_injected, summary, system_event,
        # file_snapshot, progress, queue_operation) are skipped.

    _flush_batch()  # trailing tool batch (e.g. a final commit)

    correct, score = grade_success(session.get("session_success"), threshold=success_threshold)

    created = session.get("created_at")
    started_at = _to_iso(created) or datetime.now().isoformat()
    ended_at = started_at
    dur = session.get("duration_seconds")
    if isinstance(dur, (int, float)):
        try:
            ended_at = (
                datetime.fromisoformat(started_at.replace("Z", "+00:00")) + timedelta(seconds=float(dur))
            ).isoformat()
        except ValueError:
            pass

    n_human = sum(1 for m in conversation if m["from"] == HUMAN)
    n_assistant = sum(1 for m in conversation if m["from"] == ASSISTANT)
    # steps = model turns (cooperbench semantics): every assistant message,
    # including each tool-calling turn.
    steps_human = sum(1 for m in h_msgs if m["role"] == "assistant")
    steps_assistant = sum(1 for m in a_msgs if m["role"] == "assistant")

    return {
        "agent1_messages": h_msgs,
        "agent2_messages": a_msgs,
        "conversation": conversation,
        "assistant_model": assistant_model,
        "correct": correct,
        "score": score,
        "started_at": started_at,
        "ended_at": ended_at,
        "steps": {1: steps_human, 2: steps_assistant},
        "signals": {
            "n_human_messages": n_human,
            "n_assistant_messages": n_assistant,
            "n_agent_questions": n_questions,
            "pushback_counts": dict(pushback_counts),
            "intent_counts": dict(intent_counts),
            "injected_prompts_skipped": injected_skipped,
        },
    }


def convert_session(
    session: dict[str, Any],
    turns: list[dict[str, Any]],
    *,
    patch: str = "",
    commit_shas: list[str] | None = None,
    files_changed: list[str] | None = None,
    total_additions: int | None = None,
    total_deletions: int | None = None,
    dataset: str = DEFAULT_DATASET,
    revision: str = "main",
    success_threshold: float = DEFAULT_SUCCESS_THRESHOLD,
    tool_inputs: dict[str, dict[str, Any]] | None = None,
) -> tuple[CoopTask, dict[str, Any]]:
    """End-to-end pure conversion: rows → (task, parsed)."""
    tools_used = sorted(
        {r["tool_name"] for r in turns if r.get("turn_type") == "tool_use" and r.get("tool_name")}
    )
    # Normalize pandas nulls (NaN/NaT → None) so direct callers are as safe
    # as the fetch layer. The session row's model is usually null (model is
    # per-turn); resolve it from the turns so prompts/metadata stay consistent.
    session = _clean_record({**session, "model": resolve_assistant_model(turns, session)})
    task = build_coop_task(
        session,
        patch=patch,
        commit_shas=commit_shas,
        files_changed=files_changed,
        total_additions=total_additions,
        total_deletions=total_deletions,
        tools_used=tools_used,
        dataset=dataset,
        revision=revision,
        success_threshold=success_threshold,
    )
    parsed = parse_session(task, turns, session, success_threshold=success_threshold,
                           tool_inputs=tool_inputs)
    return task, parsed


# ---------------------------------------------------------------------------
# Writer: cooperbench coop run layout
# ---------------------------------------------------------------------------

def _dump(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, default=str))


def _agent_traj(repo: str, task_id: int, feature_id: int, model: str,
                status: str, steps: int, messages: list[dict],
                swechat: dict[str, Any]) -> dict[str, Any]:
    """cooperbench agent{N}_traj.json shape (+ a 'swechat' provenance block)."""
    return {
        "repo": repo,
        "task_id": task_id,
        "feature_id": feature_id,
        "agent_id": f"agent{feature_id}",
        "model": model,
        "status": status,
        "cost": 0.0,
        "steps": steps,
        "messages": messages,
        "swechat": swechat,
    }


def write_run(
    task: CoopTask,
    parsed: dict[str, Any],
    session: dict[str, Any],
    *,
    out_root: Path,
    run_name: str = DEFAULT_RUN_NAME,
) -> tuple[Path, dict[str, Any]]:
    """Write one session as a cooperbench coop run. Returns (run_dir, summary_row)."""
    session = _clean_record(session)
    sid = task.instance_id
    repo = repo_name_for(task.public_obs["repo_id"])
    tid = task_id_for(sid)
    run_dir = out_root / run_name / "coop" / repo / str(tid) / FEATURE_STR
    run_dir.mkdir(parents=True, exist_ok=True)

    sol = task.solution
    patch = sol.get("patch", "") or ""
    correct, score = parsed["correct"], parsed["score"]
    status = "Completed"
    eval_str = "pass" if correct else ("fail" if correct is False else "unknown")

    # Does the patch actually correspond to what the agent edited this session?
    files_touched = _as_list(session.get("files_touched"))
    overlap, attribution = patch_attribution(files_touched, sol.get("files_changed") or [])

    swechat_block = {
        "session_id": sid,
        "repo_id": task.public_obs["repo_id"],
        "agent": task.public_obs["agent"],
        "assistant_model": parsed["assistant_model"],
        "session_success": sol.get("session_success"),
        "score": score,
        "correct": correct,
        "agent_percentage": sol.get("agent_percentage"),
        "user_persona": task.metadata.get("user_persona"),
        # Patch reliability: the checkpoint commit can capture pre-existing
        # uncommitted work, so flag how well it matches the session's edits.
        "patch_attribution": attribution,
        "patch_file_overlap": overlap,
        **parsed["signals"],
    }

    # Per-agent trajectories (litellm message logs).
    _dump(run_dir / "agent1_traj.json", _agent_traj(
        repo, tid, 1, "human", status, parsed["steps"][1],
        parsed["agent1_messages"], swechat_block))
    _dump(run_dir / "agent2_traj.json", _agent_traj(
        repo, tid, 2, parsed["assistant_model"], status, parsed["steps"][2],
        parsed["agent2_messages"], swechat_block))

    # Patches: the assistant authored the code (agent2); the human (agent1)
    # wrote no diff of its own. Attribution detail lives in metadata.json.
    (run_dir / "agent2.patch").write_text(patch)
    (run_dir / "agent1.patch").write_text("")

    # Inter-agent messages, sorted by timestamp (cooperbench conversation.json).
    convo = sorted(parsed["conversation"], key=lambda m: (_ts_float(m.get("timestamp")) or 0.0))
    _dump(run_dir / "conversation.json", convo)

    # Run summary (cooperbench result.json shape + a swechat block).
    def _agent_summary(fid: int, model: str, patch_text: str) -> dict[str, Any]:
        return {
            "feature_id": fid,
            "status": status,
            "cost": 0.0,
            "steps": parsed["steps"][fid],
            "input_tokens": (session.get("input_tokens") or 0) if fid == 2 else 0,
            "output_tokens": (session.get("output_tokens") or 0) if fid == 2 else 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
            "patch_lines": len(patch_text.splitlines()),
            "error": None,
        }

    log_dir_rel = str(Path(run_name) / "coop" / repo / str(tid) / FEATURE_STR)
    result = {
        "repo": repo,
        "task_id": tid,
        "features": FEATURES,
        "setting": "coop",
        "run_id": sid[:8],
        "run_name": run_name,
        "agent_framework": AGENT_FRAMEWORK,
        "model": parsed["assistant_model"],
        "started_at": parsed["started_at"],
        "ended_at": parsed["ended_at"],
        "duration_seconds": session.get("duration_seconds") or 0.0,
        "agents": {
            "agent1": _agent_summary(1, "human", ""),
            "agent2": _agent_summary(2, parsed["assistant_model"], patch),
        },
        "total_cost": 0.0,
        "total_steps": parsed["steps"][1] + parsed["steps"][2],
        "messages_sent": len(convo),
        "log_dir": log_dir_rel,
        "swechat": swechat_block,
    }
    _dump(run_dir / "result.json", result)

    # Soft grade — explicitly NOT a verified test run.
    _dump(run_dir / "eval.json", {
        "correct": correct,
        "score": score,
        "eval": eval_str,
        "verified": False,
        "eval_source": "swechat_session_success_annotation",
        "session_success": sol.get("session_success"),
        "success_threshold": task.metadata.get("success_threshold"),
        "note": "SWE-chat ships no held-out tests; this grade is an LLM "
                "annotation of session success, not a test pass.",
    })

    # Full SWE-chat metadata for this session (the 'extra metadata' slot).
    _dump(run_dir / "metadata.json", {
        **task.metadata,
        "repo_name": repo,
        "task_id": tid,
        "features": FEATURES,
        "commit_shas": sol.get("commit_shas", []),
        "files_changed": sol.get("files_changed", []),
        "total_additions": sol.get("total_additions"),
        "total_deletions": sol.get("total_deletions"),
        "correct": correct,
        "score": score,
        **parsed["signals"],
        "system_prompts": task.system_prompts,
    })

    summary_row = {
        "task": f"{repo}/{tid}/{','.join(str(f) for f in FEATURES)}",
        "session_id": sid,
        "repo_id": task.public_obs["repo_id"],
        "status": "completed",
        "cost": 0.0,
        "eval": eval_str,
        "score": score,
    }
    return run_dir, summary_row


def write_run_level(out_root: Path, run_name: str, *, dataset: str, revision: str,
                    started_at: str, rows: list[dict[str, Any]]) -> None:
    """Write run-level config.json + summary.json (cooperbench shape)."""
    run_root = out_root / run_name
    run_root.mkdir(parents=True, exist_ok=True)
    _dump(run_root / "config.json", {
        "run_name": run_name,
        "agent_framework": AGENT_FRAMEWORK,
        "model": "various (per-session)",
        "setting": "coop",
        "source": dataset,
        "revision": revision,
        "total_tasks": len(rows),
        "started_at": started_at,
    })
    graded = [r for r in rows if r["eval"] in ("pass", "fail")]
    passed = sum(1 for r in rows if r["eval"] == "pass")
    _dump(run_root / "summary.json", {
        "run_name": run_name,
        "completed_at": datetime.now().isoformat(),
        "source": dataset,
        "total_tasks": len(rows),
        "completed": len(rows),
        "pass_rate": (passed / len(graded)) if graded else None,
        "total_cost": 0.0,
        "results": rows,
    })


# ---------------------------------------------------------------------------
# Hugging Face data access (duckdb over hf://, predicate-pushed)
# ---------------------------------------------------------------------------

def _connect(token: str | None):
    import duckdb

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    if token:
        con.execute(f"CREATE SECRET hf (TYPE huggingface, TOKEN '{token}');")
    return con


def _base_uri(dataset: str, revision: str, data_dir: str | None = None) -> str:
    """Where the parquet tables live.

    A local ``data_dir`` (e.g. a downloaded cache) is read directly — far
    faster than scanning the 1.3 GB ``conversations`` file over HTTP, and
    needs no HF token. Otherwise the tables are read from the Hugging Face
    hub via ``hf://`` with predicate pushdown.
    """
    if data_dir:
        return str(Path(data_dir))
    suffix = f"@{revision}" if revision and revision != "main" else ""
    return f"hf://datasets/{dataset}{suffix}"


def select_sessions(
    con,
    base: str,
    *,
    session_id: str | None = None,
    repo: str | None = None,
    agent: str | None = None,
    min_success: float | None = None,
    min_turns: int | None = None,
    max_turns: int | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Select matching ``sessions`` rows (filters pushed into the scan)."""
    where: list[str] = []
    params: list[Any] = []

    def _add(clause: str, value: Any) -> None:
        where.append(clause)
        params.append(value)

    if session_id:
        _add("session_id = ?", session_id)
    if repo:
        _add("repo_id = ?", repo)
    if agent:
        _add("agent = ?", agent)
    if min_success is not None:
        _add("session_success IS NOT NULL AND CAST(session_success AS DOUBLE) >= ?", min_success)
    if min_turns is not None:
        _add("turn_count >= ?", min_turns)
    if max_turns is not None:
        _add("turn_count <= ?", max_turns)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    lim = f" LIMIT {int(limit)}" if limit else ""
    # session_id tiebreaker keeps a fixed, reproducible order across runs.
    sql = f"SELECT * FROM '{base}/sessions.parquet'{clause} ORDER BY turn_count, session_id{lim}"
    df = con.execute(sql, params).df()
    return [_clean_record(r) for r in df.to_dict(orient="records")]


def fetch_turns(con, base: str, session_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Fetch conversation turns for many sessions in one pushed-down scan."""
    if not session_ids:
        return {}
    placeholders = ", ".join("?" for _ in session_ids)
    cols = ", ".join(_TURN_COLS)
    sql = (
        f"SELECT session_id, {cols} FROM '{base}/conversations.parquet' "
        f"WHERE session_id IN ({placeholders}) ORDER BY session_id, turn_number"
    )
    df = con.execute(sql, session_ids).df()
    out: dict[str, list[dict[str, Any]]] = {sid: [] for sid in session_ids}
    for row in df.to_dict(orient="records"):
        out.setdefault(str(row["session_id"]), []).append(_clean_record(row))
    return out


def load_tool_inputs(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map ``tool_call_id`` → ``{"name", "arguments"}`` from a raw transcript.

    Scans every ``tool_use`` block in the (Claude Code / Codex) JSONL transcript
    — these carry the full tool input that ``conversations.parquet`` drops for
    parallel calls. ``arguments`` is a JSON string (litellm convention).
    """
    out: dict[str, dict[str, Any]] = {}
    for e in entries:
        msg = e.get("message") if isinstance(e, dict) else None
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue
        for b in content:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id"):
                out[b["id"]] = {"name": b.get("name"), "arguments": json.dumps(b.get("input", {}))}
    return out


def _parse_transcript_text(text: str, ext: str) -> list[dict[str, Any]]:
    if ext == ".jsonl":
        out = []
        for line in text.splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return out
    obj = json.loads(text)            # Gemini CLI stores a single .json
    return obj if isinstance(obj, list) else [obj]


def _read_transcript(
    sid: str, *, data_dir: str | None, dataset: str, revision: str, token: str | None,
) -> list[dict[str, Any]] | None:
    """Read a session transcript from a local cache, else download from HF.

    Tries ``.jsonl`` then ``.json``. Downloads are cached under
    ``<data_dir>/transcripts`` when a data dir is configured.
    """
    if data_dir:
        for ext in (".jsonl", ".json"):
            p = Path(data_dir) / "transcripts" / f"{sid}{ext}"
            if p.exists():
                return _parse_transcript_text(p.read_text(), ext)
    if not token:
        return None
    for ext in (".jsonl", ".json"):
        url = f"https://huggingface.co/datasets/{dataset}/resolve/{revision}/transcripts/{sid}{ext}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                text = resp.read().decode("utf-8", "replace")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
            continue
        if data_dir:                  # cache for next time
            tp = Path(data_dir) / "transcripts" / f"{sid}{ext}"
            tp.parent.mkdir(parents=True, exist_ok=True)
            tp.write_text(text)
        return _parse_transcript_text(text, ext)
    return None


def fetch_tool_inputs(
    sid: str, *, data_dir: str | None = None, dataset: str = DEFAULT_DATASET,
    revision: str = "main", token: str | None = None,
) -> dict[str, dict[str, Any]]:
    """tool_call_id → input map for one session (empty if no transcript)."""
    entries = _read_transcript(sid, data_dir=data_dir, dataset=dataset, revision=revision, token=token)
    return load_tool_inputs(entries) if entries else {}


def fetch_patches(con, base: str, checkpoint_pks: list[str]) -> dict[str, dict[str, Any]]:
    """Fetch + concatenate commit diffs per checkpoint (ordered by commit_index)."""
    pks = [p for p in checkpoint_pks if p]
    if not pks:
        return {}
    placeholders = ", ".join("?" for _ in pks)
    sql = (
        "SELECT checkpoint_pk, commit_sha, commit_index, patch, files_changed, "
        "total_additions, total_deletions "
        f"FROM '{base}/commits.parquet' "
        f"WHERE checkpoint_pk IN ({placeholders}) ORDER BY checkpoint_pk, commit_index"
    )
    df = con.execute(sql, pks).df()
    out: dict[str, dict[str, Any]] = {}
    for row in (_clean_record(r) for r in df.to_dict(orient="records")):
        pk = str(row["checkpoint_pk"])
        acc = out.setdefault(
            pk, {"patch": [], "commit_shas": [], "files_changed": [],
                  "total_additions": 0, "total_deletions": 0}
        )
        if row.get("patch"):
            acc["patch"].append(row["patch"])
        if row.get("commit_sha"):
            acc["commit_shas"].append(row["commit_sha"])
        fc = row.get("files_changed")
        if isinstance(fc, str) and fc:
            acc["files_changed"].extend(
                line.split("\t")[-1] for line in fc.strip().splitlines() if line.strip()
            )
        acc["total_additions"] += int(row.get("total_additions") or 0)
        acc["total_deletions"] += int(row.get("total_deletions") or 0)
    for acc in out.values():
        acc["patch"] = "\n".join(acc["patch"])
        acc["files_changed"] = sorted(set(acc["files_changed"]))
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def run(args: argparse.Namespace) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    token = os.getenv("HF_TOKEN")
    if not token and not args.data_dir:
        logger.warning("HF_TOKEN not set — SWE-chat is gated and will likely 401.")

    base = _base_uri(args.dataset, args.revision, args.data_dir)
    out_root = Path(args.out)
    started_at = datetime.now().isoformat()

    logger.info("reading tables from %s", base)
    con = _connect(token if not args.data_dir else None)

    sessions = select_sessions(
        con, base,
        session_id=args.session_id, repo=args.repo, agent=args.agent,
        min_success=args.min_success, min_turns=args.min_turns,
        max_turns=args.max_turns, limit=args.limit,
    )
    if not sessions:
        logger.error("no sessions matched the filters")
        return 2

    # Resume: skip sessions whose run already has a result.json (unless --force).
    if not args.force:
        before = len(sessions)
        sessions = [
            s for s in sessions
            if not (run_dir_for(out_root, args.run_name,
                                s.get("repo_id") or "unknown/unknown",
                                str(s["session_id"])) / "result.json").exists()
        ]
        if before != len(sessions):
            logger.info("resume: skipping %d already-converted session(s)", before - len(sessions))

    total = len(sessions)
    logger.info("converting %d session(s) in batches of %d (%d transcript workers)",
                total, args.batch_size, 0 if args.no_transcripts else args.workers)

    rows: list[dict[str, Any]] = []
    n_ok = n_empty = n_failed = 0

    for start in range(0, total, args.batch_size):
        batch = sessions[start:start + args.batch_size]
        bsids = [str(s["session_id"]) for s in batch]
        turns_by_sid = fetch_turns(con, base, bsids)
        pk_by_sid = {str(s["session_id"]): s.get("canonical_checkpoint_pk") for s in batch}
        patches = fetch_patches(con, base, list({v for v in pk_by_sid.values() if v}))

        # Prefetch transcripts for the batch in parallel (the slow, I/O-bound step).
        tool_inputs_by_sid: dict[str, dict] = {}
        if not args.no_transcripts:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futs = {
                    pool.submit(fetch_tool_inputs, sid, data_dir=args.data_dir,
                                dataset=args.dataset, revision=args.revision, token=token): sid
                    for sid in bsids
                }
                for f in as_completed(futs):
                    try:
                        tool_inputs_by_sid[futs[f]] = f.result()
                    except Exception as e:  # transcript fetch is best-effort
                        logger.debug("transcript fetch failed for %s: %s", futs[f], e)
                        tool_inputs_by_sid[futs[f]] = {}

        for s in batch:
            sid = str(s["session_id"])
            turns = turns_by_sid.get(sid, [])
            if not turns:
                n_empty += 1
                continue
            try:
                pinfo = patches.get(str(pk_by_sid.get(sid)), {})
                task, parsed = convert_session(
                    s, turns,
                    patch=pinfo.get("patch", ""),
                    commit_shas=pinfo.get("commit_shas"),
                    files_changed=pinfo.get("files_changed"),
                    total_additions=pinfo.get("total_additions"),
                    total_deletions=pinfo.get("total_deletions"),
                    dataset=args.dataset, revision=args.revision,
                    success_threshold=args.success_threshold,
                    tool_inputs=tool_inputs_by_sid.get(sid, {}),
                )
                _, row = write_run(task, parsed, s, out_root=out_root, run_name=args.run_name)
                rows.append(row)
                n_ok += 1
            except Exception as e:
                n_failed += 1
                logger.warning("failed to convert %s: %s", sid, e)

        logger.info("progress: %d/%d done (ok=%d empty=%d failed=%d)",
                    min(start + args.batch_size, total), total, n_ok, n_empty, n_failed)

    # Merge with any prior summary rows so resumed runs keep a complete index.
    write_run_level(out_root, args.run_name, dataset=args.dataset, revision=args.revision,
                    started_at=started_at, rows=_merge_summary_rows(out_root, args.run_name, rows))
    print(f"\nConverted {n_ok} session(s) (empty={n_empty}, failed={n_failed}) "
          f"into {out_root / args.run_name}")
    return 0


def _merge_summary_rows(out_root: Path, run_name: str, new_rows: list[dict]) -> list[dict]:
    """Combine freshly-converted rows with any from a prior summary.json (resume)."""
    prev_path = out_root / run_name / "summary.json"
    by_task = {r["task"]: r for r in new_rows}
    if prev_path.exists():
        try:
            for r in json.loads(prev_path.read_text()).get("results", []):
                by_task.setdefault(r.get("task"), r)
        except (json.JSONDecodeError, OSError):
            pass
    return list(by_task.values())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="convert_swechat",
        description="Convert SWE-chat sessions into cooperbench coop run logs.",
    )
    p.add_argument("--dataset", default=DEFAULT_DATASET, help="HF dataset id")
    p.add_argument("--revision", default="main", help="HF dataset revision/branch")
    p.add_argument(
        "--data-dir",
        help="read parquet tables from this local dir instead of HF "
             "(fast; no token needed). Expects sessions/conversations/commits.parquet.",
    )
    p.add_argument("--out", default=str(DEFAULT_OUT), help="output root (default ./data)")
    p.add_argument("--run-name", default=DEFAULT_RUN_NAME, help="run dir name under --out")
    p.add_argument("--session-id", help="convert one specific session_id")
    p.add_argument("--repo", help="filter by repo_id (owner/repo)")
    p.add_argument("--agent", help='filter by agent, e.g. "Claude Code"')
    p.add_argument("--min-success", type=float, help="minimum session_success (0–100)")
    p.add_argument("--min-turns", type=int, help="minimum turn_count")
    p.add_argument("--max-turns", type=int, help="maximum turn_count")
    p.add_argument("--limit", type=int, default=None,
                   help="max sessions to convert (default: all matching)")
    p.add_argument("--batch-size", type=int, default=200,
                   help="sessions per fetch batch (default 200)")
    p.add_argument("--workers", type=int, default=16,
                   help="parallel transcript-download workers (default 16)")
    p.add_argument("--force", action="store_true",
                   help="re-convert sessions even if their run dir already exists")
    p.add_argument(
        "--success-threshold", type=float, default=DEFAULT_SUCCESS_THRESHOLD,
        help="session_success >= this is graded correct/pass (default 70)",
    )
    p.add_argument(
        "--no-transcripts", action="store_true",
        help="skip fetching raw transcripts; tool args missing from "
             "conversations.parquet (~19%% of calls) stay empty instead of "
             "being recovered.",
    )
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s | %(message)s",
    )
    for noisy in ("urllib3", "httpcore", "httpx", "filelock", "fsspec"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
