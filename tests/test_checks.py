from finops_agent.checks import run_all
from finops_agent.models import FixKind


def by_check(findings, check_id):
    return {f.resource_name: f for f in findings if f.check_id == check_id}


def test_sample_account_totals(snap, prices):
    findings = run_all(snap, prices)
    assert len(findings) == 19
    assert round(sum(f.monthly_saving_usd or 0 for f in findings), 2) == 510.07


def test_unattached_volumes_are_deletes_needing_review(snap, prices):
    found = by_check(run_all(snap, prices), "ebs-unattached")
    assert set(found) == {"old-db-backup", "scratch"}
    assert found["old-db-backup"].monthly_saving_usd == 75.0
    assert all(f.fix.kind == FixKind.DELETE and f.needs_human_review for f in found.values())


def test_gp2_skips_unattached(snap, prices):
    found = by_check(run_all(snap, prices), "ebs-gp2-to-gp3")
    assert set(found) == {"batch-data", "jenkins-home"}
    assert found["batch-data"].fix.new_value == "gp3"


def test_idle_instance_downsizes_one_step(snap, prices):
    found = by_check(run_all(snap, prices), "ec2-idle")
    assert found["api-server"].fix.new_value == "m5.large"
    assert found["api-server"].monthly_saving_usd == 70.08


def test_previous_generation_skips_idle_and_moves_family(snap, prices):
    found = by_check(run_all(snap, prices), "ec2-previous-generation")
    assert set(found) == {"batch-worker"}
    assert found["batch-worker"].fix.new_value == "c5.xlarge"


def test_snapshot_used_by_ami_is_kept(snap, prices):
    found = by_check(run_all(snap, prices), "ebs-orphan-snapshot")
    assert set(found) == {"pre-migration backup"}


def test_only_filter(snap, prices):
    findings = run_all(snap, prices, only={"eip-unassociated"})
    assert [f.resource_name for f in findings] == ["old-vpn"]


def test_clean_account_has_no_findings(prices):
    from finops_agent.snapshot import Snapshot
    assert run_all(Snapshot.from_dict({}), prices) == []


def test_idle_nat_gateway_only_below_threshold(snap, prices):
    found = by_check(run_all(snap, prices), "nat-idle")
    assert set(found) == {"legacy-nat"}
    assert found["legacy-nat"].fix.kind == FixKind.DELETE and found["legacy-nat"].needs_human_review


def test_idle_database_is_report_only(snap, prices):
    found = by_check(run_all(snap, prices), "rds-idle")
    assert set(found) == {"reports-db"}
    assert found["reports-db"].monthly_saving_usd == 124.83
    assert found["reports-db"].fix.kind == FixKind.REPORT_ONLY


def test_old_database_class_moves_to_next_generation(snap, prices):
    found = by_check(run_all(snap, prices), "rds-previous-generation")
    assert found["orders-db"].fix.new_value == "db.m5.large"
    assert found["orders-db"].monthly_saving_usd == 5.84  # Multi-AZ doubles the price difference


def test_savings_plan_is_report_only_and_needs_a_person(snap, prices):
    found = by_check(run_all(snap, prices), "savings-plans-coverage")
    f = found["Compute Savings Plan"]
    assert f.monthly_saving_usd == 88.6 and f.fix.kind == FixKind.REPORT_ONLY and f.needs_human_review


def test_no_savings_plan_finding_when_coverage_is_good(snap, prices):
    snap.commitments = {**snap.commitments, "coverage_pct": 80}
    assert not by_check(run_all(snap, prices), "savings-plans-coverage")
