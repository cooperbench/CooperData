"""Deterministic trajectory compressor.

Walks a raw trajectory (`messages` list of {role, content} dicts with
string-encoded `[tool_use Name] {args}` / `[tool_result] body` content)
and produces a flat indexed list of canonical steps that Flash can
reference by integer index.

Conservative — only drops things that are unambiguously redundant
(exact-duplicate Reads, assistant filler-only prose). All "is this useful?"
judgement is delegated to the LLM step downstream.

Each output step has:
  - `i`:        stable index into the original messages array
  - `prose`:    the assistant reasoning that preceded the tool call (may be "")
  - `tool`:     tool name
  - `args`:     parsed arg dict (NOT truncated — Flash sees real args)
  - `result`:   the full tool_result body (truncated to PREVIEW chars
                in the rendered prompt, but stored in full for post-process)
"""
from __future__ import annotations
import json
import re
from pathlib import Path


PREVIEW_CHARS = 200  # what Flash sees per result; full result kept internally


def _extract_tool(content: str):
    """Parse `[tool_use <name>] {<json args>}` from a message content.
    Tool name may contain letters, digits, hyphens, dots, underscores
    (agents sometimes invoke invalid tools like `coop-broadcast` — we
    still need to recognize the block so the matching tool_result is
    paired correctly)."""
    m = re.match(r"\[tool_use ([\w.\-]+)\]\s*(\{.*\})\s*$", content.strip(), re.DOTALL)
    if not m:
        # No args block — still register an unknown tool_use so pairing stays aligned
        m2 = re.match(r"\[tool_use ([\w.\-]+)\]\s*(\{.*)?$", content.strip(), re.DOTALL)
        if m2:
            return m2.group(1), m2.group(2) or "{}"
        return None
    return m.group(1), m.group(2)


def load_traj(traj_path: str | Path) -> dict:
    """Load any trajectory JSON. Accepts the coop schema
    ({repo, task_id, ..., messages: [...]}) and the solo schema
    ({messages: [...]}) — anything with a `messages` field."""
    data = json.loads(Path(traj_path).read_text())
    if "messages" not in data:
        raise ValueError(f"{traj_path}: no `messages` field")
    return data


def index_traj(traj: dict) -> list[dict]:
    """Walk messages and emit one canonical step per tool_use, pairing
    each with the preceding assistant prose and the FIFO-matching
    tool_result.

    Claude-code logs may batch multiple tool_use blocks in a row before
    their tool_results arrive. The runner emits results in the same order
    as the calls, so we maintain a FIFO queue: each new tool_result is
    assigned to the oldest unmatched tool_use.

    Drops:
      - exact-duplicate Reads (same file_path + offset)
    """
    msgs = traj["messages"]
    steps: list[dict] = []
    seen_reads: set[tuple] = set()
    pending_prose: list[str] = []
    pending_uses: list[int] = []  # step indices waiting for results

    for i, m in enumerate(msgs):
        role = m["role"]
        content = m.get("content", "") or ""
        if isinstance(content, list):
            content = json.dumps(content)

        # tool_result -> assign to oldest unmatched tool_use
        if content.startswith("[tool_result]"):
            body = content[len("[tool_result]"):].strip()
            if pending_uses:
                step_idx = pending_uses.pop(0)
                steps[step_idx]["result"] = body
                steps[step_idx]["result_i"] = i
            continue

        # assistant prose between tool calls
        if role == "assistant" and not content.startswith("[tool_use"):
            txt = re.sub(r"</?think>", "", content).strip()
            if txt:
                pending_prose.append(txt)
            continue

        # tool_use
        if role == "assistant" and content.startswith("[tool_use"):
            tm = _extract_tool(content)
            if tm is None:
                pending_prose = []
                continue
            tool, args_str = tm
            try:
                args = json.loads(args_str)
            except Exception:
                args = {"_raw": args_str}

            if tool == "Read":
                k = (args.get("file_path"), args.get("offset", 0))
                if k in seen_reads:
                    pending_prose = []
                    continue
                seen_reads.add(k)

            steps.append({
                "i": i,
                "prose": " ".join(pending_prose).strip(),
                "tool": tool,
                "args": args,
                "result": "",
                "result_i": None,
            })
            pending_uses.append(len(steps) - 1)
            pending_prose = []

    return steps


def render_for_prompt(steps: list[dict]) -> str:
    """Compact textual rendering used in the Flash prompt. Each step is
    keyed by its index — Flash refers to steps by `i` in its op list."""
    lines = []
    for s in steps:
        tool, args = s["tool"], s["args"]
        if tool == "Read":
            a = f"{args.get('file_path','?')}#{args.get('offset',0)}+{args.get('limit','')}"
        elif tool == "Edit":
            old = (args.get("old_string", "") or "").replace("\n", "\\n")[:100]
            new = (args.get("new_string", "") or "").replace("\n", "\\n")[:100]
            a = f"{args.get('file_path','?')} old={old!r} new={new!r}"
        elif tool == "Grep":
            a = f"pattern={args.get('pattern','')[:80]!r} path={args.get('path','')}"
        elif tool in ("Bash", "bash"):
            a = f"$ {(args.get('command','') or '')[:200]}"
        else:
            a = json.dumps(args)[:200]
        result_preview = (s["result"] or "")[:PREVIEW_CHARS].replace("\n", " ")
        if len(s["result"] or "") > PREVIEW_CHARS:
            result_preview += f"...[+{len(s['result'])-PREVIEW_CHARS}ch]"
        prose_preview = (s["prose"] or "")[:80].replace("\n", " ")
        line = f"[{s['i']:4d}] {tool:6s} {a}"
        if prose_preview:
            line = f"      prose: {prose_preview}\n{line}"
        if result_preview:
            line += f"\n         → {result_preview}"
        lines.append(line)
    return "\n".join(lines)
