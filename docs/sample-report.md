# Cost audit: demo-sandbox (us-east-1)

Collected 2026-12-15 06:00 UTC. Read-only audit; nothing in AWS was changed.

- **Findings:** 15
- **Estimated saving:** $257.95 per month (20% of the last 30 days' spend)
- **Pull requests drafted:** 8

## Spend, last 30 days

| Service | Cost |
|---|---|
| Amazon Elastic Compute Cloud - Compute | $612.40 |
| EC2 - Other | $248.90 |
| Amazon Relational Database Service | $212.00 |
| Amazon Simple Storage Service | $96.10 |
| Amazon Elastic Load Balancing | $41.20 |
| AmazonCloudWatch | $38.75 |
| Amazon Virtual Private Cloud | $21.60 |

## Findings

| # | Check | Resource | Saving/mo | Severity | Fix |
|---|---|---|---|---|---|
| 1 | Unattached EBS volume | old-db-backup | $75.00 | high | delete (needs review) |
| 2 | Idle or oversized EC2 instance | api-server | $70.08 | high | modify |
| 3 | Old snapshot of a deleted volume | pre-migration backup | $25.00 | medium | report only (needs review) |
| 4 | Previous-generation instance type | batch-worker | $21.17 | medium | modify |
| 5 | Idle load balancer | legacy-alb | $16.43 | medium | delete (needs review) |
| 6 | Unattached EBS volume | scratch | $16.00 | medium | delete (needs review) |
| 7 | gp2 volume can move to gp3 | batch-data | $10.00 | medium | modify |
| 8 | Stopped instance still paying for storage | jenkins-old | $10.00 | medium | report only (needs review) |
| 9 | Log group keeps data forever | /aws/lambda/etl-nightly | $5.40 | low | add |
| 10 | Elastic IP not attached to anything | old-vpn | $3.65 | low | delete (needs review) |
| 11 | S3 bucket has no lifecycle rule | demo-sandbox-logs | $3.22 | low | add |
| 12 | gp2 volume can move to gp3 | jenkins-home | $2.00 | low | modify |
| 13 | Missing cost-allocation tags | jenkins-old | $0.00 | low | report only |
| 14 | Missing cost-allocation tags | web-1 | $0.00 | low | report only |
| 15 | Missing cost-allocation tags | scratch | $0.00 | low | report only |

## Details

**1. Unattached EBS volume: old-db-backup** (`vol-0a1b2c3d4e5f60004`)

- Evidence: 750 GB gp2 volume in state 'available' (not attached), created 669 days ago
- Recommendation: Take a final snapshot, then delete the volume.

**2. Idle or oversized EC2 instance: api-server** (`i-0a1b2c3d4e5f60001`)

- Evidence: m5.xlarge: CPU average 2.1% and max 7.8% over 14 days
- Recommendation: Downsize to m5.large. Check memory use first: CloudWatch has no memory metric without the agent.

**3. Old snapshot of a deleted volume: pre-migration backup** (`snap-0a1b2c3d4e5f60001`)

- Evidence: 408 days old, source volume vol-0a1b2c3d4e5f60999 no longer exists, not used by any AMI.
- Recommendation: Confirm no restore need, then delete. Saving is an upper bound because snapshots are incremental.

**4. Previous-generation instance type: batch-worker** (`i-0a1b2c3d4e5f60002`)

- Evidence: c4.xlarge is a previous generation; c5.xlarge is cheaper and faster.
- Recommendation: Move to c5.xlarge. This needs a stop and start, so plan a short window.

**5. Idle load balancer: legacy-alb** (`arn:aws:elasticloadbalancing:us-east-1:111122223333:loadbalancer/app/legacy-alb/0a1b2c3d4e5f6001`)

- Evidence: application load balancer with no healthy targets.
- Recommendation: Confirm with the owner and delete it, with its listeners and target groups.

**6. Unattached EBS volume: scratch** (`vol-0a1b2c3d4e5f60005`)

- Evidence: 200 GB gp3 volume in state 'available' (not attached), created 227 days ago
- Recommendation: Take a final snapshot, then delete the volume.

**7. gp2 volume can move to gp3: batch-data** (`vol-0a1b2c3d4e5f60002`)

- Evidence: 500 GB gp2 volume. gp3 is about 20% cheaper per GB with a 3,000 IOPS baseline.
- Recommendation: Change the volume type to gp3. The change is online, with no detach or downtime.

**8. Stopped instance still paying for storage: jenkins-old** (`i-0a1b2c3d4e5f60003`)

- Evidence: Stopped for 105 days with 100 GB of EBS attached.
- Recommendation: Ask the owner whether it is still needed. If not, snapshot and terminate.

**9. Log group keeps data forever: /aws/lambda/etl-nightly** (`/aws/lambda/etl-nightly`)

- Evidence: Retention is 'never expire', 210 GB stored, 180 GB older than 30 days
- Recommendation: Set retention to 30 days, or export to S3 first if logs must be kept.

**10. Elastic IP not attached to anything: old-vpn** (`eipalloc-0a1b2c3d4e5f60002`)

- Evidence: 198.51.100.20 has no association. AWS charges for every public IPv4 address.
- Recommendation: Release the address unless something (an allow-list, DNS) depends on it.

**11. S3 bucket has no lifecycle rule: demo-sandbox-logs** (`demo-sandbox-logs`)

- Evidence: 820 GB stored, no lifecycle configuration, 140.0 GB in incomplete multipart uploads
- Recommendation: Add a rule that aborts incomplete multipart uploads after 7 days. Review storage-class transitions separately; they depend on access patterns.

**12. gp2 volume can move to gp3: jenkins-home** (`vol-0a1b2c3d4e5f60003`)

- Evidence: 100 GB gp2 volume. gp3 is about 20% cheaper per GB with a 3,000 IOPS baseline.
- Recommendation: Change the volume type to gp3. The change is online, with no detach or downtime.

**13. Missing cost-allocation tags: jenkins-old** (`i-0a1b2c3d4e5f60003`)

- Evidence: Missing tags: cost-center
- Recommendation: Add owner and cost-center tags so spend can be traced to a team.

**14. Missing cost-allocation tags: web-1** (`i-0a1b2c3d4e5f60004`)

- Evidence: Missing tags: owner
- Recommendation: Add owner and cost-center tags so spend can be traced to a team.

**15. Missing cost-allocation tags: scratch** (`vol-0a1b2c3d4e5f60005`)

- Evidence: Missing tags: owner, cost-center
- Recommendation: Add owner and cost-center tags so spend can be traced to a team.

## Pull requests

| Branch | Title | Saving/mo |
|---|---|---|
| `finops/01-ebs-unattached-e5f60004` | finops: remove old-db-backup (unattached ebs volume) | $75.00 |
| `finops/02-ec2-idle` | finops: idle or oversized ec2 instance (1 resource) | $70.08 |
| `finops/03-ec2-previous-generation` | finops: previous-generation instance type (1 resource) | $21.17 |
| `finops/04-lb-idle-4e5f6001` | finops: remove legacy-alb (idle load balancer) | $16.43 |
| `finops/05-ebs-gp2-to-gp3` | finops: gp2 volume can move to gp3 (2 resources) | $12.00 |
| `finops/06-logs-no-retention` | finops: log group keeps data forever (1 resource) | $5.40 |
| `finops/07-eip-unassociated-e5f60002` | finops: remove old-vpn (elastic ip not attached to anything) | $3.65 |
| `finops/08-s3-lifecycle` | finops: s3 bucket has no lifecycle rule (1 resource) | $3.22 |

## Not managed by Terraform

These have no matching resource in the Terraform state, so they are report-only. Add an `import` block to bring them under code, or fix them by hand.

- Unattached EBS volume: scratch (`vol-0a1b2c3d4e5f60005`)

## Method

Savings use approximate us-east-1 on-demand list prices (see `pricing.py`). They rank findings; they are not a bill. Idle checks use 14 days of CloudWatch data.
