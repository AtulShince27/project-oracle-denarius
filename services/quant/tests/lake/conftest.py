from collections.abc import Iterator
from contextlib import nullcontext

import boto3
import pytest
from moto import mock_aws

from quant.lake import cli
from quant.lake.nse import backfill
from quant.lake.storage import R2Storage
from tests.lake.nse.index_site import IndexSite

BUCKET = "lake-test"


@pytest.fixture
def storage() -> Iterator[R2Storage]:
    """An R2Storage over moto's in-memory S3: no network, no real keys."""
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        yield R2Storage(client, BUCKET)


@pytest.fixture(autouse=True)
def index_site(monkeypatch: pytest.MonkeyPatch) -> IndexSite:
    """Every command a test runs asks this made-up index service, never the real one."""
    site = IndexSite()
    monkeypatch.setattr(cli, "build_index_fetch", lambda: nullcontext(site))
    return site


@pytest.fixture(autouse=True)
def no_index_members(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shipped member list names real companies these made-up lakes do not have."""
    monkeypatch.setattr(backfill, "update_members", lambda *args, **kwargs: None)
