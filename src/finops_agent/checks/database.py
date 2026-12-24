"""Database checks: idle RDS instances and previous-generation instance classes."""

from __future__ import annotations

from ..models import Finding, Fix, FixKind, Severity
from ..pricing import PriceBook
from ..snapshot import Snapshot
from . import check

RDS_NEXT_GEN = {"db.t2": "db.t3", "db.m4": "db.m5", "db.r4": "db.r5"}


def _idle(db: dict) -> bool:
    return db.get("status") == "available" and db.get("max_connections_14d") == 0


@check("rds-idle")
def idle_databases(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for db in snap.rds_instances:
        if not _idle(db):
            continue
        cost = prices.rds_month(db["instance_class"], db.get("multi_az", False))
        out.append(Finding(
            check_id="rds-idle",
            title="Database with no connections",
            resource_id=db["identifier"],
            resource_name=db["identifier"],
            severity=Severity.HIGH if (cost or 0) >= 50 else Severity.MEDIUM,
            monthly_saving_usd=round(cost, 2) if cost is not None else None,
            evidence=f"{db['instance_class']} {db.get('engine', '')}{' Multi-AZ' if db.get('multi_az') else ''}: "
                     "no connections at all in 14 days.",
            recommendation="Confirm with the owner, take a final snapshot, then stop or delete it. "
                           "A stopped database restarts by itself after 7 days, so deleting is the lasting fix.",
            fix=Fix(FixKind.REPORT_ONLY, "aws_db_instance"),
            confidence="medium",
            needs_human_review=True,
            tags=db.get("tags") or {},
        ))
    return out


@check("rds-previous-generation")
def previous_generation_databases(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    out = []
    for db in snap.rds_instances:
        family, _, size = db["instance_class"].rpartition(".")
        if family not in RDS_NEXT_GEN or _idle(db):
            continue
        target = f"{RDS_NEXT_GEN[family]}.{size}"
        now = prices.rds_month(db["instance_class"], db.get("multi_az", False))
        new = prices.rds_month(target, db.get("multi_az", False))
        saving = (now - new) if (now is not None and new is not None) else None
        out.append(Finding(
            check_id="rds-previous-generation",
            title="Previous-generation database class",
            resource_id=db["identifier"],
            resource_name=db["identifier"],
            severity=Severity.LOW,
            monthly_saving_usd=round(saving, 2) if saving is not None else None,
            evidence=f"{db['instance_class']} is a previous generation; {target} is faster for about the same price.",
            recommendation=f"Move to {target} in the next maintenance window. The change restarts the database.",
            fix=Fix(FixKind.MODIFY, "aws_db_instance", attribute="instance_class", new_value=target),
            confidence="high",
            tags=db.get("tags") or {},
        ))
    return out
