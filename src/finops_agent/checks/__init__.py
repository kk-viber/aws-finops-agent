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
        findings.extend(fn(snapshot, prices))
    return findings
