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
    assert "Estimated saving:** $421.47" in (tmp_path / "report.md").read_text()
    assert len(json.loads((tmp_path / "findings.json").read_text())) == 18
    assert len(list((tmp_path / "prs").iterdir())) == 10
    page = (tmp_path / "dashboard.html").read_text()
    assert "<!DOCTYPE html>" in page and '"slug": "01-ebs-unattached' in page
    assert "</script>" not in page.split('id="data">')[1].split("</script>")[0]


def test_baseline_shows_new_and_fixed(tmp_path):
    rc = main(["audit", "--fixtures", str(ROOT / "fixtures/sample-account.json"),
               "--baseline", str(ROOT / "fixtures/previous-findings.json"), "--out", str(tmp_path)])
    assert rc == 0
    report = (tmp_path / "report.md").read_text()
    assert "**New findings:** 3" in report and "**Fixed since then:** 1" in report
    assert "Fixed: Idle or oversized EC2 instance: old-bastion" in report
    assert '"saved_since_last_run": 60.74' in (tmp_path / "dashboard.html").read_text()
