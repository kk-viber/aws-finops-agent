from pathlib import Path

import pytest

from finops_agent.pricing import PriceBook
from finops_agent.snapshot import Snapshot

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def snap() -> Snapshot:
    return Snapshot.load(ROOT / "fixtures" / "sample-account.json")


@pytest.fixture
def prices() -> PriceBook:
    return PriceBook()
