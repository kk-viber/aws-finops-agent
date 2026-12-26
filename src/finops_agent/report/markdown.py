"""Markdown and JSON reports."""

from __future__ import annotations

import json
from pathlib import Path

from ..models import Finding
from ..snapshot import Snapshot


def money(v: float | None) -> str:
    return "unknown" if v is None else f"${v:,.2f}"


def render(snap: Snapshot, findings: list[Finding], summary: str | None, drafts: list, unmanaged: list,
           warnings: list[str] | None = None, changes: dict | None = None) -> str:
    total = sum(f.monthly_saving_usd or 0 for f in findings)
    spend = sum(snap.cost_by_service_30d.values())
    lines = [
        f"# Cost audit: {snap.account_alias} ({snap.region})",
        "",
        f"Collected {snap.collected_at:%Y-%m-%d %H:%M} UTC. Read-only audit; nothing in AWS was changed.",
        "",
        f"- **Findings:** {len(findings)}",
        f"- **Estimated saving:** {money(total)} per month"
        + (f" ({total / spend:.0%} of the last 30 days' spend)" if spend else ""),
        f"- **Pull requests drafted:** {len(drafts)}",
        "",
    ]
    if summary:
        lines += ["## Summary", "", summary, ""]
    if changes:
        from ..history import markdown as changes_md
        lines += changes_md(changes)
    if snap.cost_by_service_30d:
        lines += ["## Spend, last 30 days", "", "| Service | Cost |", "|---|---|"]
        for svc, cost in list(snap.cost_by_service_30d.items())[:8]:
            lines.append(f"| {svc} | {money(cost)} |")
        lines.append("")
    regions = sorted({f.region for f in findings if f.region})
    if len(regions) > 1:
        lines += ["## By region", "", "| Region | Findings | Saving/mo |", "|---|---|---|"]
        for r in regions:
            rf = [f for f in findings if f.region == r]
            lines.append(f"| {r} | {len(rf)} | {money(sum(f.monthly_saving_usd or 0 for f in rf))} |")
        lines.append("")
    multi = len(regions) > 1
    lines += ["## Findings", "", "| # | Check | Resource | " + ("Region | " if multi else "") + "Saving/mo | Severity | Fix |",
              "|---|---|---|" + ("---|" if multi else "") + "---|---|---|"]
    for n, f in enumerate(findings, start=1):
        fix = f.fix.kind.value.replace("_", " ") + (" (needs review)" if f.needs_human_review else "")
        lines.append(f"| {n} | {f.title} | {f.resource_name} | " + (f"{f.region} | " if multi else "")
                     + f"{money(f.monthly_saving_usd)} | {f.severity.value} | {fix} |")
    lines += ["", "## Details", ""]
    for n, f in enumerate(findings, start=1):
        lines += [f"**{n}. {f.title}: {f.resource_name}** (`{f.resource_id}`)", "",
                  f"- Evidence: {f.evidence}", f"- Recommendation: {f.recommendation}"]
        if f.explanation and f.explanation != f"{f.evidence}. {f.recommendation}":
            lines.append(f"- Why it matters: {f.explanation}")
        lines.append("")
    if drafts:
        lines += ["## Pull requests", "", "| Branch | Title | Saving/mo |", "|---|---|---|"]
        for d in drafts:
            lines.append(f"| `{d.branch}` | {d.title} | {money(d.saving)} |")
        lines.append("")
    not_in_tf = [c for c in unmanaged if c.note.startswith("not managed")]
    if not_in_tf:
        lines += ["## Not managed by Terraform", "",
                  "These have no matching resource in the Terraform state, so they are report-only. "
                  "Add an `import` block to bring them under code, or fix them by hand.", ""]
        for c in not_in_tf:
            lines.append(f"- {c.finding.title}: {c.finding.resource_name} (`{c.finding.resource_id}`)")
        lines.append("")
    if warnings:
        lines += ["## Collection warnings", ""] + [f"- {w}" for w in warnings] + [""]
    lines += ["## Method", "",
              "Savings use approximate us-east-1 on-demand list prices (see `pricing.py`). "
              "They rank findings; they are not a bill. Idle checks use 14 days of CloudWatch data."]
    return "\n".join(lines) + "\n"


def write(out_dir: Path, markdown: str, findings: list[Finding]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text(markdown)
    (out_dir / "findings.json").write_text(json.dumps([f.to_dict() for f in findings], indent=2))
