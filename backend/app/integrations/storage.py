"""Stores uploaded files in any S3-compatible service. Browsers upload straight to it."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings
from app.core.errors import AppError

# Only the start of an upload must fall within this time, so slow connections are fine.
UPLOAD_LINK_SECONDS = 15 * 60

logger = logging.getLogger(__name__)


class StorageUnavailable(AppError):
    status, code = 503, "storage_unavailable"
    message = "We can't reach the file storage right now. Please try again in a moment."


@dataclass(frozen=True)
class UploadLink:
    """Send the file to `url` with PUT and exactly these headers."""

    url: str
    headers: dict[str, str]


class Storage(Protocol):
    """Every method raises StorageUnavailable when the service cannot answer."""

    def create_upload_link(self, key: str, size: int, content_type: str) -> UploadLink:
        """Allow one upload of exactly this size and type."""

    def find_size(self, key: str) -> int | None:
        """Return the size in bytes, or None if there is no such file."""

    def read_start(self, key: str, length: int) -> bytes | None:
        """Return the first bytes, or None if there is no such file."""

    def delete(self, key: str) -> None:
        """Also succeeds when there is no such file."""


@contextmanager
def _storage_errors() -> Iterator[None]:
    try:
        yield
    except (BotoCoreError, ClientError) as error:
        # Not the error's own message: it can quote keys and addresses.
        code = error.response["Error"].get("Code") if isinstance(error, ClientError) else None
        logger.error("File storage failed: %s, code %s", type(error).__name__, code)
        raise StorageUnavailable from None


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        self._bucket = settings.s3_bucket
        self._client = _client(settings, settings.s3_endpoint_url)
        # Links are signed for the address the browser uses, which can differ from ours.
        self._link_client = _client(settings, settings.s3_public_url or settings.s3_endpoint_url)

    def create_upload_link(self, key: str, size: int, content_type: str) -> UploadLink:
        with _storage_errors():
            url = self._link_client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ContentLength": size,
                    "ContentType": content_type,
                    # Works only while the key is unused, so a file cannot be swapped after we
                    # have checked it.
                    "IfNoneMatch": "*",
                },
                ExpiresIn=UPLOAD_LINK_SECONDS,
            )
        # The browser adds Content-Length itself.
        return UploadLink(url, {"Content-Type": content_type, "If-None-Match": "*"})

    def find_size(self, key: str) -> int | None:
        with _storage_errors():
            try:
                found = self._client.head_object(Bucket=self._bucket, Key=key)
            except ClientError as error:
                if _is_missing(error):
                    return None
                raise
        return int(found["ContentLength"])

    def read_start(self, key: str, length: int) -> bytes | None:
        with _storage_errors():
            try:
                found = self._client.get_object(
                    Bucket=self._bucket, Key=key, Range=f"bytes=0-{length - 1}"
                )
            except ClientError as error:
                if _is_missing(error):
                    return None
                raise
            return bytes(found["Body"].read())

    def delete(self, key: str) -> None:
        with _storage_errors():
            self._client.delete_object(Bucket=self._bucket, Key=key)


def _is_missing(error: ClientError) -> bool:
    return bool(error.response["ResponseMetadata"]["HTTPStatusCode"] == 404)


def _client(settings: Settings, endpoint_url: str) -> Any:  # boto3 has no type hints
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url or None,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id or None,
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value() or None,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            # Not every S3-compatible service knows the newer checksum headers.
            request_checksum_calculation="when_required",
            connect_timeout=2,
            read_timeout=5,
            # The screen tries again itself, so an answer must come before it stops waiting.
            retries={"total_max_attempts": 1},
        ),
    )


@lru_cache
def get_storage() -> Storage:
    return S3Storage(get_settings())
