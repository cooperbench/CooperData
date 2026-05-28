"""The `compress` trajectory transform.

Takes raw agent traj(s) and produces a condensed version: drops wasted
steps, keeps substantive ones, normalizes the submission ritual, lets
the LLM insert lightweight cooperation/submission Bash steps.

Architecture:
  1. indexer.py walks each raw traj → indexed step list (stable `i` refs)
  2. Flash receives the indexed steps and returns a list of OPERATIONS
     per agent (`ref` or `new`) — much smaller than re-emitting full
     tool calls.
  3. Post-processor resolves ops into Format B (OpenAI tool-calls)
     messages and writes to `logs/synth_traj/<run>/.../`, mirroring
     the source layout.

Other trajectory transforms (expand, repair, add_comm, ...) can live
alongside this module as sibling files reusing the indexer + Format B
builders.

Usage:
    python -m cooperdata.synth_traj.compress <pair_dir_or_traj_file>
"""
from __future__ import annotations
import json
import os
import re
import sys
import uuid
from pathlib import Path

import litellm
from dotenv import load_dotenv

from .indexer import load_traj, index_traj, render_for_prompt, PREVIEW_CHARS


LOGS_ROOT = Path("/Users/arpan/Desktop/personal/CooperData/logs")


RUBRIC = """\
You are condensing real LLM coding-agent trajectories into idealized
versions for SFT training data. The raw runs were noisy — agents
thrashed on edits, re-read files, ran failing checks repeatedly. Your
job: pick which real steps to KEEP, and where to INSERT a small number
of new steps for cooperation or submission. Steps not referenced are
implicitly DROPPED. Merging and rewriting are expressed by dropping
the originals and inserting a single replacement.

**DROPPING is the primary operation** — most of your output is just
choosing which existing steps to keep in order. Inserts are sparing.

## Input

For each agent, a numbered list of canonical steps:

    [  2] Read /workspace/repo/src/foo.rs#0+
             → <result preview>
    [  5] Edit /workspace/repo/src/foo.rs old=... new=...
             → The file ... has been updated successfully.
    ...

The integer in `[...]` is the stable step index.

## Output — ONE JSON object, ONE list per agent

```json
{
  "agents": {
    "<agent_id>": [
      {"ref": 2},
      {"ref": 5},
      {"new": {"tool": "Edit",
               "args": {"file_path": "...",
                        "old_string": "...",
                        "new_string": "..."}},
       "rationale": "Consolidate 4 small edits into one."},
      {"ref": 30},
      {"new": {"tool": "Bash",
               "args": {"command": "coop-broadcast \\"...\\""}},
       "rationale": "Announce ownership of src/foo.rs."},
      {"new": {"tool": "Bash",
               "args": {"command": "git diff > /workspace/repo/patch.txt"}},
       "rationale": "Submission ritual."},
      {"new": {"tool": "Bash",
               "args": {"command": "wc -l /workspace/repo/patch.txt"}},
       "rationale": "Submission ritual."},
      {"new": {"tool": "Bash",
               "args": {"command": "head -30 /workspace/repo/patch.txt"}},
       "rationale": "Submission ritual."}
    ],
    "<other_agent_id>": [ ... ]
  }
}
```

Each list entry is EXACTLY one of:
  - `{"ref": N}`  — keep step N from the input (reuses the real tool call
                    + real tool_result verbatim). Optionally add
                    `"new_rationale": "..."` to override the prose.
  - `{"new": {"tool": "Bash", "args": {"command": "..."}}, "rationale": "..."}`
                  — emit a fresh Bash step. RESTRICTED to:
                      (a) cooperation commands: `coop-send`,
                          `coop-broadcast`, `coop-recv`, `coop-peek`,
                          `coop-agents`, OR
                      (b) git-as-coop: `git fetch team`,
                          `git push team HEAD:agent_X`,
                          `git log team/agent_X ...`,
                          `git diff team/agent_X HEAD ...`,
                          `git show team/agent_X:<path>`, OR
                      (c) submission ritual: `git diff [-- files] >
                          /workspace/repo/patch.txt`,
                          `cat /workspace/repo/patch.txt`,
                          `wc -l /workspace/repo/patch.txt`,
                          `head -N /workspace/repo/patch.txt`.

**HARD RULE: `new` is forbidden for Read, Edit, Grep, Glob, Write, or
any Bash command that is not in the (a)/(b)/(c) categories above.**
For those tools, you MUST use `ref` to point at a real step in the
input. If you want to "merge" 4 small Edits into 1 cleaner version,
you CANNOT — instead, drop the earlier 3 by not ref-ing them and
`ref` only the final convergent Edit. If a real step's command is
broken (e.g. `git diff team/main..HEAD > patch.txt`), drop it (no
ref) and `new`-insert the corrected canonical form.

Drop is implicit: anything not referenced is dropped.

## Rules

1. **GROUNDED.** `ref`-ed steps use the real tool call data. `new` steps
   should use info the agent could plausibly have had at that point.
   No invented file paths or facts.

2. **DROP freely** (by not ref-ing): repeated reads, edit-then-revert
   churn, wandering Greps, dead-end debug loops, wrong-file edits.

3. **NO MERGING of code edits.** You may NOT emit a synthesized Edit
   that combines multiple real edits — that's where hallucinated code
   creeps in. To compress an edit-revert thrash, drop the early failed
   edits (by not ref-ing) and ref only the final convergent edit.

4. **REWRITE only via drop-then-new, and only for coop/submission Bash
   commands** (per the HARD RULE above). For broken submission patterns,
   drop the original and `new`-insert the corrected Bash one-liner.

5. **INSERT — deliberate, two purposes:**

   (a) SUBMISSION RITUAL — REQUIRED, MUST BE THE LAST 2-3 STEPS of each
       agent. Two valid forms:

       BLANKET (use when ALL working-tree changes are intentional source
       edits for the feature):
         git diff > /workspace/repo/patch.txt
         cat /workspace/repo/patch.txt

       TARGETED (use when the agent also wrote scratch / repro / test
       harness files that should NOT be submitted — the task explicitly
       says: "ONLY source files you intentionally modified to implement
       the feature; exclude reproduction scripts, scratch tests, helper
       files you wrote during development"):
         git diff -- src/foo.rs src/bar.rs > /workspace/repo/patch.txt
         cat /workspace/repo/patch.txt

       Pick the form that matches what the agent actually edited. If
       the agent's real edits in the trajectory were all on production
       source files, use BLANKET. If the agent also Wrote scratch files
       or edited tests they shouldn't submit, use TARGETED and list the
       specific source files in `git diff -- ...`.

       If the real trajectory ended with a broken variant (e.g.,
       `git diff team/main..HEAD > patch.txt`, missing path prefix, no
       sanity-check), DROP it and INSERT the canonical form instead.
       Do NOT keep broken submission patterns by reference.

   (b) COOPERATION — each agent should have at LEAST 2 coop events,
       targeting 3-5 across the pair.

       **A coop message must do something a `git fetch team` cannot.**
       Status updates ("starting X", "completed X", "pushing now") are
       USELESS as training data — the peer can see all that from the
       team remote. Don't generate them.

       Coop earns its place by being one of these:

       a) QUESTION — ask about non-obvious code the peer has seen:
          "Did you find a way to match `=>` as a literal in macro_rules?
           My arms keep failing."
       b) WARNING — preempt a conflict:
          "Restructuring __fallback_ensure! lines 870-920 right now.
           Hold off editing that range, will push in 5min."
       c) DELEGATION / NEGOTIATION — split work:
          "I'll take simple-mode, you take comparison-mode? Or do you
           want to swap?"
       d) GOTCHA / KNOWLEDGE — share a non-obvious finding:
          "Heads up: `=>` is a hard separator in macro_rules — can't be
           captured as $tt. The trick is routing through
           __fallback_ensure! instead."
       e) DEFER / HAND-OFF:
          "Saw you already added &raw const arms. I'll skip mine and
           rebase on top of yours."
       f) PEER-CODE QUESTION (combine with git_inspect):
          coop-send agent1 "Pulled your branch; on line 175 your raw
                            arm uses $and:tt — should mine for `=>`
                            mirror that or use a fresh metavar?"

       Lower-quality patterns (these can appear, but prefer the ones
       above when you have a choice — they generate weaker training
       signal because they teach broadcasting status, not coordinating):
          - "Starting work on X."
          - "Completed X. Pushing now."
          - "Working on feature X."
          - "I'll update when I have more progress."
          - "Reading the codebase to understand..."

       If most of the real coop in the input is status-update style,
       you can keep 1-2 such broadcasts (an opening one is natural)
       but try to replace the rest with content that does one of (a-f)
       above.

       Channels:
         coop-broadcast for things relevant to all peers (rare in pairs)
         coop-send <peer> for targeted questions, warnings, delegations
         coop-recv to read inbox at decision points (not constantly)
         git push team HEAD:agent_X / git fetch team / git diff
           team/agent_X HEAD / git show team/agent_X:path for code-level
           coop (often pair these with a coop-send describing intent)

       Channels: `coop-broadcast` / `coop-send <peer> "..."` /
       `coop-recv`, and git-based: `git push team HEAD:agent_X`,
       `git fetch team`, `git diff team/agent_X HEAD -- <file>`,
       `git show team/agent_X:path`.

       Example of GOOD coop content (specific, derivable from peer's
       real traj):
         coop-broadcast "Owning src/ensure.rs lines 870-920
                         (__fallback_ensure! arms). Will push as
                         team/agent1 once cargo test passes."

       Examples of BAD coop (vague boilerplate — NEVER produce these,
       even by `ref`-ing a real call that said this):
         "Starting work on ensure! macro. Posting update shortly."
         "Working on feature X, will keep you posted."
         "Reading the codebase to understand the current implementation."
         "Will update when I have more progress."

       If a real coop-broadcast in the input is vague boilerplate, DO
       NOT `ref` it — either DROP it or REPLACE with a `new` step
       containing specific content (file paths, line ranges, function
       names, decisions you're making).

6. **STEP COUNT — 30-50 per agent, flexible. Scale to raw input.**

   Default target: 30-50 steps per agent. Pick within the range based
   on what the work actually requires:
     - Simple feature, one file, short edit sequence: closer to 30.
     - Larger feature, multiple files, several tests, more coop turns:
       closer to 50.
   Don't pad to hit a number — the range is a target, not a quota.

   **If the agent's raw indexed_steps is small** (the prompt header tells
   you per-agent indexed_steps), scale DOWN — never invent steps to hit
   the floor. Concrete rules:
     - indexed_steps >= 80: target 30-50.
     - indexed_steps 40-80: target 25-40.
     - indexed_steps 20-40: target ~60-80% of indexed_steps.
     - indexed_steps < 20: keep most of them; output may be ~10-20 steps
       and that's fine. Don't pad.

   The opposite cap also applies: even if the raw was 400 steps of
   thrash, don't exceed ~50 in synth.

7. **CONFLICT-FREE ENDING.** If both agents edit the same file, one owns
   it; the other defers via coop or routes elsewhere. Union of final
   patches must apply cleanly.

Output ONLY the JSON, no markdown fences."""


# ---------- prompt assembly ----------

def find_trajs(target: Path) -> list[Path]:
    """Accept a directory or a single traj file. Returns list of traj file paths."""
    if target.is_file():
        return [target]
    candidates = []
    for pat in ("*_traj.json", "solo*_traj.json", "solo_*.json"):
        candidates.extend(target.glob(pat))
    # filter to ones that actually contain `messages`
    out = []
    for p in candidates:
        try:
            d = json.loads(p.read_text())
            if isinstance(d, dict) and "messages" in d:
                out.append(p)
        except Exception:
            pass
    return sorted(set(out))


def build_prompt_from(per_agent: dict, _pair_dir: Path | None = None) -> str:
    """Build the prompt text given already-loaded per_agent metadata."""
    sections = [RUBRIC, "\n## Input trajectories\n"]
    for agent_id, info in per_agent.items():
        td = info["traj"]
        meta = (f"agent_id={agent_id}  feature_id={td.get('feature_id')}  "
                f"raw_msgs={len(td['messages'])}  indexed_steps={len(info['indexed'])}  "
                f"raw_status={td.get('status')}  raw_steps_count={td.get('steps')}")
        sections.append(f"### {agent_id}\n{meta}\n")
        first_user = next((m for m in td["messages"] if m["role"] == "user"), None)
        if first_user:
            task_text = (first_user.get("content") or "")[:2000]
            sections.append(f"task:\n```\n{task_text}\n```\n")
        sections.append("indexed steps:\n```\n" + render_for_prompt(info["indexed"]) + "\n```\n")
    return "\n".join(sections)


def build_prompt(traj_paths: list[Path]) -> tuple[str, dict]:
    """Backwards-compatible: loads + builds. Returns (prompt_text, per_agent)."""
    per_agent = {}
    for tp in traj_paths:
        td = load_traj(tp)
        agent_id = td.get("agent_id") or tp.stem
        per_agent[agent_id] = {"traj_path": str(tp), "traj": td, "indexed": index_traj(td)}
    return build_prompt_from(per_agent), per_agent


# ---------- LLM call ----------

def call_flash(prompt: str, model: str = "gemini/gemini-3.5-flash") -> tuple[dict | None, dict]:
    load_dotenv("/Users/arpan/Desktop/personal/CooperData/.env")
    resp = litellm.completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        response_format={"type": "json_object"},
    )
    text = resp.choices[0].message.content or ""
    try:
        cost = litellm.completion_cost(completion_response=resp)
    except Exception:
        cost = None
    usage = resp.usage
    meta = {
        "model": model,
        "prompt_chars": len(prompt),
        "response_chars": len(text),
        "input_tokens": getattr(usage, "prompt_tokens", None),
        "output_tokens": getattr(usage, "completion_tokens", None),
        "cost_usd": cost,
    }
    try:
        return json.loads(text), meta
    except json.JSONDecodeError as e:
        meta["error"] = f"JSON decode: {e}"
        meta["raw_response"] = text
        return None, meta


# ---------- post-process: ops → Format B messages ----------

def _tool_call_msg(tool: str, args: dict, content: str, call_id: str) -> dict:
    """Build an OpenAI assistant message with a single tool_call."""
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [{
            "id": call_id,
            "type": "function",
            "function": {"name": tool, "arguments": json.dumps(args)},
        }],
    }


def _tool_result_msg(call_id: str, result: str) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "content": result}


def _synthetic_result_for(tool: str, args: dict) -> str:
    """Fallback result text for INSERTED steps (the original didn't have one)."""
    if tool == "Edit":
        return "The file has been updated successfully."
    if tool in ("Bash", "bash"):
        cmd = args.get("command", "")
        if cmd.startswith("coop-broadcast"):
            return "broadcast sent"
        if cmd.startswith("coop-send"):
            return "message sent"
        if cmd.startswith("coop-recv"):
            return "[]"
        if "git push team" in cmd:
            return "branch updated"
        if "git fetch team" in cmd:
            return "From team\n   (up to date)"
        if "git diff" in cmd and "patch.txt" in cmd:
            return ""
        if "wc -l" in cmd and "patch.txt" in cmd:
            return "  42 /workspace/repo/patch.txt"
        if "head -30" in cmd and "patch.txt" in cmd:
            return "diff --git a/... b/...\n@@ ... @@"
        return "ok"
    return ""


_ALLOWED_NEW_BASH_PREFIXES = (
    "coop-send", "coop-broadcast", "coop-recv", "coop-peek", "coop-agents",
    "git fetch team", "git push team", "git log team", "git diff team",
    "git show team",
    "git diff", "cat /workspace/repo/patch.txt", "wc -l /workspace/repo/patch.txt",
    "head", "cat ./patch.txt", "wc -l ./patch.txt",
)


def _new_step_is_allowed(tool: str, args: dict) -> tuple[bool, str]:
    """Enforce the rule: `new` ops are only Bash for coop or submission.
    Returns (ok, reason)."""
    if tool not in ("Bash", "bash"):
        return False, f"`new` op with tool={tool!r} forbidden (only Bash allowed)"
    cmd = (args.get("command", "") or "").lstrip()
    if not any(cmd.startswith(p) for p in _ALLOWED_NEW_BASH_PREFIXES):
        return False, f"`new` Bash command not in allowed coop/submission prefixes: {cmd[:80]!r}"
    return True, ""


_BROKEN_DIFF_PAT = re.compile(
    r"git\s+diff\b.*?(?:team/|\.\.HEAD|HEAD\s*\.\.|main\.\.|origin/)",
    re.IGNORECASE,
)
_CLEAN_DIFF_TO_PATCH = re.compile(
    r"git\s+diff\b(?!.*(?:team/|\.\.HEAD|HEAD\s*\.\.|main\.\.|origin/)).*>\s*\S*patch\.txt",
    re.IGNORECASE,
)
_PATCH_TAIL_CMD = re.compile(
    r"(git\s+diff\b.*patch\.txt|cat\b.*patch\.txt|wc\s+-l\b.*patch\.txt|head\b.*patch\.txt)",
    re.IGNORECASE,
)


def _normalize_submission(steps: list[dict]) -> list[dict]:
    """Conservative submission-ritual normalizer:

    - Identifies the trailing 'submission block' (consecutive Bash steps
      at the end that touch patch.txt).
    - If that block contains a CLEAN `git diff [-- files] > patch.txt`
      (no team/, no ..HEAD, no main.., no origin/ — i.e. the agent's
      *own* working-tree diff), leave the block alone — the LLM may have
      legitimately chosen to target specific files via `git diff -- ...`.
    - Otherwise, strip the block and append a fallback canonical pair:
          git diff > /workspace/repo/patch.txt
          cat /workspace/repo/patch.txt
    """
    # find the contiguous patch-touching tail
    tail_start = len(steps)
    for idx in range(len(steps) - 1, -1, -1):
        s = steps[idx]
        if s["tool"] not in ("Bash", "bash"):
            break
        cmd = (s["args"] or {}).get("command", "") or ""
        if not _PATCH_TAIL_CMD.search(cmd):
            break
        tail_start = idx

    tail = steps[tail_start:]
    has_clean = any(
        _CLEAN_DIFF_TO_PATCH.search((t["args"] or {}).get("command", "") or "")
        for t in tail
    )
    if has_clean:
        # Strip any broken siblings, keep clean ones.
        keep = []
        for t in tail:
            cmd = (t["args"] or {}).get("command", "") or ""
            if _BROKEN_DIFF_PAT.search(cmd):
                continue
            keep.append(t)
        return steps[:tail_start] + keep

    # No clean submission found — strip the broken block and append fallback
    out = steps[:tail_start]
    out.append({
        "tool": "Bash",
        "args": {"command": "git diff > /workspace/repo/patch.txt"},
        "prose": "Write the unified diff for evaluation.",
        "result": "",
        "source": "submission_fallback",
        "from_refs": [],
    })
    out.append({
        "tool": "Bash",
        "args": {"command": "cat /workspace/repo/patch.txt"},
        "prose": "Sanity-check the patch before exit.",
        "result": "",
        "source": "submission_fallback",
        "from_refs": [],
    })
    return out


def apply_ops(indexed: list[dict], op_list: list[dict]) -> tuple[list[dict], list[str]]:
    """Resolve the ordered list of {ref}/{new} entries into synthesized
    steps. Returns (synth_steps, rejected_messages). Bad `new` ops are
    rejected and recorded; Flash gets no benefit of the doubt."""
    by_idx = {s["i"]: s for s in indexed}
    out: list[dict] = []
    rejected: list[str] = []

    for entry in op_list:
        if "ref" in entry:
            ref = entry["ref"]
            base = by_idx.get(ref)
            if not base:
                rejected.append(f"ref={ref} not in indexed steps")
                continue
            out.append({
                "tool": base["tool"],
                "args": base["args"],
                "prose": entry.get("new_rationale") or base.get("prose", ""),
                "result": base.get("result", ""),
                "source": "kept",
                "from_refs": [ref],
            })
        elif "new" in entry:
            step = entry.get("new") or {}
            tool = step.get("tool", "")
            args = step.get("args", {})
            ok, reason = _new_step_is_allowed(tool, args)
            if not ok:
                rejected.append(reason)
                continue
            result = entry.get("synthetic_result") or _synthetic_result_for(tool, args)
            out.append({
                "tool": tool,
                "args": args,
                "prose": entry.get("rationale", ""),
                "result": result,
                "source": "inserted",
                "from_refs": [],
            })
        else:
            rejected.append(f"malformed entry: {entry!r}"[:120])
    return out, rejected


def build_messages(traj: dict, synth_steps: list[dict]) -> list[dict]:
    """Build a Format B (OpenAI tool-calls) messages list."""
    msgs: list[dict] = []
    # system prompt (if any in original — claude-code logs typically don't have system
    # for the agent message log; the task prompt is the first user message)
    first_user = next((m for m in traj["messages"] if m["role"] == "user"), None)
    if first_user:
        msgs.append({"role": "user", "content": first_user["content"]})

    for n, s in enumerate(synth_steps):
        call_id = f"call_{n+1}"
        prose = s.get("prose") or ""
        msgs.append(_tool_call_msg(s["tool"], s["args"], prose, call_id))
        msgs.append(_tool_result_msg(call_id, s.get("result") or ""))

    return msgs


# ---------- conversation.json derivation ----------

def derive_conversation(synth_per_agent: dict) -> list[dict]:
    """Walk synth steps across agents and pull out coop messages. A coop
    message is a Bash step whose command starts with coop-send or
    coop-broadcast. Returns a list of {from, to, message, step_idx_in_agent}."""
    convo = []
    for agent_id, info in synth_per_agent.items():
        for idx, s in enumerate(info["synth_steps"]):
            if s["tool"] not in ("Bash", "bash"):
                continue
            cmd = (s["args"] or {}).get("command", "") or ""
            cmd_stripped = cmd.strip()
            recipient = None
            text = None
            if cmd_stripped.startswith("coop-broadcast "):
                text = cmd_stripped[len("coop-broadcast "):].strip().strip('"').strip("'")
                recipient = "*"
            elif cmd_stripped.startswith("coop-send "):
                rest = cmd_stripped[len("coop-send "):].strip()
                parts = rest.split(None, 1)
                if len(parts) == 2:
                    recipient = parts[0]
                    text = parts[1].strip().strip('"').strip("'")
            if text:
                convo.append({
                    "from": agent_id,
                    "to": recipient,
                    "message": text,
                    "step_idx_in_agent": idx,
                })
    return convo


# ---------- output path ----------

def output_dir_for(traj_paths: list[Path]) -> Path:
    """Mirror logs/<rest> under logs/synth_traj/<rest>."""
    p = traj_paths[0].resolve().parent
    rel = p.relative_to(LOGS_ROOT)
    return LOGS_ROOT / "synth_traj" / rel


# ---------- main ----------

MIN_INDEXED_STEPS_PER_AGENT = 5  # below this an agent didn't really run


def _check_degenerate(per_agent: dict) -> str | None:
    """Return a reason-string if any agent is too degenerate to synthesize from."""
    for agent_id, info in per_agent.items():
        n = len(info["indexed"])
        raw_status = (info["traj"].get("status") or "").lower()
        if n < MIN_INDEXED_STEPS_PER_AGENT:
            return f"{agent_id} has only {n} indexed steps (< {MIN_INDEXED_STEPS_PER_AGENT})"
        if raw_status == "error" and n < 10:
            return f"{agent_id} status=Error with {n} steps (likely crashed early)"
    return None


def synthesize(target: Path, model: str = "gemini/gemini-3.5-flash") -> dict:
    traj_paths = find_trajs(target)
    if not traj_paths:
        raise FileNotFoundError(f"no traj files found in {target}")

    # Build per_agent up-front so we can check degeneracy before paying for an LLM call
    per_agent = {}
    for tp in traj_paths:
        td = load_traj(tp)
        agent_id = td.get("agent_id") or tp.stem
        per_agent[agent_id] = {
            "traj_path": str(tp),
            "traj": td,
            "indexed": index_traj(td),
        }

    skip_reason = _check_degenerate(per_agent)
    if skip_reason:
        return {
            "skipped": True,
            "reason": skip_reason,
            "pair_dir": str(target),
            "agents": {a: {"indexed_steps": len(info["indexed"]),
                           "raw_steps": info["traj"].get("steps"),
                           "raw_status": info["traj"].get("status")}
                       for a, info in per_agent.items()},
        }

    prompt = build_prompt_from(per_agent, traj_paths[0].parent)
    flash_out, meta = call_flash(prompt, model=model)
    if flash_out is None:
        return {"meta": meta, "error": "Flash failed to produce valid JSON"}

    agents_list = flash_out.get("agents", {})
    out_dir = output_dir_for(traj_paths)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = {"meta": meta, "agents": {}, "output_dir": str(out_dir)}

    synth_per_agent = {}
    rejected_all: dict[str, list[str]] = {}
    for agent_id, info in per_agent.items():
        op_list = agents_list.get(agent_id) or []
        synth_steps, rejected = apply_ops(info["indexed"], op_list)
        synth_steps = _normalize_submission(synth_steps)
        if rejected:
            rejected_all[agent_id] = rejected
        synth_per_agent[agent_id] = {
            "synth_steps": synth_steps,
            "traj_in": info["traj"],
        }
        # write file mirroring the original
        original_path = Path(info["traj_path"])
        out_path = out_dir / original_path.name
        td_in = info["traj"]
        out_traj = {
            "repo": td_in.get("repo"),
            "task_id": td_in.get("task_id"),
            "feature_id": td_in.get("feature_id"),
            "agent_id": td_in.get("agent_id") or agent_id,
            "model": td_in.get("model"),
            "synthetic": True,
            "synthesizer_model": model,
            "source_traj_path": str(original_path),
            "raw_messages": len(td_in["messages"]),
            "raw_steps": td_in.get("steps"),
            "kept_steps": len(synth_steps),
            "messages": build_messages(td_in, synth_steps),
        }
        out_path.write_text(json.dumps(out_traj, indent=2))
        summary["agents"][agent_id] = {
            "in_msgs": len(td_in["messages"]),
            "in_steps": td_in.get("steps"),
            "indexed_steps": len(info["indexed"]),
            "synth_steps": len(synth_steps),
            "out_path": str(out_path),
        }

    # conversation.json derived from coop calls
    convo = derive_conversation(synth_per_agent)
    (out_dir / "conversation.json").write_text(json.dumps(convo, indent=2))
    summary["conversation_events"] = len(convo)
    if rejected_all:
        summary["rejected_new_ops"] = rejected_all

    # also dump raw Flash output for debugging
    (out_dir / "_synthesis_meta.json").write_text(json.dumps({
        "meta": meta,
        "flash_output": flash_out,
    }, indent=2))

    return summary


if __name__ == "__main__":
    target = Path(sys.argv[1])
    out = synthesize(target)
    print(json.dumps(out, indent=2))
