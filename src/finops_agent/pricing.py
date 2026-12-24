"""Approximate on-demand list prices used for saving estimates.

These are us-east-1 Linux on-demand list prices, rounded, in USD. They are estimates
for ranking findings, not a bill. Override them with a JSON file (--prices) or replace
this module with a lookup against the AWS Price List API for exact figures.
"""

from __future__ import annotations

import json
from pathlib import Path

HOURS_PER_MONTH = 730

DEFAULT_PRICES: dict[str, dict[str, float]] = {
    # USD per GB-month
    "ebs_gb_month": {"gp2": 0.10, "gp3": 0.08, "io1": 0.125, "io2": 0.125, "st1": 0.045, "sc1": 0.015, "standard": 0.05},
    "snapshot_gb_month": {"standard": 0.05},
    "s3_gb_month": {"standard": 0.023},
    "logs_gb_month": {"standard": 0.03},
    # USD per hour
    "eip_hour": {"idle": 0.005},
    "lb_hour": {"application": 0.0225, "network": 0.0225},
    "nat_hour": {"standard": 0.045},
    "rds_hour": {
        "db.t2.medium": 0.068, "db.t3.medium": 0.068, "db.t2.large": 0.136, "db.t3.large": 0.136,
        "db.m4.large": 0.175, "db.m5.large": 0.171, "db.m4.xlarge": 0.35, "db.m5.xlarge": 0.342,
        "db.r4.large": 0.24, "db.r5.large": 0.25,
    },
    "ec2_hour": {
        "t2.micro": 0.0116, "t2.small": 0.023, "t2.medium": 0.0464, "t2.large": 0.0928, "t2.xlarge": 0.1856,
        "t3.micro": 0.0104, "t3.small": 0.0208, "t3.medium": 0.0416, "t3.large": 0.0832, "t3.xlarge": 0.1664,
        "m4.large": 0.10, "m4.xlarge": 0.20, "m4.2xlarge": 0.40,
        "m5.large": 0.096, "m5.xlarge": 0.192, "m5.2xlarge": 0.384,
        "c4.large": 0.10, "c4.xlarge": 0.199,
        "c5.large": 0.085, "c5.xlarge": 0.17,
        "r4.large": 0.133, "r4.xlarge": 0.266,
        "r5.large": 0.126, "r5.xlarge": 0.252,
    },
}


class PriceBook:
    def __init__(self, prices: dict[str, dict[str, float]] | None = None):
        self.prices = prices or DEFAULT_PRICES

    @classmethod
    def from_file(cls, path: str | Path | None) -> "PriceBook":
        if not path:
            return cls()
        merged = {k: dict(v) for k, v in DEFAULT_PRICES.items()}
        for group, values in json.loads(Path(path).read_text()).items():
            merged.setdefault(group, {}).update(values)
        return cls(merged)

    def ebs_month(self, volume_type: str, size_gb: float) -> float:
        return self.prices["ebs_gb_month"].get(volume_type, 0.10) * size_gb

    def snapshot_month(self, size_gb: float) -> float:
        return self.prices["snapshot_gb_month"]["standard"] * size_gb

    def s3_month(self, size_gb: float) -> float:
        return self.prices["s3_gb_month"]["standard"] * size_gb

    def logs_month(self, size_gb: float) -> float:
        return self.prices["logs_gb_month"]["standard"] * size_gb

    def eip_month(self) -> float:
        return self.prices["eip_hour"]["idle"] * HOURS_PER_MONTH

    def lb_month(self, lb_type: str) -> float:
        return self.prices["lb_hour"].get(lb_type, 0.0225) * HOURS_PER_MONTH

    def nat_month(self) -> float:
        return self.prices["nat_hour"]["standard"] * HOURS_PER_MONTH

    def rds_month(self, instance_class: str, multi_az: bool = False) -> float | None:
        hourly = self.prices["rds_hour"].get(instance_class)
        return None if hourly is None else hourly * HOURS_PER_MONTH * (2 if multi_az else 1)

    def ec2_month(self, instance_type: str) -> float | None:
        hourly = self.prices["ec2_hour"].get(instance_type)
        return None if hourly is None else hourly * HOURS_PER_MONTH
