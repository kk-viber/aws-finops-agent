"""Compute checks: idle or oversized EC2, previous-generation types, stopped instances."""

from __future__ import annotations

from ..models import Finding, Fix, FixKind, Severity
from ..pricing import PriceBook
from ..snapshot import Snapshot, name_of
from . import check

IDLE_CPU_MAX = 10.0     # percent, 14-day max
IDLE_CPU_AVG = 5.0      # percent, 14-day average
SIZES = ["nano", "micro", "small", "medium", "large", "xlarge", "2xlarge", "4xlarge"]
NEXT_GEN = {"t2": "t3", "m4": "m5", "c4": "c5", "r4": "r5", "m3": "m5", "c3": "c5", "r3": "r5"}


def is_idle(i: dict) -> bool:
    avg, mx = i.get("cpu_avg_14d"), i.get("cpu_max_14d")
    return i.get("state") == "running" and avg is not None and mx is not None and avg < IDLE_CPU_AVG and mx < IDLE_CPU_MAX


def one_size_down(instance_type: str, prices: PriceBook) -> str | None:
    family, size = instance_type.split(".", 1)
    family = NEXT_GEN.get(family, family)
    if size not in SIZES:
        return None
    for smaller in reversed(SIZES[: SIZES.index(size)]):
        candidate = f"{family}.{smaller}"
        if prices.ec2_month(candidate) is not None:
            return candidate
    return None


@check("ec2-idle")
def idle_instances(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for i in snap.ec2_instances:
        if not is_idle(i):
            continue
        target = one_size_down(i["type"], prices)
        now, new = prices.ec2_month(i["type"]), prices.ec2_month(target) if target else None
        saving = (now - new) if (now is not None and new is not None) else None
        out.append(Finding(
            check_id="ec2-idle",
            title="Idle or oversized EC2 instance",
            resource_id=i["id"],
            resource_name=name_of(i, i["id"]),
            severity=Severity.HIGH if (saving or 0) >= 50 else Severity.MEDIUM,
            monthly_saving_usd=round(saving, 2) if saving is not None else None,
            evidence=f"{i['type']}: CPU average {i['cpu_avg_14d']}% and max {i['cpu_max_14d']}% over 14 days",
            recommendation=(f"Downsize to {target}." if target else "Stop or schedule the instance.")
                           + " Check memory use first: CloudWatch has no memory metric without the agent.",
            fix=Fix(FixKind.MODIFY, "aws_instance", attribute="instance_type", new_value=target)
                if target else Fix(FixKind.REPORT_ONLY, "aws_instance"),
            confidence="medium",
            tags=i.get("tags") or {},
        ))
    return out


@check("ec2-previous-generation")
def previous_generation(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for i in snap.ec2_instances:
        family, size = i["type"].split(".", 1)
        if family not in NEXT_GEN or i.get("state") != "running" or is_idle(i):
            continue  # idle instances get a downsize instead
        target = f"{NEXT_GEN[family]}.{size}"
        now, new = prices.ec2_month(i["type"]), prices.ec2_month(target)
        if now is None or new is None:
            continue
        saving = now - new
        out.append(Finding(
            check_id="ec2-previous-generation",
            title="Previous-generation instance type",
            resource_id=i["id"],
            resource_name=name_of(i, i["id"]),
            severity=Severity.MEDIUM if saving >= 10 else Severity.LOW,
            monthly_saving_usd=round(saving, 2),
            evidence=f"{i['type']} is a previous generation; {target} is cheaper and faster.",
            recommendation=f"Move to {target}. This needs a stop and start, so plan a short window.",
            fix=Fix(FixKind.MODIFY, "aws_instance", attribute="instance_type", new_value=target),
            confidence="high",
            tags=i.get("tags") or {},
        ))
    return out


@check("ec2-stopped-with-ebs")
def stopped_with_storage(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    volumes = {v["id"]: v for v in snap.ebs_volumes}
    out = []
    for i in snap.ec2_instances:
        if i.get("state") != "stopped":
            continue
        attached = [volumes[v] for v in i.get("volume_ids", []) if v in volumes]
        cost = sum(prices.ebs_month(v["type"], v["size_gb"]) for v in attached)
        days = snap.age_days(i.get("state_since"))
        if not attached or (days is not None and days < 14):
            continue
        out.append(Finding(
            check_id="ec2-stopped-with-ebs",
            title="Stopped instance still paying for storage",
            resource_id=i["id"],
            resource_name=name_of(i, i["id"]),
            severity=Severity.LOW if cost < 10 else Severity.MEDIUM,
            monthly_saving_usd=round(cost, 2),
            evidence=f"Stopped{f' for {days:.0f} days' if days is not None else ''} with "
                     f"{sum(v['size_gb'] for v in attached)} GB of EBS attached.",
            recommendation="Ask the owner whether it is still needed. If not, snapshot and terminate.",
            fix=Fix(FixKind.REPORT_ONLY, "aws_instance"),
            confidence="medium",
            needs_human_review=True,
            tags=i.get("tags") or {},
        ))
    return out
