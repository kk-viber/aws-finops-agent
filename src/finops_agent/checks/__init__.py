"""Cost checks. Each check is a pure function: Snapshot -> list[Finding]."""

from __future__ import annotations

from typing import Callable

from ..models import Finding
from ..pricing import PriceBook
from ..snapshot import Snapshot

CheckFn = Callable[[Snapshot, PriceBook], list[Finding]]
REGISTRY: dict[str, CheckFn] = {}


def check(check_id: str) -> Callable[[CheckFn], CheckFn]:
    def register(fn: CheckFn) -> CheckFn:
        REGISTRY[check_id] = fn
        return fn

    return register


def run_all(snapshot: Snapshot, prices: PriceBook, only: set[str] | None = None) -> list[Finding]:
    # Import modules so their @check decorators register.
    from . import commitments, compute, database, network, storage, hygiene  # noqa: F401

    findings: list[Finding] = []
    for check_id, fn in REGISTRY.items():
        if only and check_id not in only:
            continue
        for f in fn(snapshot, prices):
            f.region = f.region or snapshot.region
            findings.append(f)
    return findings


def run_regions(snapshots: list[Snapshot], prices: PriceBook, only: set[str] | None = None) -> list[Finding]:
    """Run every check on each region's snapshot. Account-wide checks (Savings Plans) run once."""
    findings: list[Finding] = []
    for n, snap in enumerate(snapshots):
        if n:  # commitments come from Cost Explorer and cover the whole account
            snap = Snapshot(**{**snap.__dict__, "commitments": {}})
        findings.extend(run_all(snap, prices, only))
    return findings
