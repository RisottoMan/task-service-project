from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    # Метаданные проекта
    PROJECT_NAME: str = "Асинхронный сервис управления задачами"
    PROJECT_DESCRIPTION: str = (
		"Асинхронный сервис управления задачами с приоритетом"
    )
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # Security
    SECRET_KEY: str = "change-key-in-production"

    # Настройки базы данных и миграций
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "db"
    POSTGRES_USER: str = "user"
    POSTGRES_PASSWORD: str = "password"

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def DATABASE_URL_SYNC(self) -> str:
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # RabbitMQ
    RABBITMQ_HOST: str = "localhost"
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = "guest"
    RABBITMQ_PASSWORD: str = "guest"
    RABBITMQ_VHOST: str = "/"

    @property
    def RABBITMQ_URL(self) -> str:
        return (
            f"amqp://{self.RABBITMQ_USER}:{self.RABBITMQ_PASSWORD}"
            f"@{self.RABBITMQ_HOST}:{self.RABBITMQ_PORT}{self.RABBITMQ_VHOST}"
        )

    # Настройки очередей
    TASK_QUEUE_HIGH: str = "tasks.high"
    TASK_QUEUE_MEDIUM: str = "tasks.medium"
    TASK_QUEUE_LOW: str = "tasks.low"
    TASK_EXCHANGE: str = "tasks"
    DEAD_LETTER_QUEUE: str = "tasks.dead_letter"
    DEAD_LETTER_EXCHANGE: str = "tasks.dlx"

    # Настройки воркеров
    MAX_WORKERS: int = 5
    WORKER_PREFETCH_COUNT: int = 1
    TASK_MAX_RETRIES: int = 3
    TASK_RETRY_DELAY: int = 5

    # Пагинация
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    # CORS
    ALLOWED_ORIGINS: List[str] = ["*"]

    # Логи
    LOG_LEVEL: str = "INFO"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
