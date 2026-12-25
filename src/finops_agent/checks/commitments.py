"""Commitment checks: steady compute paid at on-demand prices.

Buying a Savings Plan is a financial commitment, so this is always report-only and needs a
person to decide. The figures are AWS's own recommendation from Cost Explorer.
"""

from __future__ import annotations

from ..models import Finding, Fix, FixKind, Severity
from ..pricing import PriceBook
from ..snapshot import Snapshot
from . import check

LOW_COVERAGE_PCT = 50.0


@check("savings-plans-coverage")
def savings_plans_coverage(snap: Snapshot, prices: PriceBook) -> list[Finding]:
    c = snap.commitments or {}
    rec = c.get("recommendation") or {}
    cov = c.get("coverage_pct")
    saving = rec.get("estimated_monthly_saving") or 0
    if cov is None or cov >= LOW_COVERAGE_PCT or saving <= 0:
        return []
    return [Finding(
        check_id="savings-plans-coverage",
        title="Steady compute paid at on-demand prices",
        resource_id="savings-plans",
        resource_name="Compute Savings Plan",
        severity=Severity.HIGH if saving >= 50 else Severity.MEDIUM,
        monthly_saving_usd=round(saving, 2),
        evidence=f"Only {cov:.0f}% of compute spend is covered by Savings Plans; "
                 f"{c.get('on_demand_compute_30d', 0):,.0f} USD ran at on-demand prices in the last 30 days.",
        recommendation=(f"AWS recommends a {rec.get('type', 'Compute Savings Plan')} at about "
                        f"{rec.get('hourly_commitment', 0):.2f} USD an hour ({rec.get('term', '1 year')}, {rec.get('payment', 'no upfront')}), "
                        f"saving about {rec.get('estimated_saving_pct', 0):.0f}%. Act on the idle and oversized findings first, "
                        "then size the commitment to what is left. This is a financial commitment, so finance decides."),
        fix=Fix(FixKind.REPORT_ONLY, "savings_plan"),
        confidence="medium",
        needs_human_review=True,
    )]
