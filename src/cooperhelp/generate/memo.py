from __future__ import annotations

import litellm

from cooperhelp.generate.prompts import select_prompt
from cooperhelp.models import Memo, RegressionCase


def generate_memo(
    case: RegressionCase,
    agent2_patch: str,
    gt_patch_f2: str,
    feature1_md: str,
    feature2_md: str,
    model: str,
    classify_model: str | None = None,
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
    )
    response = litellm.completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    content = response.choices[0].message.content.strip()
    return Memo(case=case, content=content, model_used=model, error_category=error_category)

