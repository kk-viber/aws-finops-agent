import shutil

from finops_agent.checks import run_all
from finops_agent.iac.locate import find_blocks, load_state
from finops_agent.iac.patch import set_attribute
from finops_agent.iac.prs import build_drafts

from conftest import ROOT


def drafts_for(snap, prices, tmp_path):
    tf = tmp_path / "demo-infra"
    shutil.copytree(ROOT / "demo-infra", tf)
    findings = run_all(snap, prices)
    return build_drafts(findings, tf, load_state(ROOT / "fixtures" / "demo-infra.state.json")), tf


def test_set_attribute_replaces_and_adds():
    block = 'resource "aws_instance" "x" {\n  ami           = "a"\n  instance_type = "m5.xlarge"\n}'
    assert 'instance_type = "m5.large"' in set_attribute(block, "instance_type", "m5.large")
    added = set_attribute('resource "aws_cloudwatch_log_group" "g" {\n  name = "/x"\n}', "retention_in_days", 30)
    assert added.endswith("  retention_in_days = 30\n}")


def test_finds_all_blocks():
    assert "aws_instance.api_server" in find_blocks(ROOT / "demo-infra")


def test_drafts_and_unmanaged(snap, prices, tmp_path):
    (drafts, unmanaged), tf = drafts_for(snap, prices, tmp_path)
    assert len(drafts) == 10
    assert [d.slug[:2] for d in drafts] == [f"{n:02d}" for n in range(1, 11)]
    # the "scratch" volume was created by hand, so it can't become a PR
    assert any(c.finding.resource_name == "scratch" and c.note.startswith("not managed") for c in unmanaged)


def test_files_on_disk_are_untouched(snap, prices, tmp_path):
    (drafts, _), tf = drafts_for(snap, prices, tmp_path)
    assert all((tf / p.name).read_text() == (ROOT / "demo-infra" / p.name).read_text() for p in tf.glob("*.tf"))


def test_gp2_pr_diff(snap, prices, tmp_path):
    (drafts, _), tf = drafts_for(snap, prices, tmp_path)
    gp3 = next(d for d in drafts if "gp2" in d.slug or "gp3" in d.slug)
    diff = gp3.patch.diff(tmp_path)
    assert diff.count('+  type              = "gp3"') == 2
    assert "needs-human-review" not in gp3.labels


def test_delete_pr_is_labelled(snap, prices, tmp_path):
    (drafts, _), _ = drafts_for(snap, prices, tmp_path)
    delete = next(d for d in drafts if d.slug.startswith("01"))
    assert "needs-human-review" in delete.labels
    assert "old_db_backup" in delete.patch.diff(tmp_path)


def test_rds_class_change_pr(snap, prices, tmp_path):
    (drafts, _), _ = drafts_for(snap, prices, tmp_path)
    rds = next(d for d in drafts if "rds-previous-generation" in d.slug)
    assert '+  instance_class      = "db.m5.large"' in rds.patch.diff(tmp_path)
