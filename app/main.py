import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import settings
from .db import init_db
from .logging_conf import setup_logging
from .api.routes import router as api_router
from .services.fetcher import background_worker


# Используем lifespan вместо старых @app.on_event("startup")
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Настройка логов
    setup_logging()

    # Инициализация БД
    await init_db()

    # Старт фонового воркера
    worker_task = asyncio.create_task(background_worker())

    try:
        yield
    finally:
        # Аккуратно гасим воркер при остановке
        worker_task.cancel()
        with asyncio.SuppressCancelledError:
            await worker_task


app = FastAPI(
    title="Noxer Test Backend",
    lifespan=lifespan,
)

# Подключаем маршруты
app.include_router(api_router, prefix="", tags=["api"])


# Для локального запуска без Docker (опционально)
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=5555,
        reload=True,
    )