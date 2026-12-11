"""R2 over the S3 API. Maps boto errors to the catalogue and logs every call."""

from collections.abc import Iterator
from typing import TYPE_CHECKING

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import R2_REGION
from quant.lake.settings import Access, LakeSettings
from quant.logs import get_logger
from quant.timing import timed

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

DENIED_CODES = frozenset({"AccessDenied", "403", "Forbidden", "InvalidAccessKeyId", "SignatureDoesNotMatch"})


def make_client(settings: LakeSettings, access: Access) -> "S3Client":
    key_id, secret = settings.credentials(access)
    return boto3.client(
        "s3",
        endpoint_url=settings.endpoint,
        aws_access_key_id=key_id,
        aws_secret_access_key=secret,
        region_name=R2_REGION,
    )


def _to_app_error(err: Exception, operation: str, key: str) -> AppError:
    code = ErrorCode.LAKE_UNAVAILABLE
    if isinstance(err, ClientError) and err.response.get("Error", {}).get("Code") in DENIED_CODES:
        code = ErrorCode.LAKE_ACCESS_DENIED
    get_logger().warning(
        LogEvent.LAKE_REQUEST_FAILED,
        msg=f"R2 {operation} failed for {key or '(bucket)'}",
        **{LogField.CODE: code.value, LogField.KEY: key},
        reason=type(err).__name__,
    )
    return AppError(code)


class R2Storage:
    def __init__(self, client: "S3Client", bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    def put_bytes(self, key: str, data: bytes) -> None:
        try:
            with timed(LogEvent.LAKE_PUT_SUCCEEDED, f"Wrote {key}", **{LogField.KEY: key, LogField.BYTES: len(data)}):
                self._client.put_object(Bucket=self._bucket, Key=key, Body=data)
        except (ClientError, BotoCoreError) as err:
            raise _to_app_error(err, "put", key) from err

    def get_bytes(self, key: str) -> bytes:
        try:
            with timed(LogEvent.LAKE_GET_SUCCEEDED, f"Read {key}", **{LogField.KEY: key}):
                body: bytes = self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        except (ClientError, BotoCoreError) as err:
            raise _to_app_error(err, "get", key) from err
        return body

    def delete(self, key: str) -> None:
        try:
            with timed(LogEvent.LAKE_DELETE_SUCCEEDED, f"Deleted {key}", **{LogField.KEY: key}):
                self._client.delete_object(Bucket=self._bucket, Key=key)
        except (ClientError, BotoCoreError) as err:
            raise _to_app_error(err, "delete", key) from err

    def list_objects(self, prefix: str = "") -> Iterator[tuple[str, int]]:
        """(key, size) for every object under `prefix`, across all pages."""
        try:
            pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
            for page in pages:
                for obj in page.get("Contents", []):
                    yield obj["Key"], obj["Size"]
        except (ClientError, BotoCoreError) as err:
            raise _to_app_error(err, "list", prefix) from err

    def total_size(self, prefix: str = "") -> int:
        with timed(LogEvent.LAKE_LIST_SUCCEEDED, f"Measured {prefix or 'the bucket'}", **{LogField.KEY: prefix}):
            total = sum(size for _, size in self.list_objects(prefix))
        return total
