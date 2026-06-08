from __future__ import annotations

import litellm

from cooperhelp.generate.prompts import ACK_PROMPT, select_prompt
from cooperhelp.models import Memo, RegressionCase


def _format_prior_messages(messages: list[str]) -> str:
    if not messages:
        return "(No prior coordination messages — this is the first exchange.)"
    lines = []
    for i, msg in enumerate(messages, 1):
        lines.append(f"[Message {i}]\n{msg.strip()}")
    return "\n\n".join(lines)


def generate_memo(
    case: RegressionCase,
    agent2_patch: str,
    gt_patch_f2: str,
    feature1_md: str,
    feature2_md: str,
    model: str,
    classify_model: str | None = None,
    prior_messages: list[str] | None = None,
) -> Memo:
    error_category: str | None = None

    if classify_model is not None:
        from cooperhelp.generate.classify import classify_trajectory
        error_category, _ = classify_trajectory(case.coop_traj_path, classify_model)
        if error_category == "unknown":
            error_category = None

    prompt = select_prompt(error_category).format(
        feature1_md=feature1_md.strip(),
        feature2_md=feature2_md.strip(),
        agent2_patch=agent2_patch.strip(),
        gt_patch_f2=gt_patch_f2.strip(),
        prior_messages=_format_prior_messages(prior_messages or []),
    )
    response = litellm.completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    content = response.choices[0].message.content.strip()
    return Memo(case=case, content=content, model_used=model, error_category=error_category)


def generate_acknowledgment(
    memo: str,
    gt_patch_f1: str,
    feature1_md: str,
    model: str,
) -> str:
    """Generate Agent 1's reply to Agent 2's coordination message."""
    prompt = ACK_PROMPT.format(
        feature1_md=feature1_md.strip(),
        memo=memo.strip(),
        gt_patch_f1=gt_patch_f1.strip(),
    )
    response = litellm.completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    return response.choices[0].message.content.strip()

