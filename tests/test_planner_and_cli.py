import json

from finops_agent.agent.planner import rank_deterministic, rank_with_claude
from finops_agent.checks import run_all
from finops_agent.cli import main

from conftest import ROOT


def test_deterministic_ranking_puts_big_savings_first(snap, prices):
    ranked = rank_deterministic(run_all(snap, prices))
    assert ranked[0].resource_name in {"reports-db", "old-db-backup", "api-server"}
    assert all(f.priority for f in ranked)


def test_claude_ranking_falls_back_without_credentials(snap, prices, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")  # nothing listens here
    ranked, summary = rank_with_claude(run_all(snap, prices))
    assert summary is None and all(f.priority for f in ranked)


def test_cli_end_to_end(tmp_path):
    rc = main(["audit", "--fixtures", str(ROOT / "fixtures/sample-account.json"),
               "--tf-dir", str(ROOT / "demo-infra"), "--tf-state", str(ROOT / "fixtures/demo-infra.state.json"),
               "--out", str(tmp_path)])
    assert rc == 0
    assert "Estimated saving:** $510.07" in (tmp_path / "report.md").read_text()
    assert len(json.loads((tmp_path / "findings.json").read_text())) == 19
    assert len(list((tmp_path / "prs").iterdir())) == 10
    page = (tmp_path / "dashboard.html").read_text()
    assert "<!DOCTYPE html>" in page and '"slug": "01-ebs-unattached' in page
    assert "</script>" not in page.split('id="data">')[1].split("</script>")[0]


def test_baseline_shows_new_and_fixed(tmp_path):
    rc = main(["audit", "--fixtures", str(ROOT / "fixtures/sample-account.json"),
               "--baseline", str(ROOT / "fixtures/previous-findings.json"), "--out", str(tmp_path)])
    assert rc == 0
    report = (tmp_path / "report.md").read_text()
    assert "**New findings:** 4" in report and "**Fixed since then:** 1" in report
    assert "Fixed: Idle or oversized EC2 instance: old-bastion" in report
    assert '"saved_since_last_run": 60.74' in (tmp_path / "dashboard.html").read_text()


def test_several_regions_in_one_run(tmp_path):
    rc = main(["audit", "--fixtures", str(ROOT / "fixtures/sample-account.json"),
               str(ROOT / "fixtures/sample-account-eu.json"), "--out", str(tmp_path)])
    assert rc == 0
    findings = json.loads((tmp_path / "findings.json").read_text())
    by_region = {}
    for f in findings:
        by_region[f["region"]] = by_region.get(f["region"], 0) + 1
    assert by_region == {"us-east-1": 19, "eu-west-1": 3}
    # Savings Plans come from the account-wide Cost Explorer data, so they appear once.
    assert sum(f["check_id"] == "savings-plans-coverage" for f in findings) == 1
    assert "## By region" in (tmp_path / "report.md").read_text()


def test_browser_entry_takes_several_regions():
    from finops_agent.web import run_files
    files = {"snapshot": [[p, (ROOT / "fixtures" / p).read_text()] for p in ("sample-account.json", "sample-account-eu.json")]}
    page = run_files(files)
    assert "eu-west-1" in page and "us-east-1" in page
