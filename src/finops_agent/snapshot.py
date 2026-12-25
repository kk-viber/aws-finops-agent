"""The account snapshot: a normalized, read-only picture of one account and region.

Collectors (live AWS) and fixtures (sample data) both produce this same shape, so every
check is a pure function of a snapshot and can be tested without AWS.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class Snapshot:
    account_alias: str
    region: str
    collected_at: datetime
    ec2_instances: list[dict[str, Any]] = field(default_factory=list)
    ebs_volumes: list[dict[str, Any]] = field(default_factory=list)
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    elastic_ips: list[dict[str, Any]] = field(default_factory=list)
    load_balancers: list[dict[str, Any]] = field(default_factory=list)
    s3_buckets: list[dict[str, Any]] = field(default_factory=list)
    log_groups: list[dict[str, Any]] = field(default_factory=list)
    nat_gateways: list[dict[str, Any]] = field(default_factory=list)
    rds_instances: list[dict[str, Any]] = field(default_factory=list)
    commitments: dict[str, Any] = field(default_factory=dict)
    cost_by_service_30d: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Snapshot":
        return cls(
            account_alias=data.get("account_alias", "unknown"),
            region=data.get("region", "us-east-1"),
            collected_at=parse_time(data.get("collected_at")) or datetime.now(timezone.utc),
            ec2_instances=data.get("ec2_instances", []),
            ebs_volumes=data.get("ebs_volumes", []),
            snapshots=data.get("snapshots", []),
            elastic_ips=data.get("elastic_ips", []),
            load_balancers=data.get("load_balancers", []),
            s3_buckets=data.get("s3_buckets", []),
            log_groups=data.get("log_groups", []),
            nat_gateways=data.get("nat_gateways", []),
            rds_instances=data.get("rds_instances", []),
            commitments=data.get("commitments", {}),
            cost_by_service_30d=data.get("cost_by_service_30d", {}),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Snapshot":
        return cls.from_dict(json.loads(Path(path).read_text()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_alias": self.account_alias,
            "region": self.region,
            "collected_at": self.collected_at.isoformat(),
            "ec2_instances": self.ec2_instances,
            "ebs_volumes": self.ebs_volumes,
            "snapshots": self.snapshots,
            "elastic_ips": self.elastic_ips,
            "load_balancers": self.load_balancers,
            "s3_buckets": self.s3_buckets,
            "log_groups": self.log_groups,
            "nat_gateways": self.nat_gateways,
            "rds_instances": self.rds_instances,
            "commitments": self.commitments,
            "cost_by_service_30d": self.cost_by_service_30d,
        }

    def age_days(self, when: str | datetime | None) -> float | None:
        t = parse_time(when)
        if t is None:
            return None
        return (self.collected_at - t).total_seconds() / 86400


def parse_time(value: str | datetime | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def name_of(resource: dict[str, Any], fallback: str) -> str:
    return (resource.get("tags") or {}).get("Name") or fallback
