from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from google.cloud import storage

from .config import get_settings


@runtime_checkable
class StorageBackend(Protocol):
    """
    Minimal, unit-testable storage interface.

    Implementations must NOT log or inspect raw file contents beyond what is
    strictly necessary for upload, to preserve privacy guarantees.
    """

    def upload_raw_artifact(
        self,
        file_bytes: bytes,
        filename: str,
        user_id: str,
        document_id: str,
        content_type: str | None = None,
    ) -> str:
        """
        Upload a raw artifact and return its GCS URI.
        """


@dataclass
class GCSStorage(StorageBackend):
    """
    Google Cloud Storage implementation using Application Default Credentials.

    Bucket name is read from environment via Settings.GCS_BUCKET. No key files
    are referenced in code; authentication is handled entirely by ADC.
    """

    bucket_name: str

    def __post_init__(self) -> None:
        if not self.bucket_name:
            raise RuntimeError("GCS_BUCKET is not configured")

        # Construct a client using Application Default Credentials.
        # This respects environment / runtime configuration and does not
        # embed any secrets in code.
        self._client = storage.Client()
        self._bucket = self._client.bucket(self.bucket_name)

    def upload_raw_artifact(
        self,
        file_bytes: bytes,
        filename: str,
        user_id: str,
        document_id: str,
        content_type: str | None = None,
    ) -> str:
        # Normalize path segments to simple strings; callers should provide
        # UUIDs as strings. We do not log or otherwise expose file_bytes.
        user_segment = str(user_id)
        document_segment = str(document_id)

        object_path = f"{user_segment}/{document_segment}/{filename}"
        blob = self._bucket.blob(object_path)

        # NOTE: We intentionally avoid logging file contents for privacy.
        blob.upload_from_string(file_bytes, content_type=content_type)

        return f"gs://{self.bucket_name}/{object_path}"


class InMemoryStorageMock(StorageBackend):
    """
    Simple in-memory storage mock for unit tests and local development.

    Stores artifacts in a dictionary keyed by their synthetic GCS URI.
    This is intentionally minimal and does not persist across process restarts.
    """

    def __init__(self, bucket_name: str = "mock-bucket") -> None:
        self.bucket_name = bucket_name
        self._store: dict[str, bytes] = {}

    def upload_raw_artifact(
        self,
        file_bytes: bytes,
        filename: str,
        user_id: str,
        document_id: str,
        content_type: str | None = None,
    ) -> str:
        user_segment = str(user_id)
        document_segment = str(document_id)
        object_path = f"{user_segment}/{document_segment}/{filename}"

        uri = f"gs://{self.bucket_name}/{object_path}"
        # Store bytes in-memory; never log contents.
        self._store[uri] = file_bytes
        return uri

    def get_object(self, uri: str) -> bytes | None:
        """
        Test-only helper to retrieve stored bytes by URI.
        """

        return self._store.get(uri)


def get_default_storage() -> StorageBackend:
    """
    Factory for the default storage backend.

    In production this returns a GCS-backed implementation; tests can
    inject `InMemoryStorageMock` directly without touching configuration.
    """

    settings = get_settings()
    if not settings.GCS_BUCKET:
        raise RuntimeError("GCS_BUCKET must be set to use the default storage backend")

    return GCSStorage(bucket_name=settings.GCS_BUCKET)

