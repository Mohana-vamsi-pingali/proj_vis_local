import os
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


class Settings:
    """
    Minimal settings object driven by environment variables.

    This keeps configuration centralized and makes it easy to
    extend later as additional services are added.
    """

    def __init__(self) -> None:
        # Core database URL, expected to include pgvector-enabled Postgres
        # Using psycopg v3 driver for async FastAPI (better Windows support)
        self.DATABASE_URL: str = os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@localhost:5434/project_vision",
        )

        # GCP / GCS configuration (unused in the MVP, but wired for future use)
        self.GCS_BUCKET: str | None = os.getenv("GCS_BUCKET")
        if self.GCS_BUCKET:
            self.GCS_BUCKET = self.GCS_BUCKET.strip()

        self.GCP_PROJECT_ID: str | None = os.getenv("GCP_PROJECT_ID")
        self.GCP_REGION: str | None = os.getenv("GCP_REGION")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Cached accessor so we only read env vars once.
    """

    return Settings()

