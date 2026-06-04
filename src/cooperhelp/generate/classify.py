from __future__ import annotations

import json
import re
from pathlib import Path

import litellm

# Agent behavioural issue labels from the cooperbench taxonomy that are
# relevant to cooperation failures.
_LABELS = [
    "misunderstood_intention",
    "did_not_follow_instruction",
    "insufficient_analysis",
    "insufficient_clarification",
    "improper_tool_use_or_setup",
    "loop_behavior",
    "incomplete_implementation",
    "file_management_errors",
    "scope_creep",
    "insufficient_debugging",
]

_CLASSIFICATION_PROMPT = """\
You are analyzing a failed multi-agent coding trajectory to identify the PRIMARY cause of failure.

Context: Two agents implemented separate git-branch features that must merge cleanly.
This cooperative run FAILED (the merged patch broke tests), but the same task SUCCEEDED
when the agents ran without inter-agent communication. Identify what went wrong in Agent 1's
execution that made it incompatible with Agent 2's changes.

## Agent 1's Trajectory (condensed cooperative run)
{trajectory_text}

## Task
Score each failure reason 0.0–1.0. Scores are independent (not a probability distribution).
Return ONLY a JSON object — no explanation, no markdown:
{{
  "misunderstood_intention": <float>,
  "did_not_follow_instruction": <float>,
  "insufficient_analysis": <float>,
  "insufficient_clarification": <float>,
  "improper_tool_use_or_setup": <float>,
  "loop_behavior": <float>,
  "incomplete_implementation": <float>,
  "file_management_errors": <float>,
  "scope_creep": <float>,
  "insufficient_debugging": <float>
}}"""


def _format_trajectory(traj: list[dict], max_chars: int = 8000) -> str:
    lines: list[str] = []
    for turn in traj:
        source = turn.get("source", "")
        action = turn.get("action", "")
        message = str(turn.get("message") or "")

        if action == "system":
            continue

        if "[Inter-agent message]" in message:
            lines.append(f"[INTER-AGENT] {message}")
        elif source == "user" and action == "message":
            lines.append(f"[TASK] {message[:400]}")
        elif source == "agent":
            lines.append(f"[AGENT:{action}] {message[:150]}")

    text = "\n".join(lines)
    return text[:max_chars]


def classify_trajectory(traj_path: Path, model: str) -> tuple[str, dict[str, float]]:
    """Classify the primary error reason for a failed cooperative trajectory.

    Returns (top_label, {label: score}) using the cooperbench taxonomy.
    Returns ("unknown", {}) if classification fails or the response cannot be parsed.
    """
    traj = json.loads(traj_path.read_text())
    trajectory_text = _format_trajectory(traj)

    prompt = _CLASSIFICATION_PROMPT.format(trajectory_text=trajectory_text)
    response = litellm.completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
    )
    raw = response.choices[0].message.content.strip()

    json_match = re.search(r"\{[^{}]+\}", raw, re.DOTALL)
    if not json_match:
        return "unknown", {}

    try:
        scores: dict[str, float] = json.loads(json_match.group())
    except json.JSONDecodeError:
        return "unknown", {}

    scores = {k: float(v) for k, v in scores.items() if k in _LABELS}
    if not scores:
        return "unknown", {}

    top_label = max(scores, key=lambda k: scores[k])
    return top_label, scores
