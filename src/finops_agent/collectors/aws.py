"""Live collector: builds a Snapshot from one AWS account and region using only read calls."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from ..snapshot import Snapshot
from .guard import install

log = logging.getLogger(__name__)
LOOKBACK = timedelta(days=14)


def collect(region: str, profile: str | None = None, account_alias: str | None = None) -> tuple[Snapshot, list[str]]:
    import boto3  # optional dependency: pip install aws-finops-agent[aws]

    session = boto3.Session(profile_name=profile, region_name=region)
    install(session)
    now = datetime.now(timezone.utc)
    warnings: list[str] = []

    def safe(label: str, fn, default):
        try:
            return fn()
        except Exception as exc:  # one missing permission should not stop the audit
            warnings.append(f"{label}: {type(exc).__name__}: {exc}")
            return default

    ec2 = session.client("ec2")
    cw = session.client("cloudwatch")

    volumes = safe("ebs volumes", lambda: _volumes(ec2), [])
    instances = safe("ec2 instances", lambda: _instances(ec2, cw, now), [])
    snap = Snapshot(
        account_alias=account_alias or safe("account alias", lambda: _alias(session), None) or "aws-account",
        region=region,
        collected_at=now,
        ec2_instances=instances,
        ebs_volumes=volumes,
        snapshots=safe("snapshots", lambda: _snapshots(ec2), []),
        elastic_ips=safe("elastic ips", lambda: _eips(ec2), []),
        load_balancers=safe("load balancers", lambda: _load_balancers(session.client("elbv2"), cw, now), []),
        s3_buckets=safe("s3 buckets", lambda: _buckets(session.client("s3")), []),
        log_groups=safe("log groups", lambda: _log_groups(session.client("logs")), []),
        nat_gateways=safe("nat gateways", lambda: _nat_gateways(ec2, cw, now), []),
        rds_instances=safe("rds instances", lambda: _rds(session.client("rds"), cw, now), []),
        cost_by_service_30d=safe("cost explorer", lambda: _cost_by_service(session, now), {}),
        commitments=safe("savings plans", lambda: _commitments(session, now), {}),
    )
    for w in warnings:
        log.warning(w)
    return snap, warnings


def _tags(items: list[dict] | None) -> dict[str, str]:
    return {t["Key"]: t["Value"] for t in (items or [])}


def _paginate(client, op: str, key: str, **kwargs) -> list[dict]:
    out: list[dict] = []
    for page in client.get_paginator(op).paginate(**kwargs):
        out.extend(page.get(key, []))
    return out


def _alias(session) -> str | None:
    aliases = session.client("iam").list_account_aliases().get("AccountAliases", [])
    return aliases[0] if aliases else None


def _cpu(cw, instance_id: str, now: datetime) -> tuple[float | None, float | None]:
    resp = cw.get_metric_statistics(
        Namespace="AWS/EC2", MetricName="CPUUtilization",
        Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
        StartTime=now - LOOKBACK, EndTime=now, Period=3600, Statistics=["Average", "Maximum"],
    )
    points = resp.get("Datapoints", [])
    if not points:
        return None, None
    avg = sum(p["Average"] for p in points) / len(points)
    return round(avg, 2), round(max(p["Maximum"] for p in points), 2)


def _instances(ec2, cw, now: datetime) -> list[dict[str, Any]]:
    out = []
    for res in _paginate(ec2, "describe_instances", "Reservations"):
        for i in res["Instances"]:
            state = i["State"]["Name"]
            if state == "terminated":
                continue
            avg, mx = _cpu(cw, i["InstanceId"], now) if state == "running" else (None, None)
            out.append({
                "id": i["InstanceId"],
                "type": i["InstanceType"],
                "state": state,
                "launch_time": i["LaunchTime"].isoformat(),
                "tags": _tags(i.get("Tags")),
                "cpu_avg_14d": avg,
                "cpu_max_14d": mx,
                "volume_ids": [m["Ebs"]["VolumeId"] for m in i.get("BlockDeviceMappings", []) if "Ebs" in m],
            })
    return out


def _volumes(ec2) -> list[dict[str, Any]]:
    return [{
        "id": v["VolumeId"],
        "type": v["VolumeType"],
        "size_gb": v["Size"],
        "state": v["State"],
        "attached_to": [a["InstanceId"] for a in v.get("Attachments", [])],
        "create_time": v["CreateTime"].isoformat(),
        "tags": _tags(v.get("Tags")),
    } for v in _paginate(ec2, "describe_volumes", "Volumes")]


def _snapshots(ec2) -> list[dict[str, Any]]:
    ami_by_snapshot: dict[str, list[str]] = {}
    for img in ec2.describe_images(Owners=["self"]).get("Images", []):
        for m in img.get("BlockDeviceMappings", []):
            sid = m.get("Ebs", {}).get("SnapshotId")
            if sid:
                ami_by_snapshot.setdefault(sid, []).append(img["ImageId"])
    return [{
        "id": s["SnapshotId"],
        "volume_id": s.get("VolumeId"),
        "size_gb": s["VolumeSize"],
        "start_time": s["StartTime"].isoformat(),
        "description": s.get("Description", ""),
        "ami_ids": ami_by_snapshot.get(s["SnapshotId"], []),
    } for s in _paginate(ec2, "describe_snapshots", "Snapshots", OwnerIds=["self"])]


def _eips(ec2) -> list[dict[str, Any]]:
    return [{
        "allocation_id": a.get("AllocationId", a.get("PublicIp")),
        "public_ip": a.get("PublicIp"),
        "association_id": a.get("AssociationId"),
        "tags": _tags(a.get("Tags")),
    } for a in ec2.describe_addresses().get("Addresses", [])]


def _load_balancers(elbv2, cw, now: datetime) -> list[dict[str, Any]]:
    out = []
    for lb in _paginate(elbv2, "describe_load_balancers", "LoadBalancers"):
        healthy = 0
        for tg in elbv2.describe_target_groups(LoadBalancerArn=lb["LoadBalancerArn"]).get("TargetGroups", []):
            health = elbv2.describe_target_health(TargetGroupArn=tg["TargetGroupArn"])
            healthy += sum(1 for t in health.get("TargetHealthDescriptions", [])
                           if t["TargetHealth"]["State"] == "healthy")
        requests = None
        if lb["Type"] == "application":
            dim = lb["LoadBalancerArn"].split(":loadbalancer/")[-1]
            pts = cw.get_metric_statistics(
                Namespace="AWS/ApplicationELB", MetricName="RequestCount",
                Dimensions=[{"Name": "LoadBalancer", "Value": dim}],
                StartTime=now - LOOKBACK, EndTime=now, Period=86400, Statistics=["Sum"],
            ).get("Datapoints", [])
            requests = int(sum(p["Sum"] for p in pts))
        out.append({
            "arn": lb["LoadBalancerArn"],
            "name": lb["LoadBalancerName"],
            "type": lb["Type"],
            "healthy_targets": healthy,
            "request_count_14d": requests if requests is not None else 1,
        })
    return out


def _buckets(s3) -> list[dict[str, Any]]:
    out = []
    for b in s3.list_buckets().get("Buckets", []):
        try:
            s3.get_bucket_lifecycle_configuration(Bucket=b["Name"])
            has = True
        except Exception as exc:
            if "NoSuchLifecycleConfiguration" not in str(exc):
                raise
            has = False
        out.append({"name": b["Name"], "has_lifecycle": has, "size_gb": None, "incomplete_mpu_gb": None})
    return out


def _log_groups(logs) -> list[dict[str, Any]]:
    return [{
        "name": g["logGroupName"],
        "retention_days": g.get("retentionInDays"),
        "stored_gb": round(g.get("storedBytes", 0) / 1024**3, 2),
    } for g in _paginate(logs, "describe_log_groups", "logGroups")]


def _cost_by_service(session, now: datetime) -> dict[str, float]:
    ce = session.client("ce", region_name="us-east-1")
    start = (now - timedelta(days=30)).date().isoformat()
    resp = ce.get_cost_and_usage(
        TimePeriod={"Start": start, "End": now.date().isoformat()},
        Granularity="MONTHLY", Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    totals: dict[str, float] = {}
    for period in resp.get("ResultsByTime", []):
        for g in period.get("Groups", []):
            totals[g["Keys"][0]] = totals.get(g["Keys"][0], 0) + float(g["Metrics"]["UnblendedCost"]["Amount"])
    return {k: round(v, 2) for k, v in sorted(totals.items(), key=lambda kv: -kv[1])}


def _metric_sum(cw, namespace: str, metric: str, dim: str, value: str, now: datetime, stat: str = "Sum") -> float | None:
    points = cw.get_metric_statistics(
        Namespace=namespace, MetricName=metric, Dimensions=[{"Name": dim, "Value": value}],
        StartTime=now - LOOKBACK, EndTime=now, Period=86400, Statistics=[stat],
    ).get("Datapoints", [])
    if not points:
        return None
    return sum(p[stat] for p in points) if stat == "Sum" else max(p[stat] for p in points)


def _nat_gateways(ec2, cw, now: datetime) -> list[dict[str, Any]]:
    out = []
    for n in _paginate(ec2, "describe_nat_gateways", "NatGateways"):
        if n["State"] != "available":
            continue
        out.append({
            "id": n["NatGatewayId"],
            "state": n["State"],
            "tags": _tags(n.get("Tags")),
            "bytes_out_14d": _metric_sum(cw, "AWS/NATGateway", "BytesOutToDestination", "NatGatewayId", n["NatGatewayId"], now),
        })
    return out


def _rds(rds, cw, now: datetime) -> list[dict[str, Any]]:
    out = []
    for db in _paginate(rds, "describe_db_instances", "DBInstances"):
        conns = _metric_sum(cw, "AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier",
                            db["DBInstanceIdentifier"], now, stat="Maximum")
        out.append({
            "identifier": db["DBInstanceIdentifier"],
            "instance_class": db["DBInstanceClass"],
            "engine": db["Engine"],
            "multi_az": db.get("MultiAZ", False),
            "status": db["DBInstanceStatus"],
            "max_connections_14d": None if conns is None else int(conns),
            "tags": _tags(db.get("TagList")),
        })
    return out


def _commitments(session, now: datetime) -> dict[str, Any]:
    """Savings Plans coverage for the last 30 days and AWS's own purchase recommendation (read-only)."""
    ce = session.client("ce", region_name="us-east-1")
    period = {"Start": (now - timedelta(days=30)).date().isoformat(), "End": now.date().isoformat()}
    cov = ce.get_savings_plans_coverage(TimePeriod=period).get("SavingsPlansCoverages", [])
    total = {"covered": 0.0, "on_demand": 0.0}
    for c in cov:
        d = c.get("Coverage", {})
        total["covered"] += float(d.get("SpendCoveredBySavingsPlans", 0) or 0)
        total["on_demand"] += float(d.get("OnDemandCost", 0) or 0)
    spend = total["covered"] + total["on_demand"]
    rec = ce.get_savings_plans_purchase_recommendation(
        SavingsPlansType="COMPUTE_SP", TermInYears="ONE_YEAR", PaymentOption="NO_UPFRONT", LookbackPeriodInDays="THIRTY_DAYS",
    ).get("SavingsPlansPurchaseRecommendation", {})
    summary = rec.get("SavingsPlansPurchaseRecommendationSummary") or {}
    return {
        "coverage_pct": round(100 * total["covered"] / spend, 1) if spend else None,
        "on_demand_compute_30d": round(total["on_demand"], 2),
        "recommendation": {
            "type": "Compute Savings Plan", "term": "1 year", "payment": "no upfront",
            "hourly_commitment": float(summary.get("HourlyCommitmentToPurchase", 0) or 0),
            "estimated_monthly_saving": float(summary.get("EstimatedMonthlySavingsAmount", 0) or 0),
            "estimated_saving_pct": float(summary.get("EstimatedSavingsPercentage", 0) or 0),
        } if summary else None,
    }
