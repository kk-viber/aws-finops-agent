"""Command line entry point: `finops-agent audit ...`."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from .agent.planner import rank_deterministic, rank_with_claude
from .checks import run_all
from .iac.locate import load_state
from .iac.prs import GitHubClient, build_drafts, write_drafts
from .pricing import PriceBook
from .report import markdown
from .snapshot import Snapshot


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="finops-agent", description="Read-only AWS cost audit with Terraform PR drafts.")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("audit", help="Run the audit")
    src = a.add_mutually_exclusive_group(required=True)
    src.add_argument("--fixtures", nargs="+", help="Snapshot JSON file(s), one per region (demo mode, no AWS needed)")
    src.add_argument("--live", action="store_true", help="Collect from AWS with read-only calls")
    a.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"),
                   help="Region, or several separated by commas (us-east-1,eu-west-1)")
    a.add_argument("--profile", help="AWS profile name (use a read-only role)")
    a.add_argument("--tf-dir", help="Terraform directory to draft fixes against")
    a.add_argument("--tf-state", help="`terraform show -json` output for that directory")
    a.add_argument("--prices", help="JSON file overriding list prices")
    a.add_argument("--only", help="Comma-separated check IDs to run")
    a.add_argument("--use-claude", action="store_true", help="Rank and explain findings with Claude")
    a.add_argument("--out", default="out", help="Output folder for report and PR drafts")
    a.add_argument("--save-snapshot", action="store_true", help="Also write the collected snapshot JSON")
    a.add_argument("--baseline", help="findings.json from an earlier run, to show what's new and what got fixed")
    a.add_argument("--open-prs", action="store_true",
                   help="Open draft PRs on GitHub (needs GITHUB_TOKEN and --repo). Default is local drafts only.")
    a.add_argument("--repo", help="owner/name of the Terraform repo for --open-prs")
    a.add_argument("--repo-root", help="Local checkout root of that repo (defaults to --tf-dir)")
    sub.add_parser("checks", help="List available checks")
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    if args.command == "checks":
        from .checks import REGISTRY, run_all as _load  # noqa: F401
        _load(Snapshot.from_dict({}), PriceBook())
        print("\n".join(sorted(REGISTRY)))
        return 0

    warnings: list[str] = []
    snaps: list[Snapshot] = []
    if args.live:
        from .collectors.aws import collect
        for region in [r.strip() for r in args.region.split(",") if r.strip()]:
            s, w = collect(region, args.profile)
            snaps.append(s)
            warnings += [f"{region}: {x}" for x in w]
    else:
        snaps = [Snapshot.load(p) for p in args.fixtures]
    snap = snaps[0]
    if len(snaps) > 1:
        snap = Snapshot(**{**snap.__dict__, "region": ", ".join(s.region for s in snaps)})

    out = Path(args.out)
    from .checks import run_regions
    findings = run_regions(snaps, PriceBook.from_file(args.prices), set(args.only.split(",")) if args.only else None)
    summary = None
    if args.use_claude:
        findings, summary = rank_with_claude(findings)
    else:
        findings = rank_deterministic(findings)

    drafts, unmanaged = [], []
    if args.tf_dir:
        drafts, unmanaged = build_drafts(findings, args.tf_dir, load_state(args.tf_state))
        write_drafts(drafts, out, Path(args.tf_dir).parent)

    from . import history
    previous = history.load(args.baseline)
    changes = history.compare(previous, findings) if previous is not None else None
    md = markdown.render(snap, findings, summary, drafts, unmanaged, warnings, changes)
    markdown.write(out, md, findings)
    from .report import html
    html.write(out, html.build_data(snap, findings, drafts, unmanaged,
                                    Path(args.tf_dir).parent if args.tf_dir else None, summary, changes))
    if args.save_snapshot:
        import json
        for s in snaps:
            name = "snapshot.json" if len(snaps) == 1 else f"snapshot-{s.region}.json"
            (out / name).write_text(json.dumps(s.to_dict(), indent=2))

    total = sum(f.monthly_saving_usd or 0 for f in findings)
    if changes:
        print(f"Since the last run: {len(changes['new'])} new, {len(changes['resolved'])} fixed.")
    print(f"{len(findings)} findings, about ${total:,.2f}/month. Report: {out / 'report.md'}. Dashboard: {out / 'dashboard.html'}. PR drafts: {len(drafts)}")

    if args.open_prs:
        token = os.environ.get("GITHUB_TOKEN")
        if not (token and args.repo and args.tf_dir):
            print("--open-prs needs GITHUB_TOKEN, --repo and --tf-dir", file=sys.stderr)
            return 2
        gh = GitHubClient(args.repo, token)
        root = Path(args.repo_root or args.tf_dir)
        for d in drafts:
            print("Opened", gh.open_pr(d, root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
