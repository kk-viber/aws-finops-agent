import boto3
import pytest
from moto import mock_aws

from finops_agent.collectors.aws import collect
from finops_agent.collectors.guard import ReadOnlyViolation, install, is_read_operation


def test_operation_names():
    assert is_read_operation("DescribeVolumes")
    assert not is_read_operation("DeleteVolume")
    assert not is_read_operation("ModifyInstanceAttribute")


@mock_aws
def test_guard_blocks_writes():
    session = boto3.Session(region_name="us-east-1")
    install(session)
    ec2 = session.client("ec2")
    ec2.describe_volumes()  # reads pass
    with pytest.raises(ReadOnlyViolation):
        ec2.create_volume(AvailabilityZone="us-east-1a", Size=10)


@mock_aws
def test_live_collector_against_moto(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    plain = boto3.client("ec2", region_name="us-east-1")
    plain.create_volume(AvailabilityZone="us-east-1a", Size=50, VolumeType="gp2")
    plain.allocate_address(Domain="vpc")
    snap, warnings = collect("us-east-1", account_alias="moto")
    assert [v["size_gb"] for v in snap.ebs_volumes] == [50]
    assert snap.ebs_volumes[0]["state"] == "available"
    assert len(snap.elastic_ips) == 1 and snap.elastic_ips[0]["association_id"] is None
