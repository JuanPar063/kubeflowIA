"""
database.py
-----------
Configuración de la conexión a PostgreSQL con SQLAlchemy (async).

Variable de entorno requerida:
  DATABASE_URL → postgresql+asyncpg://user:pass@host/dbname
"""

import os

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

# Convertir URL de sync a async si el usuario usa el formato clásico
_raw_url = os.environ.get("DATABASE_URL", "postgresql://user:pass@localhost/mlplatform")
DATABASE_URL = _raw_url.replace("postgresql://", "postgresql+asyncpg://", 1)

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    """Dependency de FastAPI para obtener una sesión de base de datos."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Crea todas las tablas si no existen (solo para desarrollo/MVP)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
