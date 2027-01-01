"""Stores uploaded files in any S3-compatible service. Browsers upload straight to it."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

import boto3
from boto3.exceptions import Boto3Error
from boto3.s3.transfer import TransferConfig
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings
from app.core.errors import AppError

# Only the start of an upload must fall within this time, so slow connections are fine.
UPLOAD_LINK_SECONDS = 15 * 60
# Short, because a link works for anybody, also after access was taken away. Whatever has started
# goes on, and the player gets a new link when it needs one.
DOWNLOAD_LINK_SECONDS = 10 * 60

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

    def create_download_link(self, key: str, save_as: str | None = None) -> str:
        """For playing, or for saving under the given name."""

    def find_size(self, key: str) -> int | None:
        """Return the size in bytes, or None if there is no such file."""

    def read_start(self, key: str, length: int) -> bytes | None:
        """Return the first bytes, or None if there is no such file."""

    def delete(self, key: str) -> None:
        """Also succeeds when there is no such file."""

    def download(self, key: str, target: Path) -> None:
        """Slow for large files, so only for the worker. The same goes for `upload`."""

    def upload(self, source: Path, key: str, content_type: str) -> None:
        """Replaces what is stored there."""


# Sent in parts, an interrupted upload would leave parts behind that deleting does not remove.
_IN_ONE_PIECE = TransferConfig(multipart_threshold=5 * 1024**3)


@contextmanager
def _storage_errors() -> Iterator[None]:
    try:
        yield
    except (Boto3Error, BotoCoreError, ClientError) as error:
        # Not the error's own message: it can quote keys and addresses.
        code = error.response["Error"].get("Code") if isinstance(error, ClientError) else None
        logger.error("File storage failed: %s, code %s", type(error).__name__, code)
        raise StorageUnavailable from None


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        self._bucket = settings.s3_bucket
        self._client = _client(settings, settings.s3_endpoint_url)
        # Nobody waits for the worker, so it can be more patient.
        self._worker_client = _client(settings, settings.s3_endpoint_url, timeout=60, attempts=3)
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

    def create_download_link(self, key: str, save_as: str | None = None) -> str:
        parameters = {"Bucket": self._bucket, "Key": key}
        if save_as is not None:
            name = quote(save_as, safe="")
            parameters["ResponseContentDisposition"] = f"attachment; filename*=UTF-8''{name}"
        with _storage_errors():
            return str(
                self._link_client.generate_presigned_url(
                    "get_object", Params=parameters, ExpiresIn=DOWNLOAD_LINK_SECONDS
                )
            )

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

    def download(self, key: str, target: Path) -> None:
        with _storage_errors():
            self._worker_client.download_file(self._bucket, key, str(target))

    def upload(self, source: Path, key: str, content_type: str) -> None:
        with _storage_errors():
            self._worker_client.upload_file(
                str(source),
                self._bucket,
                key,
                ExtraArgs={"ContentType": content_type},
                Config=_IN_ONE_PIECE,
            )


def _is_missing(error: ClientError) -> bool:
    return bool(error.response["ResponseMetadata"]["HTTPStatusCode"] == 404)


def _client(  # boto3 has no type hints
    settings: Settings, endpoint_url: str, timeout: int = 5, attempts: int = 1
) -> Any:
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
            read_timeout=timeout,
            # By default just one: the screen tries again itself, so an answer must come before it
            # stops waiting.
            retries={"total_max_attempts": attempts},
        ),
    )


@lru_cache
def get_storage() -> Storage:
    return S3Storage(get_settings())
