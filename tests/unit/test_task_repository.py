import pytest
import pytest_asyncio

from app.core.enums import TaskPriority, TaskStatus
from app.db.repositories.task_repository import TaskRepository
from app.schemas.task import TaskCreateRequest, TaskFilterParams
from tests.conftest import make_task


class TestTaskRepositoryCreate:
    @pytest.mark.asyncio
    async def test_create_task_returns_task_with_id(self, task_repository, db_session):
        req = TaskCreateRequest(title="My Task", priority=TaskPriority.HIGH)
        task = await task_repository.create(req)
        await db_session.commit()

        assert task.id is not None
        assert len(task.id) == 36  # UUID format
        assert task.title == "My Task"
        assert task.priority == TaskPriority.HIGH
        assert task.status == TaskStatus.NEW
        assert task.created_at is not None

    @pytest.mark.asyncio
    async def test_create_task_defaults_to_medium_priority(
        self, task_repository, db_session
    ):
        req = TaskCreateRequest(title="Default Priority")
        task = await task_repository.create(req)
        await db_session.commit()
        assert task.priority == TaskPriority.MEDIUM

    @pytest.mark.asyncio
    async def test_create_task_with_null_description(self, task_repository, db_session):
        req = TaskCreateRequest(title="No Desc", description=None)
        task = await task_repository.create(req)
        await db_session.commit()
        assert task.description is None


class TestTaskRepositoryGetById:
    @pytest.mark.asyncio
    async def test_get_existing_task(self, task_repository, db_session):
        task = await make_task(task_repository, db_session)
        found = await task_repository.get_by_id(task.id)
        assert found is not None
        assert found.id == task.id

    @pytest.mark.asyncio
    async def test_get_nonexistent_task_returns_none(self, task_repository):
        result = await task_repository.get_by_id("00000000-0000-0000-0000-000000000000")
        assert result is None


class TestTaskRepositoryStatusTransitions:
    @pytest.mark.asyncio
    async def test_transition_to_pending(self, task_repository, db_session):
        task = await make_task(task_repository, db_session)
        updated = await task_repository.transition_to_pending(task.id)
        await db_session.commit()
        assert updated.status == TaskStatus.PENDING

    @pytest.mark.asyncio
    async def test_transition_to_in_progress_sets_started_at(
        self, task_repository, db_session
    ):
        task = await make_task(task_repository, db_session)
        updated = await task_repository.transition_to_in_progress(task.id)
        await db_session.commit()
        assert updated.status == TaskStatus.IN_PROGRESS
        assert updated.started_at is not None

    @pytest.mark.asyncio
    async def test_transition_to_completed(self, task_repository, db_session):
        task = await make_task(task_repository, db_session)
        updated = await task_repository.transition_to_completed(task.id, "done!")
        await db_session.commit()
        assert updated.status == TaskStatus.COMPLETED
        assert updated.result == "done!"
        assert updated.completed_at is not None

    @pytest.mark.asyncio
    async def test_transition_to_failed(self, task_repository, db_session):
        task = await make_task(task_repository, db_session)
        updated = await task_repository.transition_to_failed(task.id, "boom", 1)
        await db_session.commit()
        assert updated.status == TaskStatus.FAILED
        assert updated.error_message == "boom"
        assert updated.retry_count == 1

    @pytest.mark.asyncio
    async def test_transition_to_cancelled(self, task_repository, db_session):
        task = await make_task(task_repository, db_session)
        updated = await task_repository.transition_to_cancelled(task.id)
        await db_session.commit()
        assert updated.status == TaskStatus.CANCELLED
        assert updated.completed_at is not None


class TestTaskRepositoryList:
    @pytest.mark.asyncio
    async def test_list_returns_all_tasks(self, task_repository, db_session):
        for i in range(3):
            await make_task(task_repository, db_session, title=f"Task {i}")
        filters = TaskFilterParams(page=1, page_size=10)
        tasks, total, _ = await task_repository.list_with_filters(filters)
        assert total == 3
        assert len(tasks) == 3

    @pytest.mark.asyncio
    async def test_list_filters_by_status(self, task_repository, db_session):
        task = await make_task(task_repository, db_session)
        await task_repository.transition_to_completed(task.id, "ok")
        await make_task(task_repository, db_session, title="Pending Task")
        await db_session.commit()

        filters = TaskFilterParams(status=TaskStatus.COMPLETED, page=1, page_size=10)
        tasks, total, _ = await task_repository.list_with_filters(filters)
        assert total == 1
        assert tasks[0].status == TaskStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_list_filters_by_priority(self, task_repository, db_session):
        await make_task(task_repository, db_session, priority=TaskPriority.HIGH)
        await make_task(task_repository, db_session, priority=TaskPriority.LOW)
        await make_task(task_repository, db_session, priority=TaskPriority.LOW)

        filters = TaskFilterParams(
            priority=TaskPriority.LOW, page=1, page_size=10
        )
        tasks, total, _ = await task_repository.list_with_filters(filters)
        assert total == 2

    @pytest.mark.asyncio
    async def test_pagination(self, task_repository, db_session):
        for i in range(5):
            await make_task(task_repository, db_session, title=f"Task {i}")

        filters = TaskFilterParams(page=1, page_size=2)
        tasks, total, total_pages = await task_repository.list_with_filters(filters)
        assert total == 5
        assert len(tasks) == 2
        assert total_pages == 3

    @pytest.mark.asyncio
    async def test_empty_list(self, task_repository):
        filters = TaskFilterParams(page=1, page_size=10)
        tasks, total, total_pages = await task_repository.list_with_filters(filters)
        assert tasks == []
        assert total == 0
        assert total_pages == 1
