"""Hygiene checks that don't save money directly but make cost visible."""

from __future__ import annotations

from ..models import Finding, Fix, FixKind, Severity
from ..pricing import PriceBook
from ..snapshot import Snapshot, name_of
from . import check

REQUIRED_TAGS = ("owner", "cost-center")


@check("untagged")
def untagged_resources(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    groups = [("aws_instance", snap.ec2_instances, "id"), ("aws_ebs_volume", snap.ebs_volumes, "id")]
    for tf_type, items, key in groups:
        for r in items:
            tags = {k.lower(): v for k, v in (r.get("tags") or {}).items()}
            missing = [t for t in REQUIRED_TAGS if t not in tags]
            if not missing:
                continue
            out.append(Finding(
                check_id="untagged",
                title="Missing cost-allocation tags",
                resource_id=r[key],
                resource_name=name_of(r, r[key]),
                severity=Severity.LOW,
                monthly_saving_usd=0.0,
                evidence=f"Missing tags: {', '.join(missing)}",
                recommendation="Add owner and cost-center tags so spend can be traced to a team.",
                fix=Fix(FixKind.REPORT_ONLY, tf_type),
                confidence="high",
            ))
    return out
