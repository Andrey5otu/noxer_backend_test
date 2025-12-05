import asyncio
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)

from .config import settings
from .models import Base

# Создаём движок SQLAlchemy
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,  # можно включить True для отладки SQL
    future=True,
)

# Фабрика сессий
async_session_maker = async_sessionmaker(
    engine,
    expire_on_commit=False,
    class_=AsyncSession,
)


# Зависимость для FastAPI — даёт сессию на запрос
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        yield session


# Инициализация БД (создание таблиц при старте)
async def init_db() -> None:
    # Важно: create_all выполняем через sync-обёртку
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)