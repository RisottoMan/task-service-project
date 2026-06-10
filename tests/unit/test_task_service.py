from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.enums import TaskPriority, TaskStatus
from app.core.exceptions import TaskNotFoundException, TaskNotCancellableException
from app.db.repositories.task_repository import TaskRepository
from app.models.task import Task
from app.schemas.task import TaskCreateRequest
from app.services.task_service import TaskService
from app.workers.publisher import TaskPublisher


def _make_mock_task(
    task_id: str = "test-uuid-1234",
    title: str = "Test Task",
    priority: TaskPriority = TaskPriority.MEDIUM,
    status: TaskStatus = TaskStatus.NEW,
) -> MagicMock:
    task = MagicMock(spec=Task)
    task.id = task_id
    task.title = title
    task.priority = priority
    task.status = status
    task.description = None
    task.created_at = datetime.now(timezone.utc)
    task.started_at = None
    task.completed_at = None
    task.result = None
    task.error_message = None
    task.retry_count = 0
    return task


@pytest.fixture
def mock_repo() -> TaskRepository:
    return MagicMock(spec=TaskRepository)


@pytest.fixture
def mock_pub() -> TaskPublisher:
    pub = MagicMock(spec=TaskPublisher)
    pub.publish = AsyncMock()
    return pub


@pytest.fixture
def service(mock_repo, mock_pub) -> TaskService:
    return TaskService(mock_repo, mock_pub)


class TestTaskServiceCreate:
    @pytest.mark.asyncio
    async def test_create_publishes_and_returns_pending(self, service, mock_repo, mock_pub):
        task = _make_mock_task(status=TaskStatus.NEW)
        pending_task = _make_mock_task(status=TaskStatus.PENDING)

        mock_repo.create = AsyncMock(return_value=task)
        mock_repo.transition_to_pending = AsyncMock(return_value=pending_task)

        req = TaskCreateRequest(title="Test", priority=TaskPriority.HIGH)
        result = await service.create_task(req)

        mock_pub.publish.assert_awaited_once()
        mock_repo.transition_to_pending.assert_awaited_once_with(task.id)
        assert result.status == TaskStatus.PENDING

    @pytest.mark.asyncio
    async def test_create_with_low_priority_routes_correctly(self, service, mock_repo, mock_pub):
        task = _make_mock_task(priority=TaskPriority.LOW)
        mock_repo.create = AsyncMock(return_value=task)
        mock_repo.transition_to_pending = AsyncMock(return_value=task)

        req = TaskCreateRequest(title="Low", priority=TaskPriority.LOW)
        await service.create_task(req)

        call_args = mock_pub.publish.call_args
        published_msg = call_args[0][0]
        assert published_msg.priority == TaskPriority.LOW


class TestTaskServiceGet:
    @pytest.mark.asyncio
    async def test_get_existing_task(self, service, mock_repo):
        task = _make_mock_task()
        mock_repo.get_by_id = AsyncMock(return_value=task)
        result = await service.get_task(task.id)
        assert result.id == task.id

    @pytest.mark.asyncio
    async def test_get_nonexistent_raises_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)
        with pytest.raises(TaskNotFoundException):
            await service.get_task("missing-id")


class TestTaskServiceCancel:
    @pytest.mark.asyncio
    async def test_cancel_new_task_succeeds(self, service, mock_repo):
        task = _make_mock_task(status=TaskStatus.NEW)
        task.status = TaskStatus.NEW
        cancelled = _make_mock_task(status=TaskStatus.CANCELLED)
        cancelled.status = TaskStatus.CANCELLED

        mock_repo.get_by_id = AsyncMock(return_value=task)
        mock_repo.transition_to_cancelled = AsyncMock(return_value=cancelled)

        result = await service.cancel_task(task.id)
        assert result.status == TaskStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_cancel_pending_task_succeeds(self, service, mock_repo):
        task = _make_mock_task(status=TaskStatus.PENDING)
        task.status = TaskStatus.PENDING
        cancelled = _make_mock_task(status=TaskStatus.CANCELLED)
        cancelled.status = TaskStatus.CANCELLED

        mock_repo.get_by_id = AsyncMock(return_value=task)
        mock_repo.transition_to_cancelled = AsyncMock(return_value=cancelled)

        result = await service.cancel_task(task.id)
        assert result.status == TaskStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_cancel_in_progress_raises(self, service, mock_repo):
        task = _make_mock_task(status=TaskStatus.IN_PROGRESS)
        task.status = TaskStatus.IN_PROGRESS

        mock_repo.get_by_id = AsyncMock(return_value=task)

        with pytest.raises(TaskNotCancellableException):
            await service.cancel_task(task.id)

    @pytest.mark.asyncio
    async def test_cancel_completed_raises(self, service, mock_repo):
        task = _make_mock_task(status=TaskStatus.COMPLETED)
        task.status = TaskStatus.COMPLETED

        mock_repo.get_by_id = AsyncMock(return_value=task)

        with pytest.raises(TaskNotCancellableException):
            await service.cancel_task(task.id)

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_raises_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)
        with pytest.raises(TaskNotFoundException):
            await service.cancel_task("ghost-id")


class TestTaskServiceGetStatus:
    @pytest.mark.asyncio
    async def test_get_status_returns_lightweight_response(self, service, mock_repo):
        task = _make_mock_task(status=TaskStatus.IN_PROGRESS)
        task.status = TaskStatus.IN_PROGRESS
        mock_repo.get_by_id = AsyncMock(return_value=task)

        result = await service.get_task_status(task.id)
        assert result.status == TaskStatus.IN_PROGRESS
        assert result.id == task.id

    @pytest.mark.asyncio
    async def test_get_status_nonexistent_raises(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)
        with pytest.raises(TaskNotFoundException):
            await service.get_task_status("no-such-id")
