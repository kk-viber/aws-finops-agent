"""Storage checks: EBS volumes, snapshots, S3, CloudWatch Logs."""

from __future__ import annotations

from ..models import Finding, Fix, FixKind, Severity
from ..pricing import PriceBook
from ..snapshot import Snapshot, name_of
from . import check

SNAPSHOT_MIN_AGE_DAYS = 90
LOG_RETENTION_TARGET_DAYS = 30
ABORT_MPU_DAYS = 7


def _sev(saving: float | None) -> Severity:
    if saving is None:
        return Severity.LOW
    if saving >= 50:
        return Severity.HIGH
    if saving >= 10:
        return Severity.MEDIUM
    return Severity.LOW


@check("ebs-unattached")
def unattached_volumes(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for v in snap.ebs_volumes:
        if v.get("state") != "available":
            continue
        saving = prices.ebs_month(v["type"], v["size_gb"])
        age = snap.age_days(v.get("create_time"))
        out.append(Finding(
            check_id="ebs-unattached",
            title="Unattached EBS volume",
            resource_id=v["id"],
            resource_name=name_of(v, v["id"]),
            severity=_sev(saving),
            monthly_saving_usd=round(saving, 2),
            evidence=f"{v['size_gb']} GB {v['type']} volume in state 'available' (not attached)"
                     + (f", created {age:.0f} days ago" if age is not None else ""),
            recommendation="Take a final snapshot, then delete the volume.",
            fix=Fix(FixKind.DELETE, "aws_ebs_volume"),
            needs_human_review=True,
            tags=v.get("tags") or {},
        ))
    return out


@check("ebs-gp2-to-gp3")
def gp2_volumes(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for v in snap.ebs_volumes:
        if v.get("type") != "gp2" or v.get("state") == "available":
            continue  # unattached gp2 volumes are covered by ebs-unattached
        saving = prices.ebs_month("gp2", v["size_gb"]) - prices.ebs_month("gp3", v["size_gb"])
        out.append(Finding(
            check_id="ebs-gp2-to-gp3",
            title="gp2 volume can move to gp3",
            resource_id=v["id"],
            resource_name=name_of(v, v["id"]),
            severity=_sev(saving),
            monthly_saving_usd=round(saving, 2),
            evidence=f"{v['size_gb']} GB gp2 volume. gp3 is about 20% cheaper per GB with a 3,000 IOPS baseline.",
            recommendation="Change the volume type to gp3. The change is online, with no detach or downtime.",
            fix=Fix(FixKind.MODIFY, "aws_ebs_volume", attribute="type", new_value="gp3"),
            confidence="high" if v["size_gb"] <= 1000 else "medium",
            tags=v.get("tags") or {},
        ))
    return out


@check("ebs-orphan-snapshot")
def orphan_snapshots(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    live_volumes = {v["id"] for v in snap.ebs_volumes}
    out = []
    for s in snap.snapshots:
        age = snap.age_days(s.get("start_time"))
        if s.get("volume_id") in live_volumes or s.get("ami_ids") or age is None or age < SNAPSHOT_MIN_AGE_DAYS:
            continue
        saving = prices.snapshot_month(s["size_gb"])
        out.append(Finding(
            check_id="ebs-orphan-snapshot",
            title="Old snapshot of a deleted volume",
            resource_id=s["id"],
            resource_name=s.get("description") or s["id"],
            severity=_sev(saving),
            monthly_saving_usd=round(saving, 2),
            evidence=f"{age:.0f} days old, source volume {s.get('volume_id')} no longer exists, not used by any AMI.",
            recommendation="Confirm no restore need, then delete. Saving is an upper bound because snapshots are incremental.",
            fix=Fix(FixKind.REPORT_ONLY, "aws_ebs_snapshot"),
            confidence="medium",
            needs_human_review=True,
        ))
    return out


@check("s3-lifecycle")
def s3_without_lifecycle(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for b in snap.s3_buckets:
        if b.get("has_lifecycle"):
            continue
        mpu = float(b.get("incomplete_mpu_gb") or 0)
        saving = prices.s3_month(mpu) if mpu else None
        hcl = (
            f'resource "aws_s3_bucket_lifecycle_configuration" "{_tf_name(b["name"])}" {{\n'
            f"  bucket = \"{b['name']}\"\n\n"
            "  rule {\n"
            '    id     = "abort-incomplete-uploads"\n'
            '    status = "Enabled"\n'
            "    filter {}\n\n"
            "    abort_incomplete_multipart_upload {\n"
            f"      days_after_initiation = {ABORT_MPU_DAYS}\n"
            "    }\n"
            "  }\n"
            "}\n"
        )
        out.append(Finding(
            check_id="s3-lifecycle",
            title="S3 bucket has no lifecycle rule",
            resource_id=b["name"],
            resource_name=b["name"],
            severity=_sev(saving),
            monthly_saving_usd=round(saving, 2) if saving is not None else None,
            evidence=f"{b.get('size_gb', 0)} GB stored, no lifecycle configuration"
                     + (f", {mpu} GB in incomplete multipart uploads" if mpu else ""),
            recommendation=f"Add a rule that aborts incomplete multipart uploads after {ABORT_MPU_DAYS} days. "
                           "Review storage-class transitions separately; they depend on access patterns.",
            fix=Fix(FixKind.ADD, "aws_s3_bucket", extra_hcl=hcl),
            confidence="high",
        ))
    return out


@check("logs-no-retention")
def log_groups_without_retention(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for g in snap.log_groups:
        if g.get("retention_days"):
            continue
        older = g.get("stored_gb_older_than_30d")
        saving = prices.logs_month(older) if older is not None else None
        out.append(Finding(
            check_id="logs-no-retention",
            title="Log group keeps data forever",
            resource_id=g["name"],
            resource_name=g["name"],
            severity=_sev(saving),
            monthly_saving_usd=round(saving, 2) if saving is not None else None,
            evidence=f"Retention is 'never expire', {g.get('stored_gb', 0)} GB stored"
                     + (f", {older} GB older than 30 days" if older is not None else ""),
            recommendation=f"Set retention to {LOG_RETENTION_TARGET_DAYS} days, or export to S3 first if logs must be kept.",
            fix=Fix(FixKind.ADD, "aws_cloudwatch_log_group", attribute="retention_in_days",
                    new_value=LOG_RETENTION_TARGET_DAYS),
            confidence="medium",
        ))
    return out


def _tf_name(s: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in s).strip("_").lower()
