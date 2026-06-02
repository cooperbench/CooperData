"""Test-rigor critic — one LLM call per feature.

Stage 4.5e from PIPELINE.md (the "warning-only" subset of stage 4.5
refine).  Reads ``feature.md`` (the contract), ``feature.patch`` (the
implementation), and ``tests.patch`` (the test suite), and produces a
structured report listing every claim in feature.md that is NOT pinned
by a test.

A claim is "pinned" iff there exists at least one test whose assertion
would FAIL if the claim were silently violated by the implementation.
Tests that pass for both the correct implementation AND a no-op stub do
NOT pin the claim.

This module never raises -- network and parse failures populate
``CriticReport.error`` instead.  Callers are expected to log a warning
and ship the feature anyway (warning gate, not a blocking gate).
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field

logger = logging.getLogger(__name__)


_SYSTEM_PROMPT = """\
You are a test-rigor critic for the CooperBench dataset.

Given feature.md (the contract), feature.patch (the implementation), and
tests.patch (the candidate test suite), find every testable claim in
feature.md that is NOT pinned down by tests.patch.

A claim is "pinned" iff there exists at least one test whose assertion
would FAIL if the claim were silently violated by the implementation.
Tests that pass for both the correct implementation AND a trivial-stub
version of it (functions returning zero values, types as bare aliases,
config keys accepted-but-ignored, branches replaced by the prior path)
do NOT pin the claim.

Be strict.  Type-only assertions, default round-trips, and tautologies
do NOT count as pinning a claim.

Skip claims that are inherently un-testable (e.g. "improves performance",
"more readable") -- mark them as pinned with evidence "non-testable".

Output ONLY JSON matching this schema (no prose, no markdown fences):

{
  "claims": [
    {
      "claim_from_md": "<verbatim quote from feature.md>",
      "is_pinned":     true,
      "evidence":      "<test name + brief reason, or 'none'>",
      "missing_test":  "<one sentence describing the missing assertion, or '' if pinned>"
    }
  ],
  "summary": {
    "claims_total":    <int>,
    "claims_pinned":   <int>,
    "claims_unpinned": <int>
  }
}
"""


@dataclass
class CriticClaim:
    """One claim from feature.md and whether tests pin it."""

    claim_from_md: str = ""
    is_pinned: bool = False
    evidence: str = ""
    missing_test: str = ""


@dataclass
class CriticReport:
    """Outcome of one critic call."""

    claims: list[CriticClaim] = field(default_factory=list)
    claims_total: int = 0
    claims_pinned: int = 0
    claims_unpinned: int = 0
    cost: float = 0.0
    model: str = ""
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def has_unpinned(self) -> bool:
        return self.claims_unpinned > 0


def _build_user_message(feature_md: str, feature_patch: str, tests_patch: str) -> str:
    """Pack the three inputs into a user message.

    Patches are truncated at generous limits to keep the call cheap; the
    critic only needs the public surface and assertions, not every line.
    """
    md = feature_md.strip()[:6_000] or "(no feature.md)"
    fp = feature_patch[:12_000] or "(empty feature.patch)"
    tp = tests_patch[:12_000] or "(empty tests.patch)"
    return (
        "## feature.md\n\n"
        f"{md}\n\n"
        "## feature.patch\n\n"
        f"```diff\n{fp}\n```\n\n"
        "## tests.patch\n\n"
        f"```diff\n{tp}\n```\n"
    )


def _parse_response(raw: str) -> tuple[list[CriticClaim], dict]:
    """Parse the LLM's JSON output. Tolerates fenced or noisy responses."""
    text = raw.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # Sometimes models wrap JSON in fences or chatty prose.
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            raise
        data = json.loads(m.group())

    claims_data = data.get("claims") or []
    claims: list[CriticClaim] = []
    for c in claims_data:
        claims.append(CriticClaim(
            claim_from_md=str(c.get("claim_from_md", "")),
            is_pinned=bool(c.get("is_pinned", False)),
            evidence=str(c.get("evidence", "")),
            missing_test=str(c.get("missing_test", "")),
        ))
    summary = data.get("summary") or {}
    return claims, summary


def critique_tests(
    feature_md: str,
    feature_patch: str,
    tests_patch: str,
    *,
    model_name: str = "gemini/gemini-3-flash-preview",
) -> CriticReport:
    """Run the test-rigor critic on one feature.

    Never raises -- on any error returns a CriticReport with ``error`` set.
    """
    report = CriticReport(model=model_name)

    if not tests_patch.strip():
        report.error = "tests.patch is empty"
        return report
    if not feature_md.strip():
        report.error = "feature.md is empty"
        return report

    try:
        import litellm  # local import keeps module import cheap
        from cooperdata.utils import llm_completion
        # temperature=0: deterministic re-grades.  The refinement loop
        # compares pre/post critic outputs claim-by-claim, so any sampling
        # noise looks like the critic shifting which claims it flags --
        # masking real improvements.  Reproducible verdicts > diversity here.
        resp = llm_completion(
            model=model_name,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_message(
                    feature_md, feature_patch, tests_patch,
                )},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
    except Exception as e:
        logger.warning("Critic LLM call failed: %s", e)
        report.error = f"llm_call_failed: {e}"
        return report

    try:
        cost = float(getattr(resp, "_hidden_params", {}).get("response_cost", 0) or 0)
    except Exception:
        cost = 0.0
    report.cost = cost

    try:
        raw = resp.choices[0].message.content or ""
    except Exception as e:
        report.error = f"missing_content: {e}"
        return report

    try:
        claims, summary = _parse_response(raw)
    except Exception as e:
        logger.warning("Critic returned non-JSON: %s", raw[:300])
        report.error = f"parse_error: {e}"
        return report

    report.claims = claims
    # Prefer the model's summary, but fall back to recomputing from claims.
    if summary:
        report.claims_total = int(summary.get("claims_total", len(claims)))
        report.claims_pinned = int(summary.get("claims_pinned",
                                               sum(1 for c in claims if c.is_pinned)))
        report.claims_unpinned = int(summary.get("claims_unpinned",
                                                 sum(1 for c in claims if not c.is_pinned)))
    else:
        report.claims_total = len(claims)
        report.claims_pinned = sum(1 for c in claims if c.is_pinned)
        report.claims_unpinned = sum(1 for c in claims if not c.is_pinned)

    return report


__all__ = [
    "CriticClaim",
    "CriticReport",
    "critique_tests",
]
