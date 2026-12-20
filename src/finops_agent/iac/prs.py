"""Group findings into pull requests, write them as local drafts, and optionally open them on GitHub."""

from __future__ import annotations

import base64
import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..models import Finding, FixKind
from .patch import PatchSet, apply_fixes

LABELS = {"needs-human-review": "needs-human-review", "finops": "finops"}


@dataclass
class PullRequestDraft:
    slug: str
    title: str
    body: str
    patch: PatchSet
    labels: list[str]
    branch: str

    @property
    def saving(self) -> float:
        return sum(c.finding.monthly_saving_usd or 0 for c in self.patch.changes if c.applied)


def group(findings: list[Finding]) -> list[list[Finding]]:
    """One PR per fix type; each delete gets its own PR so it can be reviewed and reverted alone."""
    groups: dict[str, list[Finding]] = {}
    singles: list[list[Finding]] = []
    for f in findings:
        if f.fix.kind == FixKind.REPORT_ONLY:
            continue
        if f.fix.kind == FixKind.DELETE:
            singles.append([f])
        else:
            groups.setdefault(f.check_id, []).append(f)
    ordered = list(groups.values()) + singles
    return sorted(ordered, key=lambda g: -sum(f.monthly_saving_usd or 0 for f in g))


def build_drafts(findings: list[Finding], tf_dir: str | Path, state_index: dict) -> tuple[list[PullRequestDraft], list]:
    drafts, unmanaged = [], []
    n = 0
    for batch in group(findings):
        ps = apply_fixes(batch, tf_dir, state_index)
        unmanaged.extend(c for c in ps.changes if not c.applied)
        if not ps.has_edits:
            continue
        n += 1
        applied = [c.finding for c in ps.changes if c.applied]
        first = applied[0]
        delete = first.fix.kind == FixKind.DELETE
        title = (f"finops: remove {first.resource_name} ({first.title.lower()})" if delete
                 else f"finops: {first.title.lower()} ({len(applied)} resource{'s' * (len(applied) > 1)})")
        labels = [LABELS["finops"]] + ([LABELS["needs-human-review"]] if any(f.needs_human_review for f in applied) else [])
        slug = f"{n:02d}-{first.check_id}" + (f"-{_short(first.resource_id)}" if delete else "")
        d = PullRequestDraft(slug, title, "", ps, labels, f"finops/{slug}")
        d.body = render_body(d, applied)
        drafts.append(d)
    return drafts, unmanaged


def _short(resource_id: str) -> str:
    return resource_id.rsplit("/", 1)[-1][-8:]


def render_body(d: PullRequestDraft, applied: list[Finding]) -> str:
    lines = [
        f"**Estimated saving: ${d.saving:,.2f}/month** (list-price estimate, see the report for method)",
        "",
        "Opened by aws-finops-agent from a read-only audit. Nothing has been changed in AWS: "
        "this PR only edits Terraform. Review the plan below, then merge to let your normal pipeline apply it.",
        "",
        "| Resource | Terraform address | Evidence | Saving/mo | Confidence |",
        "|---|---|---|---|---|",
    ]
    for c in d.patch.changes:
        if not c.applied:
            continue
        f = c.finding
        saving = f"${f.monthly_saving_usd:,.2f}" if f.monthly_saving_usd is not None else "unknown"
        lines.append(f"| {f.resource_name} | `{c.address}` | {f.evidence} | {saving} | {f.confidence} |")
    lines += ["", "### Why"]
    for f in applied:
        lines.append(f"- **{f.resource_name}:** {f.explanation or f.recommendation}")
    if any(f.needs_human_review for f in applied):
        lines += ["", "> **Needs human review.** This removes a resource. Check owners, DNS and allow-lists first, "
                  "and take a snapshot or backup where it applies."]
    lines += [
        "",
        "### Rollback",
        "Revert this PR and apply again. For a removed resource, restore from the snapshot or re-create it from the reverted code.",
        "",
        "### Before merging",
        "Run `terraform plan` on this branch and check that it only touches the resources listed above.",
    ]
    return "\n".join(lines)


def write_drafts(drafts: list[PullRequestDraft], out_dir: Path, tf_root: Path) -> None:
    for d in drafts:
        folder = out_dir / "prs" / d.slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "PR.md").write_text(f"# {d.title}\n\nBranch: `{d.branch}`  \nLabels: {', '.join(d.labels)}\n\n{d.body}\n")
        (folder / "changes.diff").write_text(d.patch.diff(tf_root))


class GitHubClient:
    """Minimal GitHub REST client. The token needs contents and pull-requests write on ONE repo only."""

    def __init__(self, repo: str, token: str, api: str = "https://api.github.com", opener=None):
        self.repo, self.token, self.api = repo, token, api
        self._open = opener or urllib.request.urlopen

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            f"{self.api}/repos/{self.repo}{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "aws-finops-agent"},
        )
        with self._open(req) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}

    def open_pr(self, d: PullRequestDraft, repo_root: Path, base: str = "main") -> str:
        base_sha = self._call("GET", f"/git/ref/heads/{base}")["object"]["sha"]
        self._call("POST", "/git/refs", {"ref": f"refs/heads/{d.branch}", "sha": base_sha})
        for path, content in d.patch.files.items():
            if d.patch.originals[path] == content:
                continue
            rel = path.resolve().relative_to(repo_root.resolve()).as_posix()
            current = self._call("GET", f"/contents/{rel}?ref={d.branch}")
            self._call("PUT", f"/contents/{rel}", {
                "message": d.title, "branch": d.branch, "sha": current["sha"],
                "content": base64.b64encode(content.encode()).decode(),
            })
        pr = self._call("POST", "/pulls", {"title": d.title, "head": d.branch, "base": base, "body": d.body, "draft": True})
        if d.labels:
            self._call("POST", f"/issues/{pr['number']}/labels", {"labels": d.labels})
        return pr["html_url"]
