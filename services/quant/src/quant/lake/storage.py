"""R2 over the S3 API. Maps boto errors to the catalogue and logs every call."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from quant.constants.errors import ErrorCode
from quant.constants.log_events import LogEvent, LogField
from quant.errors import AppError
from quant.lake.constants import R2_REGION
from quant.lake.settings import Access, LakeSettings
from quant.timing import timed

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_s3.type_defs import GetObjectRequestTypeDef, ObjectTypeDef

DENIED_CODES = frozenset({"AccessDenied", "403", "Forbidden", "InvalidAccessKeyId", "SignatureDoesNotMatch"})
NOT_FOUND_CODES = frozenset({"NoSuchKey", "404", "NotFound"})
# A missing bucket is a settings problem (wrong R2_BUCKET), never "this file is not there yet".
MISCONFIGURED_CODES = frozenset({"NoSuchBucket"})
CONFLICT_CODES = frozenset({"PreconditionFailed", "412", "ConditionalRequestConflict"})
CREATE_ONLY = "*"  # If-None-Match value: write only if the key does not exist yet


@dataclass(frozen=True)
class LakeFile:
    key: str
    version: str  # R2's ETag: it changes when the bytes do
    size: int
    written: datetime


def make_client(settings: LakeSettings, access: Access, config: Config | None = None) -> "S3Client":
    key_id, secret = settings.credentials(access)
    try:
        return boto3.client(
            "s3",
            endpoint_url=settings.endpoint,
            aws_access_key_id=key_id,
            aws_secret_access_key=secret,
            region_name=R2_REGION,
            config=config,
        )
    except ValueError as err:  # boto refuses the address itself: a space or a stray character in the id
        raise AppError(ErrorCode.LAKE_NOT_CONFIGURED, "R2_ACCOUNT_ID does not make a valid R2 address.") from err


def _code_for(r2_code: str) -> ErrorCode:
    if r2_code in MISCONFIGURED_CODES:
        return ErrorCode.LAKE_NOT_CONFIGURED
    if r2_code in DENIED_CODES:
        return ErrorCode.LAKE_ACCESS_DENIED
    if r2_code in NOT_FOUND_CODES:
        return ErrorCode.LAKE_NOT_FOUND
    if r2_code in CONFLICT_CODES:
        return ErrorCode.LAKE_CONFLICT
    return ErrorCode.LAKE_UNAVAILABLE


def _to_app_error(err: Exception, operation: str, key: str) -> AppError:
    """Map a boto error to the catalogue, keeping R2's own code in the detail.

    Not logged here: the caller that handles the error logs it once (rule 4).
    """
    r2_code = err.response.get("Error", {}).get("Code", "") if isinstance(err, ClientError) else type(err).__name__
    code = _code_for(r2_code)
    spec_detail = AppError(code).detail
    return AppError(code, f"{spec_detail} (R2 said {r2_code} on {operation} of '{key or '(bucket)'}')")


class R2Storage:
    def __init__(self, client: "S3Client", bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    def put_bytes(self, key: str, data: bytes, *, overwrite: bool = True) -> None:
        """Write `key`. With overwrite=False the write fails with LAKE_CONFLICT if `key` exists."""
        try:
            with timed(LogEvent.LAKE_PUT_SUCCEEDED, f"Write {key}", **{LogField.KEY: key, LogField.BYTES: len(data)}):
                if overwrite:
                    self._client.put_object(Bucket=self._bucket, Key=key, Body=data)
                else:
                    self._client.put_object(Bucket=self._bucket, Key=key, Body=data, IfNoneMatch=CREATE_ONLY)
        except (ClientError, BotoCoreError) as err:
            raise _to_app_error(err, "put", key) from err

    def get_bytes(self, key: str, *, version: str | None = None) -> bytes:
        """Read `key`. With a `version` from `list_files`, LAKE_CONFLICT if it was replaced since."""
        request: GetObjectRequestTypeDef = {"Bucket": self._bucket, "Key": key}
        if version:
            request["IfMatch"] = version
        try:
            with timed(LogEvent.LAKE_GET_SUCCEEDED, f"Read {key}", **{LogField.KEY: key}):
                body: bytes = self._client.get_object(**request)["Body"].read()
        except (ClientError, BotoCoreError) as err:
            failure = _to_app_error(err, "get", key)
            if version and failure.code is ErrorCode.LAKE_CONFLICT:
                detail = f"'{key}' was replaced since it was listed; list it again to read the new version."
                raise AppError(ErrorCode.LAKE_CONFLICT, detail) from err
            raise failure from err
        return body

    def delete(self, key: str) -> None:
        try:
            with timed(LogEvent.LAKE_DELETE_SUCCEEDED, f"Delete {key}", **{LogField.KEY: key}):
                self._client.delete_object(Bucket=self._bucket, Key=key)
        except (ClientError, BotoCoreError) as err:
            raise _to_app_error(err, "delete", key) from err

    def list_objects(self, prefix: str = "") -> Iterator[tuple[str, int]]:
        """(key, size) for every object under `prefix`, across all pages."""
        return ((obj["Key"], obj["Size"]) for obj in self._objects(prefix))

    def list_files(self, prefix: str = "") -> Iterator[LakeFile]:
        """Every object under `prefix`, with its version and when it was written."""
        return (LakeFile(o["Key"], o["ETag"], o["Size"], o["LastModified"]) for o in self._objects(prefix))

    def _objects(self, prefix: str) -> Iterator["ObjectTypeDef"]:
        try:
            pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
            for page in pages:
                yield from page.get("Contents", [])
        except (ClientError, BotoCoreError) as err:
            raise _to_app_error(err, "list", prefix) from err

    def total_size(self, prefix: str = "") -> int:
        """Bytes of completed objects under `prefix`.

        Incomplete multipart uploads are not counted. R2 aborts them by default and
        our tmp/ lifecycle rule aborts them after 1 day, so they cannot accumulate.
        """
        with timed(LogEvent.LAKE_LIST_SUCCEEDED, f"Measure {prefix or 'the bucket'}", **{LogField.KEY: prefix}):
            total = sum(size for _, size in self.list_objects(prefix))
        return total
