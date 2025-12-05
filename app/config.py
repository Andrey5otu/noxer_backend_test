from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AnyUrl


class Settings(BaseSettings):
    # URL до БД, в docker-compose пробрасываем целиком
    DATABASE_URL: str = (
        "postgresql+asyncpg://test_user:test_password@db:5432/test_db"
    )

    # Интервал обновления данных (в секундах)
    FETCH_INTERVAL_SECONDS: int = 600

    # Эндпоинты внешнего API
    PRODUCTS_ON_MAIN_URL: AnyUrl = (
        "https://noxer-test.noxerai.ru/webapp/api/products/on_main"
    )
    PRODUCTS_FILTER_URL: AnyUrl = (
        "https://noxer-test.noxerai.ru/webapp/api/products/filter?page=1"
    )

    # Лог-файл
    LOG_FILE: str = "logs/app.log"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()