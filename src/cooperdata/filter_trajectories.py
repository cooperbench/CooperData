#!/usr/bin/env python3
"""
Filter trajectories in a CooperData dataset by protocol compliance using an LLM judge.

The judge is given the coordination protocol (from --protocol-config if supplied,
otherwise extracted from the trajectory's own user message) and evaluates whether
both agents actually followed it. Works for any setting (plan-first, git,
leader-follower, async, contract-first, question-first, test-impl-split,
reasoning-share, milestone-checkins, explore-plan, ...).

Usage:
    python -m cooperdata.filter_trajectories \\
        --dataset logs/qwen35-9b-plan-first-coop \\
        --setting coop \\
        --judge-model gemini/gemini-3-flash-preview \\
        [--protocol-config path/to/coop_plan_first.yaml] \\
        [--output approved_trajectories.json] \\
        [--workers 4]
"""

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import litellm
import yaml

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class TrajPair:
    pair_dir: Path  # absolute path to the pair directory
    rel_path: str  # relative to dataset root
    repo: str
    task_id: str
    feature_pair: str
    agent_trajs: list[dict] = field(default_factory=list)  # messages per agent, in order


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def find_traj_pairs(dataset_path: Path, setting: str) -> list[TrajPair]:
    """Walk dataset_path/setting and return every complete trajectory pair."""
    setting_dir = dataset_path / setting
    if not setting_dir.exists():
        raise FileNotFoundError(f"Setting directory not found: {setting_dir}")

    pairs = []
    for repo_dir in sorted(setting_dir.iterdir()):
        if not repo_dir.is_dir():
            continue
        for task_dir in sorted(repo_dir.iterdir()):
            if not task_dir.is_dir():
                continue
            for pair_dir in sorted(task_dir.iterdir()):
                if not pair_dir.is_dir():
                    continue
                # Collect agent*_traj.json files (exclude *_full_traj.json)
                traj_files = sorted(f for f in pair_dir.glob("agent*_traj.json") if "_full_" not in f.name)
                if len(traj_files) < 2:
                    continue
                agent_trajs = []
                for tf in traj_files:
                    try:
                        with open(tf) as f:
                            data = json.load(f)
                        agent_trajs.append(data.get("messages", []))
                    except (json.JSONDecodeError, OSError):
                        pass
                if len(agent_trajs) < 2:
                    continue
                pairs.append(
                    TrajPair(
                        pair_dir=pair_dir,
                        rel_path=str(pair_dir.relative_to(dataset_path)),
                        repo=repo_dir.name,
                        task_id=task_dir.name,
                        feature_pair=pair_dir.name,
                        agent_trajs=agent_trajs,
                    )
                )
    return pairs


# ---------------------------------------------------------------------------
# Protocol loading
# ---------------------------------------------------------------------------

# Matches the coordination-protocol section header used across all settings.
_PROTOCOL_HEADERS = "|".join(
    [
        r"Plan-First Coordination Protocol",
        r"Coordination Protocol",
        r"Async Broadcasts",
        r"Contract-First Gate",
        r"Question-First Gate",
        r"Two Gates",
        r"Reasoning-Share Gate",
        r"Milestone",
        r"Explore.{0,30}Plan",
    ]
)
_PROTOCOL_RE = re.compile(
    r"(##\s*(?:" + _PROTOCOL_HEADERS + r")[^\n]*\n.*?)(?=\n## |\Z)",
    re.DOTALL | re.IGNORECASE,
)
_WORKFLOW_RE = re.compile(r"(## Workflow\n.*?)(?=\n## |\Z)", re.DOTALL)


def _extract_protocol_text(text: str) -> str:
    """Pull the coordination-protocol block from any text (template or user msg)."""
    m = _PROTOCOL_RE.search(text)
    if m:
        return m.group(1).strip()
    m2 = _WORKFLOW_RE.search(text)
    return m2.group(1).strip() if m2 else ""


def load_protocol_from_config(config_path: Path) -> str:
    """
    Extract the coordination-protocol section from a YAML agent config.

    Reads `agent.instance_template` and pulls the ## Coordination Protocol …
    section from it. Returns an empty string if no recognisable protocol is found.
    """
    try:
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as exc:
        print(f"WARNING: could not read protocol config {config_path}: {exc}", file=sys.stderr)
        return ""

    template = (cfg or {}).get("agent", {}).get("instance_template", "")
    return _extract_protocol_text(template) if template else ""


def extract_protocol_from_trajectory(messages: list[dict]) -> str:
    """Extract the protocol from the first user message in a trajectory."""
    for m in messages:
        if m.get("role") == "user":
            return _extract_protocol_text(m.get("content", ""))
    return ""


# ---------------------------------------------------------------------------
# Trajectory summarisation — readable_merged.json (preferred)
# ---------------------------------------------------------------------------

# Tool calls shown from the start and end of each agent trajectory.
# The head lets the judge verify ordering/gate requirements (did they send the
# plan message before any bash commands?); the tail lets it verify completion
# requirements (did they send an A3 broadcast before submitting?).
_HEAD_ACTIONS = 6
_TAIL_ACTIONS = 4


def load_merged_entries(pair_dir: Path) -> list[dict] | None:
    """Load readable_merged.json entries, or return None if the file is absent/unreadable."""
    path = pair_dir / "readable_merged.json"
    if not path.exists():
        return None
    try:
        with open(path) as f:
            data = json.load(f)
        return data.get("entries", [])
    except (json.JSONDecodeError, OSError):
        return None


def agent_summary_from_merged(entries: list[dict], agent_label: str) -> dict:
    """
    Summarise one agent's activity from the interleaved readable_merged entries.

    Each action carries its joint_timeline_index — the global position across
    both agents — which lets the judge verify ordering requirements (e.g. was
    the plan message sent before any bash commands in the joint timeline?).

    Each message_sent entry also carries the --wait flag, which several
    protocols explicitly permit or forbid.
    """
    agent_entries = [e for e in entries if e.get("agent") == agent_label]
    actions = [e for e in agent_entries if e["type"] == "action"]
    total = len(actions)

    def fmt_action(per_agent_ordinal: int, e: dict) -> dict:
        return {
            "per_agent_ordinal": per_agent_ordinal,
            "joint_timeline_index": e["index"],
            "content": e["content"][:400],
        }

    head = [fmt_action(i + 1, e) for i, e in enumerate(actions[:_HEAD_ACTIONS])]

    tail_start = max(_HEAD_ACTIONS, total - _TAIL_ACTIONS)
    tail = [fmt_action(tail_start + i + 1, e) for i, e in enumerate(actions[tail_start:])]

    sends = []
    send_ordinal = 1
    for e in agent_entries:
        if e["type"] == "message_sent":
            sends.append(
                {
                    "send_ordinal": send_ordinal,
                    "joint_timeline_index": e["index"],
                    "step": e["step"],
                    "to": e.get("to", ""),
                    "wait": e.get("wait", False),
                    "content": e["content"][:600],
                }
            )
            send_ordinal += 1

    return {
        "total_actions": total,
        "first_actions": head,
        "last_actions": tail,
        "send_message_calls": sends,
    }


# ---------------------------------------------------------------------------
# Trajectory summarisation — _traj.json fallback
# ---------------------------------------------------------------------------


def _all_tool_calls(messages: list[dict]) -> list[tuple[int, dict]]:
    """Return (1-based ordinal, {tool, args}) for every tool call in message order."""
    out: list[tuple[int, dict]] = []
    for m in messages:
        for tc in m.get("tool_calls", []):
            fn = tc.get("function", {})
            out.append((len(out) + 1, {"tool": fn.get("name", ""), "args": fn.get("arguments", "")[:400]}))
    return out


def action_summary_from_traj(messages: list[dict]) -> dict:
    """
    Summarise tool calls from a raw _traj.json messages list.

    Used as a fallback when readable_merged.json is unavailable. Ordering is
    relative to the agent's own trajectory only — joint timeline position is
    not available from this source.
    """
    all_calls = _all_tool_calls(messages)
    total = len(all_calls)

    head = [{"ordinal": i, **c} for i, c in all_calls[:_HEAD_ACTIONS]]

    tail_start = max(_HEAD_ACTIONS, total - _TAIL_ACTIONS)
    tail = [{"ordinal": i, **c} for i, c in all_calls[tail_start:]]

    sends = [{"ordinal": i, "args": c["args"]} for i, c in all_calls if "send_message" in c["args"]]

    return {
        "total_tool_calls": total,
        "first_actions": head,
        "last_actions": tail,
        "send_message_calls": sends,
    }


# ---------------------------------------------------------------------------
# LLM judge
# ---------------------------------------------------------------------------

_JUDGE_SYSTEM = (
    "You are a strict evaluator of multi-agent coordination protocols. "
    "Respond ONLY with a valid JSON object — no markdown fences, no preamble."
)

_RESPONSE_SCHEMA = """{
  "approved": <bool>,
  "agent1_compliant": <bool>,
  "agent2_compliant": <bool>,
  "reason": "<one sentence>"
}"""


def _fmt_agent_section_merged(label: str, summary: dict) -> str:
    total = summary["total_actions"]
    head = summary["first_actions"]
    tail = summary["last_actions"]
    sends = summary["send_message_calls"]

    tail_section = (
        f"### Last actions (per-agent ordinal {total - len(tail) + 1}–{total})\n{json.dumps(tail, indent=2)}"
        if tail
        else f"### Last actions\n(covered by first actions above — agent has {total} total actions)"
    )

    return (
        f"## {label} — {total} actions in joint timeline\n\n"
        f"### First actions (per-agent ordinal 1–{len(head)})\n"
        f"(joint_timeline_index shows position in the interleaved sequence of both agents)\n"
        f"{json.dumps(head, indent=2)}\n\n"
        f"{tail_section}\n\n"
        f"### Messages sent ({len(sends)} total)\n"
        f"(joint_timeline_index and step show exactly when in the joint timeline each message was sent;\n"
        f"wait=true means the agent blocked until the partner replied)\n"
        f"{json.dumps(sends, indent=2) if sends else '(none)'}"
    )


def _fmt_agent_section_fallback(label: str, summary: dict) -> str:
    total = summary["total_tool_calls"]
    head = summary["first_actions"]
    tail = summary["last_actions"]
    sends = summary["send_message_calls"]

    tail_section = (
        f"### Last actions (ordinal {total - len(tail) + 1}–{total})\n{json.dumps(tail, indent=2)}"
        if tail
        else f"### Last actions\n(covered by first actions above — trajectory has {total} total calls)"
    )

    return (
        f"## {label} — {total} tool calls (ordering within own trajectory only)\n\n"
        f"### First actions (ordinal 1–{len(head)})\n"
        f"{json.dumps(head, indent=2)}\n\n"
        f"{tail_section}\n\n"
        f"### All send_message calls ({len(sends)} total, with ordinal position)\n"
        f"{json.dumps(sends, indent=2) if sends else '(none)'}"
    )


def build_judge_prompt(pair: TrajPair, protocol: str) -> str:
    merged_entries = load_merged_entries(pair.pair_dir)

    if merged_entries is not None:
        agent_labels = sorted(set(e["agent"] for e in merged_entries if "agent" in e))
        agent_sections = [
            _fmt_agent_section_merged(label, agent_summary_from_merged(merged_entries, label)) for label in agent_labels
        ]
        source_note = (
            "Evidence source: **readable_merged.json** — actions and messages are shown with "
            "their joint_timeline_index, which is the global position across both agents' "
            "interleaved timelines. Use this to verify ordering requirements precisely."
        )
    else:
        agent_sections = [
            _fmt_agent_section_fallback(f"Agent {i}", action_summary_from_traj(msgs))
            for i, msgs in enumerate(pair.agent_trajs, start=1)
        ]
        source_note = (
            "Evidence source: **agent*_traj.json** (fallback — readable_merged.json not available). "
            "Ordinals are relative to each agent's own trajectory; joint ordering is not available."
        )

    agents_block = "\n\n".join(agent_sections)
    protocol_block = (
        protocol or "(No explicit protocol found — evaluate general communication quality and naturalness.)"
    )

    return f"""## Coordination Protocol

{protocol_block}

---

{source_note}

{agents_block}

---

Evaluate whether the agents followed the coordination protocol above.

Ask yourself:
1. Did agents perform required actions in the correct ORDER (e.g., send a plan message before any file-reading or bash commands)? Use joint_timeline_index to verify this precisely when available.
2. Did each agent send every required message type (plan proposals, role declarations, intent broadcasts, question gates, interface contracts, etc.)?
3. Was the communication substantive, not token compliance (e.g., the message contains an actual plan, not just "I'm starting")?
4. Did agents use or avoid --wait correctly per the protocol (wait=true means the agent blocked for a reply)?

If there is no explicit protocol, approve the trajectory when the agents communicated naturally, coordinated clearly, and avoided duplicate work.

"approved" should be true only if BOTH agents are compliant.

Respond with a JSON object matching this schema exactly:
{_RESPONSE_SCHEMA}"""


def judge_pair(pair: TrajPair, judge_model: str, protocol: str) -> dict:
    prompt = build_judge_prompt(pair, protocol)
    try:
        response = litellm.completion(
            model=judge_model,
            messages=[
                {"role": "system", "content": _JUDGE_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        raw = response.choices[0].message.content
    except Exception:
        # Some providers don't support response_format; retry without it.
        response = litellm.completion(
            model=judge_model,
            messages=[
                {"role": "system", "content": _JUDGE_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )
        raw = response.choices[0].message.content

    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE)
    return json.loads(raw)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Filter CooperData trajectories by protocol compliance using an LLM judge.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--dataset", required=True, help="Path to the dataset run directory (e.g. logs/qwen35-9b-plan-first-coop)"
    )
    parser.add_argument("--setting", required=True, help="Setting subdirectory to scan (e.g. coop)")
    parser.add_argument(
        "--judge-model", required=True, help="LLM judge model in litellm format (e.g. gemini/gemini-3-flash-preview)"
    )
    parser.add_argument(
        "--protocol-config",
        default=None,
        help=(
            "Path to a YAML agent config whose agent.instance_template "
            "contains the coordination protocol. If omitted, the protocol "
            "is extracted from each trajectory's own user message; if none "
            "is found there either, the judge falls back to general "
            "communication quality assessment."
        ),
    )
    parser.add_argument(
        "--output", default="approved_trajectories.json", help="Output filename written inside the dataset directory"
    )
    parser.add_argument("--workers", type=int, default=4, help="Number of parallel judge workers")
    args = parser.parse_args()

    dataset_path = Path(args.dataset).resolve()
    if not dataset_path.exists():
        print(f"ERROR: dataset path not found: {dataset_path}", file=sys.stderr)
        sys.exit(1)

    # Resolve protocol: config file > per-trajectory extraction > general judgement
    shared_protocol: str | None = None
    if args.protocol_config:
        config_path = Path(args.protocol_config)
        shared_protocol = load_protocol_from_config(config_path)
        if shared_protocol:
            print(f"Protocol    : loaded from {config_path}")
        else:
            print(f"WARNING: no protocol found in {config_path}; will extract per-trajectory")

    print(f"Dataset     : {dataset_path}")
    print(f"Setting     : {args.setting}")
    print(f"Judge model : {args.judge_model}")
    if not args.protocol_config:
        print("Protocol    : extracting from each trajectory (no --protocol-config given)")

    pairs = find_traj_pairs(dataset_path, args.setting)
    print(f"Found {len(pairs)} trajectory pairs\n")

    if not pairs:
        print("Nothing to evaluate.")
        sys.exit(0)

    # Report how many pairs have readable_merged.json available
    n_merged = sum(1 for p in pairs if (p.pair_dir / "readable_merged.json").exists())
    print(f"readable_merged.json available: {n_merged}/{len(pairs)} pairs\n")

    all_results: list[dict] = []
    errors: list[dict] = []

    def evaluate(pair: TrajPair) -> tuple[TrajPair, dict | None, str | None]:
        # Use shared protocol if loaded; otherwise extract from this trajectory.
        protocol = shared_protocol
        if protocol is None:
            protocol = ""
            for msgs in pair.agent_trajs:
                protocol = extract_protocol_from_trajectory(msgs)
                if protocol:
                    break
        try:
            return pair, judge_pair(pair, args.judge_model, protocol), None
        except Exception as exc:
            return pair, None, str(exc)

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(evaluate, p): p for p in pairs}
        done = 0
        for fut in as_completed(futures):
            pair, verdict, err = fut.result()
            done += 1
            if err:
                errors.append({"path": pair.rel_path, "error": err})
                print(f"  [{done}/{len(pairs)}] ERROR   {pair.rel_path}: {err}")
                continue

            entry = {
                "path": pair.rel_path,
                "repo": pair.repo,
                "task_id": pair.task_id,
                "feature_pair": pair.feature_pair,
                "approved": verdict.get("approved", False),
                "agent1_compliant": verdict.get("agent1_compliant", False),
                "agent2_compliant": verdict.get("agent2_compliant", False),
                "reason": verdict.get("reason", ""),
            }
            all_results.append(entry)
            label = "APPROVED" if entry["approved"] else "rejected"
            print(f"  [{done}/{len(pairs)}] {label:8s} {pair.rel_path}  —  {entry['reason']}")

    approved = [r for r in all_results if r["approved"]]

    result = {
        "dataset": dataset_path.name,
        "setting": args.setting,
        "judge_model": args.judge_model,
        "protocol_config": args.protocol_config,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_evaluated": len(all_results),
        "total_approved": len(approved),
        "errors": errors,
        "approved_trajectories": approved,
    }

    out_path = dataset_path / args.output
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nApproved {len(approved)}/{len(all_results)} trajectories")
    if errors:
        print(f"Errors   {len(errors)}")
    print(f"Output   {out_path}")


if __name__ == "__main__":
    main()
