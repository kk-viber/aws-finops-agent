"""Core data types shared by checks, the planner, the report and the IaC patcher."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FixKind(str, Enum):
    """How a finding can be fixed in Terraform."""

    MODIFY = "modify"          # change an attribute in place (gp2 -> gp3, instance_type)
    ADD = "add"                # add an attribute or a new companion resource
    DELETE = "delete"          # remove a resource block: always needs a human
    REPORT_ONLY = "report_only"  # no safe code change; shown in the report


@dataclass
class Fix:
    kind: FixKind
    resource_type: str                 # Terraform type, e.g. "aws_ebs_volume"
    attribute: str | None = None       # attribute to change or add
    new_value: Any = None              # new attribute value
    extra_hcl: str | None = None       # a new block to append (FixKind.ADD with no attribute)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["kind"] = self.kind.value
        return d


@dataclass
class Finding:
    check_id: str
    title: str
    resource_id: str
    resource_name: str
    severity: Severity
    monthly_saving_usd: float | None   # None when it can't be estimated from the data
    evidence: str
    recommendation: str
    fix: Fix
    confidence: str = "high"           # high | medium | low
    needs_human_review: bool = False
    explanation: str | None = None     # filled by the planner
    priority: int | None = None        # 1 = do first; filled by the planner
    tags: dict[str, str] = field(default_factory=dict)
    region: str = ""

    @property
    def id(self) -> str:
        return f"{self.check_id}:{self.resource_id}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["id"] = self.id
        d["severity"] = self.severity.value
        d["fix"] = self.fix.to_dict()
        return d
