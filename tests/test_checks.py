from finops_agent.checks import run_all
from finops_agent.models import FixKind


def by_check(findings, check_id):
    return {f.resource_name: f for f in findings if f.check_id == check_id}


def test_sample_account_totals(snap, prices):
    findings = run_all(snap, prices)
    assert len(findings) == 15
    assert round(sum(f.monthly_saving_usd or 0 for f in findings), 2) == 257.95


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
