# Architecture

```mermaid
flowchart LR
    subgraph AWS["AWS account (read-only)"]
        EC2[EC2 / EBS / EIP]
        ELB[Load balancers]
        S3[S3]
        CW[CloudWatch metrics and logs]
        CE[Cost Explorer]
    end

    subgraph Agent["aws-finops-agent"]
        G[Read-only guard<br/>blocks any non-read call]
        COL[Collectors]
        SNAP[(Snapshot JSON)]
        CHK[14 checks<br/>pure functions]
        PLAN[Planner<br/>Claude or deterministic]
        REP[Report<br/>Markdown + JSON]
        IAC[IaC patcher<br/>state lookup + minimal HCL edit]
    end

    FIX[(Fixtures<br/>demo mode)]
    TF[(Terraform repo)]
    PR[Draft pull requests<br/>human reviews and merges]

    AWS -- Describe / List / Get --> G --> COL --> SNAP
    FIX --> SNAP
    SNAP --> CHK --> PLAN --> REP
    PLAN --> IAC
    TF --> IAC --> PR
```

## Flow

1. **Collect.** Collectors call only read APIs through a boto3 session with the read-only guard installed. The IAM role is read-only too, with an explicit deny on everything else. Output is one normalized snapshot.
2. **Check.** Each check is a pure function of the snapshot, so all of them are unit-tested against fixtures with no AWS account.
3. **Plan.** With an Anthropic API key, Claude ranks findings and writes the explanation an engineer reads in the PR. It sees findings only: no credentials, no AWS access, no tools. Without a key the deterministic ranker is used, and the agent behaves the same apart from the wording.
4. **Patch.** Each finding's AWS ID is mapped to a Terraform address through `terraform show -json` state, and the smallest edit is made in memory. Deletes get their own PR and a `needs-human-review` label. Resources not in Terraform stay in the report.
5. **Propose.** By default PRs are written as local drafts (`out/prs/*`). With `--open-prs` they are opened as draft PRs using a GitHub token scoped to one repository. Nothing ever runs `terraform apply`.

## Safety model

| Layer | What it stops |
|---|---|
| IAM policy with explicit deny (`iam/readonly-policy.json`) | Any write, even if code is wrong |
| OIDC role for GitHub Actions | Long-lived AWS keys in the repo |
| Read-only boto3 guard (tested) | A bug or prompt turning into a write call |
| Claude sees findings only | The model taking actions on its own |
| Draft PRs, human merge | Changes reaching AWS without review |
| Dry-run by default | Surprise PRs |
