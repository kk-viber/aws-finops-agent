"""Rank findings and explain them in plain English.

With an Anthropic API key, Claude reads the findings (never credentials or raw AWS access)
and returns a priority and a one-paragraph explanation for each, as validated JSON.
Without a key, or if the call fails, a deterministic ranker is used, so the agent always works.
"""

from __future__ import annotations

import json
import logging
import os

from ..models import Finding, Severity

log = logging.getLogger(__name__)
MODEL = os.environ.get("FINOPS_AGENT_MODEL", "claude-opus-5-5")

SYSTEM = (
    "You are a FinOps reviewer. You receive findings from a read-only AWS cost audit as JSON. "
    "For each finding, give a priority from 1 (do first) to 5 (do last), weighing monthly saving, "
    "risk of the change, and confidence. Then write a two-sentence explanation for an engineer who will "
    "review the pull request: what is wasteful and what the change does. Be concrete, use the evidence, "
    "and do not invent numbers that are not in the input. Also write a three-sentence summary of the account."
)


def rank_deterministic(findings: list[Finding]) -> list[Finding]:
    weight = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
    ordered = sorted(findings, key=lambda f: (weight[f.severity], -(f.monthly_saving_usd or 0), f.needs_human_review))
    for n, f in enumerate(ordered):
        f.priority = min(5, 1 + n // 3)
        f.explanation = f.explanation or f"{f.evidence}. {f.recommendation}"
    return ordered


def rank_with_claude(findings: list[Finding]) -> tuple[list[Finding], str | None]:
    """Returns (ranked findings, account summary). Falls back to the deterministic ranker on any failure."""
    if not findings:
        return findings, None
    try:
        import anthropic
        from pydantic import BaseModel

        class Ranked(BaseModel):
            finding_id: str
            priority: int
            explanation: str

        class Plan(BaseModel):
            summary: str
            findings: list[Ranked]

        payload = [{k: v for k, v in f.to_dict().items() if k not in ("explanation", "priority")} for f in findings]
        client = anthropic.Anthropic()
        response = client.messages.parse(
            model=MODEL,
            max_tokens=16000,
            output_config={"effort": "medium"},
            system=SYSTEM,
            messages=[{"role": "user", "content": json.dumps(payload, indent=1)}],
            output_format=Plan,
        )
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise RuntimeError(f"no usable output (stop_reason={response.stop_reason})")
        by_id = {r.finding_id: r for r in response.parsed_output.findings}
        for f in findings:
            r = by_id.get(f.id)
            if r:
                f.priority = max(1, min(5, r.priority))
                f.explanation = r.explanation
        ranked = sorted(findings, key=lambda f: (f.priority or 5, -(f.monthly_saving_usd or 0)))
        rank_deterministic([f for f in ranked if f.priority is None])
        return ranked, response.parsed_output.summary
    except Exception as exc:
        log.warning("Claude ranking unavailable, using deterministic ranking: %s", exc)
        return rank_deterministic(findings), None
