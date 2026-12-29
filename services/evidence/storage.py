"""S3-compatible object storage abstraction (MinIO for local development).

Prepared for future Digital Evidence Vault development.

Important disclaimers:
- Buckets are treated as private-by-default. No public-read ACLs are ever applied.
- MinIO usage alone does NOT constitute WORM compliance or legally immutable
  evidence storage. Immutability policies, legal hold, retention governance, and
  independent integrity verification will be designed in the Evidence phase.
- Never logs or exposes access keys or secret keys.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)


class StorageError(RuntimeError):
    """Sanitized storage error that never includes raw credentials."""


class StorageNotConfiguredError(StorageError):
    """Raised when storage operations are attempted without S3 configuration."""


@dataclass(frozen=True)
class StorageConfig:
    """Typed S3-compatible object storage configuration."""

    endpoint: str
    access_key: str
    secret_key: str
    bucket: str
    region: str = "us-east-1"
    secure: bool = False


@dataclass(frozen=True)
class ObjectMetadata:
    """Normalized metadata returned for a stored object."""

    key: str
    size_bytes: int
    content_type: str | None
    etag: str | None
    last_modified: datetime | None


class S3StorageClient:
    """Minimal, private-by-default S3-compatible client wrapper."""

    def __init__(self, config: StorageConfig, client: Any | None = None) -> None:
        if not config.endpoint.strip() or not config.bucket.strip():
            raise StorageNotConfiguredError("S3 endpoint and bucket must be non-empty.")
        if not config.access_key.strip() or not config.secret_key.strip():
            raise StorageNotConfiguredError("S3 credentials must be non-empty.")

        self._config = config
        self._client: Any = client or boto3.client(
            "s3",
            endpoint_url=config.endpoint,
            aws_access_key_id=config.access_key,
            aws_secret_access_key=config.secret_key,
            region_name=config.region,
            use_ssl=config.secure,
            config=BotoConfig(
                signature_version="s3v4",
                connect_timeout=5,
                read_timeout=15,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )

    @property
    def bucket(self) -> str:
        return self._config.bucket

    def _error_code(self, exc: ClientError) -> str:
        error = exc.response.get("Error", {})
        return str(error.get("Code", "Unknown"))

    def bucket_exists(self) -> bool:
        """Check whether the configured bucket exists and is accessible."""
        try:
            self._client.head_bucket(Bucket=self._config.bucket)
            return True
        except ClientError as exc:
            code = self._error_code(exc)
            if code in {"404", "NoSuchBucket", "NotFound"}:
                return False
            logger.warning("storage_head_bucket=failed error_code=%s", code)
            raise StorageError(f"Bucket check failed (code={code}).") from exc
        except (BotoCoreError, OSError) as exc:
            logger.warning("storage_head_bucket=failed error_type=%s", type(exc).__name__)
            raise StorageError(f"Bucket check failed ({type(exc).__name__}).") from exc

    def ensure_bucket(self) -> bool:
        """Ensure the private bucket exists. Returns True if newly created."""
        if self.bucket_exists():
            return False
        try:
            create_kwargs: dict[str, Any] = {
                "Bucket": self._config.bucket,
                "ACL": "private",
            }
            if self._config.region and self._config.region != "us-east-1":
                create_kwargs["CreateBucketConfiguration"] = {
                    "LocationConstraint": self._config.region
                }
            self._client.create_bucket(**create_kwargs)
            logger.info("storage_bucket_created=ok bucket=%s", self._config.bucket)
            return True
        except (ClientError, BotoCoreError, OSError) as exc:
            logger.warning("storage_create_bucket=failed error_type=%s", type(exc).__name__)
            raise StorageError(f"Bucket creation failed ({type(exc).__name__}).") from exc

    def _validate_key(self, key: str) -> None:
        if not key or key.startswith("/") or "\\" in key or ".." in key.split("/"):
            raise ValueError("Object key must be a safe, non-empty relative path.")

    def upload_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Upload raw bytes to the private bucket under the given object key."""
        self._validate_key(key)
        try:
            self._client.put_object(
                Bucket=self._config.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                ACL="private",
            )
        except (ClientError, BotoCoreError, OSError) as exc:
            logger.warning("storage_upload=failed error_type=%s", type(exc).__name__)
            raise StorageError(f"Object upload failed ({type(exc).__name__}).") from exc

    def download_bytes(self, key: str) -> bytes:
        """Download object bytes from the configured bucket."""
        self._validate_key(key)
        try:
            response = self._client.get_object(Bucket=self._config.bucket, Key=key)
            stream = response["Body"]
            try:
                body = stream.read()
            finally:
                close_fn = getattr(stream, "close", None)
                if callable(close_fn):
                    close_fn()
            if not isinstance(body, bytes):
                raise StorageError("Unexpected non-bytes body returned from storage.")
            return body
        except (ClientError, BotoCoreError, OSError) as exc:
            logger.warning("storage_download=failed error_type=%s", type(exc).__name__)
            raise StorageError(f"Object download failed ({type(exc).__name__}).") from exc

    def object_exists(self, key: str) -> bool:
        """Check whether an object key exists in the configured bucket."""
        try:
            self._client.head_object(Bucket=self._config.bucket, Key=key)
            return True
        except ClientError as exc:
            code = self._error_code(exc)
            if code in {"404", "NoSuchKey", "NotFound"}:
                return False
            logger.warning("storage_head_object=failed error_code=%s", code)
            raise StorageError(f"Object existence check failed (code={code}).") from exc
        except (BotoCoreError, OSError) as exc:
            logger.warning("storage_head_object=failed error_type=%s", type(exc).__name__)
            raise StorageError(f"Object existence check failed ({type(exc).__name__}).") from exc

    def get_metadata(self, key: str) -> ObjectMetadata:
        """Retrieve normalized object metadata via HEAD request."""
        try:
            response = self._client.head_object(Bucket=self._config.bucket, Key=key)
            return ObjectMetadata(
                key=key,
                size_bytes=int(response.get("ContentLength", 0)),
                content_type=response.get("ContentType"),
                etag=str(response["ETag"]).strip('"') if response.get("ETag") else None,
                last_modified=response.get("LastModified"),
            )
        except (ClientError, BotoCoreError, OSError) as exc:
            logger.warning("storage_metadata=failed error_type=%s", type(exc).__name__)
            raise StorageError(f"Object metadata retrieval failed ({type(exc).__name__}).") from exc

    def delete_object(self, key: str) -> None:
        """Delete an object (used for best-effort compensating cleanup on DB failure)."""
        self._validate_key(key)
        try:
            self._client.delete_object(Bucket=self._config.bucket, Key=key)
        except (ClientError, BotoCoreError, OSError) as exc:
            logger.warning("storage_delete=failed error_type=%s", type(exc).__name__)
            raise StorageError(f"Object cleanup failed ({type(exc).__name__}).") from exc

    def verify_connection(self) -> tuple[bool, str]:
        """Verify actual storage endpoint & bucket accessibility."""
        try:
            exists = self.bucket_exists()
            if exists:
                return True, "Object storage bucket verified."
            return False, "Object storage reachable, but configured bucket does not exist."
        except StorageError as exc:
            return False, str(exc)
