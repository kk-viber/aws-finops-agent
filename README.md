# aws-finops-agent

**A read-only AWS cost audit that turns what it finds into Terraform pull requests.**

It looks at an AWS account, finds money being wasted (idle instances, unattached volumes, gp2 disks, idle load balancers, logs kept forever), estimates the monthly saving for each, and writes the fix as a small Terraform change for a person to review and merge. It never changes AWS itself.

```text
$ finops-agent audit --fixtures fixtures/sample-account.json \
    --tf-dir demo-infra --tf-state fixtures/demo-infra.state.json
19 findings, about $510.07/month. Report: out/report.md. PR drafts: 10
```

On the sample account that is about 40% of the last 30 days' spend. See the [sample report](docs/sample-report.md) and a [sample pull request](docs/sample-pr.md).

Every run also writes `out/dashboard.html`: a single-file, clickable dashboard with savings by check, a filterable list of findings with their evidence, and each drafted PR with its diff. It needs no server; open it in a browser.

## Why

Cloud waste is rarely one big mistake. It is a forgotten 750 GB volume, a load balancer nobody routes to, a log group that keeps data forever. Each costs a little, nobody owns it, and cleaning it up by hand in the console drifts from the infrastructure code. This agent finds that waste continuously and proposes the fix *in code*, through the same review process as any other change.

## What it checks

| Check | Why it costs money | Fix it proposes |
|---|---|---|
| `ebs-unattached` | Unattached volumes are billed in full | Remove the volume (own PR, needs review) |
| `ebs-gp2-to-gp3` | gp3 is about 20% cheaper per GB with better baseline IOPS | `type = "gp3"` |
| `ebs-orphan-snapshot` | Snapshots of deleted volumes, not used by any AMI | Report only |
| `ec2-idle` | CPU under 5% average and 10% peak for 14 days | `instance_type` one size down |
| `ec2-previous-generation` | t2, m4, c4, r4 cost more than their successors | `instance_type` to the next generation |
| `ec2-stopped-with-ebs` | Stopped instances still pay for their disks | Report only, ask the owner |
| `eip-unassociated` | Every public IPv4 address is billed | Release the address (own PR, needs review) |
| `lb-idle` | No healthy targets or no requests in 14 days | Remove the load balancer (own PR, needs review) |
| `nat-idle` | A NAT gateway bills every hour, even with under 1 GB of traffic in 14 days | Remove it (own PR, needs review), or use VPC endpoints |
| `rds-idle` | A database with zero connections in 14 days bills in full | Report only: snapshot, then delete with the owner |
| `rds-previous-generation` | db.t2, db.m4, db.r4 are slower for about the same price | `instance_class` to the next generation |
| `s3-lifecycle` | Incomplete multipart uploads are stored and billed forever | Add a lifecycle rule that aborts them after 7 days |
| `logs-no-retention` | "Never expire" log groups only grow | `retention_in_days = 30` |
| `savings-plans-coverage` | Steady compute under 50% covered by Savings Plans pays on-demand prices | Report only: AWS's own recommendation, for finance to decide |
| `untagged` | Spend without an owner can't be managed | Report only |

## How it works

```mermaid
flowchart LR
    A[AWS account] -- read-only calls --> B[Snapshot]
    F[Sample data] --> B
    B --> C[15 checks]
    C --> D[Planner: Claude or deterministic]
    D --> E[Report]
    D --> G[Terraform patcher]
    T[Terraform repo] --> G --> P[Draft PRs, human merge]
```

1. **Collect** a normalized snapshot of the account with read-only API calls, or load one from a file.
2. **Check** the snapshot. Every check is a pure function, so it is tested without AWS.
3. **Plan.** Optionally, Claude ranks the findings and writes a plain-English explanation for each PR. It sees only the findings, never credentials, and takes no actions. Without an API key a deterministic ranker is used.
4. **Patch.** Each AWS resource is mapped to its Terraform address through the state, and the smallest edit is made. One PR per fix type; every delete gets its own PR and a `needs-human-review` label. Resources that aren't in Terraform stay in the report with a note to import them.

More detail in [docs/architecture.md](docs/architecture.md).

## Safety model

- **Read-only IAM.** [`iam/readonly-policy.json`](iam/readonly-policy.json) allows only Describe/List/Get calls and explicitly denies everything else.
- **A second lock in code.** The boto3 session refuses any API call that isn't a read, even if the role would allow it. There is a test for this.
- **No stored AWS keys.** The weekly GitHub Action assumes the role through OIDC ([`iam/github-oidc-role.tf`](iam/github-oidc-role.tf)).
- **PRs, not changes.** The agent never runs `terraform apply`. By default it writes PR drafts to disk; `--open-prs` opens them as *draft* PRs with a token scoped to one repository.
- **The model can't act.** Claude only ranks and explains. If it is unavailable or declines, the deterministic path takes over.

## Quickstart

Demo mode needs no AWS account:

```bash
pip install -e ".[dev]"
finops-agent audit --fixtures fixtures/sample-account.json \
  --tf-dir demo-infra --tf-state fixtures/demo-infra.state.json --out out
open out/dashboard.html     # clickable dashboard
open out/report.md          # report
ls out/prs/                 # one folder per PR: PR.md + changes.diff
pytest -q                   # 20 tests, including the read-only guard against moto
```

Several regions in one run: pass `--region us-east-1,eu-west-1` (live) or several snapshot files (`--fixtures us.json eu.json`). The report adds a by-region table; account-wide checks such as Savings Plans run once.

Against your own account (use a read-only role):

```bash
pip install -e ".[aws]"
finops-agent audit --live --region us-east-1 --profile finops-readonly \
  --tf-dir ../infra --tf-state <(cd ../infra && terraform show -json) --out out
```

Add `--baseline out-last-week/findings.json` to see what's new since an earlier run, what got fixed and how much that saved. Add `--use-claude` with `ANTHROPIC_API_KEY` set for ranked, explained findings. Add `--open-prs --repo owner/infra` with `GITHUB_TOKEN` set to open draft PRs.

## Configuration

| Option | Default | Notes |
|---|---|---|
| `--only` | all checks | Comma-separated check IDs |
| `--prices` | built-in | JSON overriding list prices; defaults are approximate us-east-1 on-demand |
| `FINOPS_AGENT_MODEL` | `claude-opus-5-5` | Model used by `--use-claude` |

## Limitations and roadmap

- Saving figures are list-price estimates for ranking, not a bill. Next: exact prices from the AWS Price List API.
- One account per run. Next: AWS Organizations.
- Idle detection uses CPU only. Next: memory via the CloudWatch agent, and Compute Optimizer when enabled.
- Next: Reserved Instance coverage for RDS, a `terraform plan` check on each PR, and a weekly Slack summary.

## Layout

```text
src/finops_agent/
  collectors/   live AWS collection and the read-only guard
  checks/       storage, compute, network, hygiene checks
  agent/        planner (Claude or deterministic)
  iac/          state lookup, HCL patching, PR drafts and GitHub client
  report/       Markdown, JSON and HTML dashboard
fixtures/       synthetic sample account and Terraform state
demo-infra/     synthetic Terraform with deliberate waste
iam/            read-only policy and GitHub OIDC role
docs/           architecture, sample report, sample PR
```

All data in this repository is synthetic.

## Try it in your browser

The `web/` folder is a small web app, deployed to GitHub Pages at **https://kk-viber.github.io/aws-finops-agent/** by [`.github/workflows/pages.yml`](.github/workflows/pages.yml). It shows a sample run, and anyone can load their own files and run the real Python code in the browser with [Pyodide](https://pyodide.org). Nothing is uploaded to a server and no API keys are involved.

Sign-up and sign-in are built in and switched off by default. To switch them on, create a free [Supabase](https://supabase.com) project, put its Project URL and anon public key in [`web/config.js`](web/config.js), and add the Pages address under Authentication > URL Configuration. The anon key is designed to be public; the site stores nothing in the database.

## License

MIT
