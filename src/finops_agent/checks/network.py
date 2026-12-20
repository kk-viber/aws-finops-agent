"""Network checks: idle Elastic IPs and load balancers."""

from __future__ import annotations

from ..models import Finding, Fix, FixKind, Severity
from ..pricing import PriceBook
from ..snapshot import Snapshot, name_of
from . import check


@check("eip-unassociated")
def unassociated_eips(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for e in snap.elastic_ips:
        if e.get("association_id"):
            continue
        saving = prices.eip_month()
        out.append(Finding(
            check_id="eip-unassociated",
            title="Elastic IP not attached to anything",
            resource_id=e["allocation_id"],
            resource_name=name_of(e, e.get("public_ip", e["allocation_id"])),
            severity=Severity.LOW,
            monthly_saving_usd=round(saving, 2),
            evidence=f"{e.get('public_ip')} has no association. AWS charges for every public IPv4 address.",
            recommendation="Release the address unless something (an allow-list, DNS) depends on it.",
            fix=Fix(FixKind.DELETE, "aws_eip"),
            confidence="high",
            needs_human_review=True,
            tags=e.get("tags") or {},
        ))
    return out


@check("lb-idle")
def idle_load_balancers(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for lb in snap.load_balancers:
        if lb.get("healthy_targets", 1) > 0 and lb.get("request_count_14d", 1) > 0:
            continue
        saving = prices.lb_month(lb.get("type", "application"))
        reason = "no healthy targets" if lb.get("healthy_targets", 1) == 0 else "no requests in 14 days"
        out.append(Finding(
            check_id="lb-idle",
            title="Idle load balancer",
            resource_id=lb["arn"],
            resource_name=lb.get("name", lb["arn"]),
            severity=Severity.MEDIUM,
            monthly_saving_usd=round(saving, 2),
            evidence=f"{lb.get('type', 'application')} load balancer with {reason}.",
            recommendation="Confirm with the owner and delete it, with its listeners and target groups.",
            fix=Fix(FixKind.DELETE, "aws_lb"),
            confidence="medium",
            needs_human_review=True,
            tags=lb.get("tags") or {},
        ))
    return out
