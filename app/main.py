import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import TaskServiceException
from app.db.session import engine
from app.workers.consumer import TaskConsumer

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление жизненным циклом приложения"""
    logger.info("Starting Task Management Service...")

    # Запуск фонового consumer для обработки задач
    consumer = TaskConsumer()
    app.state.consumer = consumer
    await consumer.start()

    logger.info("Task Management Service started successfully")
    yield

    # Завершение consumer
    logger.info("Shutting down Task Management Service...")
    await consumer.stop()
    await engine.dispose()
    logger.info("Task Management Service stopped")


def create_application() -> FastAPI:
    """"Фабрика для создания и настройки FastAPI приложения."""
    application = FastAPI(
        title=settings.PROJECT_NAME,
        description=settings.PROJECT_DESCRIPTION,
        version=settings.VERSION,
        openapi_url=f"{settings.API_V1_STR}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS middleware
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Регистрация маршрутов
    application.include_router(api_router, prefix=settings.API_V1_STR)

    # Глобальный обработчик исключений
    @application.exception_handler(TaskServiceException)
    async def task_service_exception_handler(request, exc: TaskServiceException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
        )

    @application.get("/health", tags=["Health"])
    async def health_check():
        """Проверка работоспособности сервиса."""
        return {"status": "healthy", "service": settings.PROJECT_NAME}

    return application


app = create_application()