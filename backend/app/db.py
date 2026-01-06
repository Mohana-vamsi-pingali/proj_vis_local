from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .config import get_settings
from .models import Base


def get_engine():
    settings = get_settings()
    return create_async_engine(
        settings.DATABASE_URL,
        echo=False,
        future=True,
    )


engine = get_engine()
AsyncSessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,
    class_=AsyncSession,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields an AsyncSession.

    Example usage:

    @router.get("/documents")
    async def list_documents(db: AsyncSession = Depends(get_db)):
        ...
    """

    async with AsyncSessionLocal() as session:
        yield session


async def init_models() -> None:
    """
    Optional helper to create tables from SQLAlchemy models.

    In production prefer alembic migrations; for local dev you can call:

        from app.db import init_models
        asyncio.run(init_models())
    """

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

