import asyncio
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.enums import TaskPriority, TaskStatus
from app.db.base import Base
from app.db.repositories.task_repository import TaskRepository
from app.db.session import get_db
from app.models.task import Task
from app.schemas.task import TaskCreateRequest
from app.workers.publisher import TaskPublisher, get_publisher


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

# SQLite для тестирования
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def task_repository(db_session: AsyncSession) -> TaskRepository:
    return TaskRepository(db_session)


@pytest.fixture
def mock_publisher() -> TaskPublisher:
    publisher = MagicMock(spec=TaskPublisher)
    publisher.publish = AsyncMock(return_value=None)
    return publisher


@pytest.fixture
def create_request_low() -> TaskCreateRequest:
    return TaskCreateRequest(
        title="Low priority task",
        description="A test task with low priority",
        priority=TaskPriority.LOW,
    )


@pytest.fixture
def create_request_high() -> TaskCreateRequest:
    return TaskCreateRequest(
        title="High priority task",
        description="Urgent test task",
        priority=TaskPriority.HIGH,
    )


async def make_task(
    repo: TaskRepository,
    session: AsyncSession,
    priority: TaskPriority = TaskPriority.MEDIUM,
    title: str = "Test Task",
) -> Task:
    req = TaskCreateRequest(title=title, priority=priority)
    task = await repo.create(req)
    await session.commit()
    return task


@pytest_asyncio.fixture
async def async_client(db_session: AsyncSession, mock_publisher: TaskPublisher):
    from app.main import create_application

    application = create_application()

    async def override_get_db():
        yield db_session

    async def override_get_publisher():
        return mock_publisher

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[get_publisher] = override_get_publisher

    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
