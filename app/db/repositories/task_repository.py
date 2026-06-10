import logging
import math
from datetime import datetime, timezone
from typing import Optional, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import TaskPriority, TaskStatus
from app.models.task import Task
from app.schemas.task import TaskCreateRequest, TaskFilterParams

logger = logging.getLogger(__name__)


class TaskRepository:
    """Инкапсулирует все операции с хранением Task."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, payload: TaskCreateRequest) -> Task:
        """Сохранить новую задачу и вернуть её."""
        task = Task(
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
            status=TaskStatus.NEW,
        )
        self._session.add(task)
        await self._session.flush()
        await self._session.refresh(task)
        logger.info("Created task id=%s priority=%s", task.id, task.priority)
        return task

    async def get_by_id(self, task_id: str) -> Optional[Task]:
        """Вернуть задачу по первичному ключу или None, если не найдена."""
        result = await self._session.execute(
            select(Task).where(Task.id == task_id)
        )
        return result.scalar_one_or_none()

    async def list_with_filters(
        self, filters: TaskFilterParams
    ) -> Tuple[list[Task], int, int]:
        """
        Вернуть (tasks, total_count, total_pages) с учётом фильтров и пагинации.
        """
        base_query = select(Task)
        count_query = select(func.count(Task.id))

        if filters.status is not None:
            base_query = base_query.where(Task.status == filters.status)
            count_query = count_query.where(Task.status == filters.status)

        if filters.priority is not None:
            base_query = base_query.where(Task.priority == filters.priority)
            count_query = count_query.where(Task.priority == filters.priority)

        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        total_pages = max(1, math.ceil(total / filters.page_size))
        offset = (filters.page - 1) * filters.page_size

        tasks_result = await self._session.execute(
            base_query
            .order_by(Task.created_at.desc())
            .offset(offset)
            .limit(filters.page_size)
        )
        tasks = list(tasks_result.scalars().all())
        return tasks, total, total_pages

    async def update_status(
        self,
        task_id: str,
        status: TaskStatus,
        *,
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
        result: Optional[str] = None,
        error_message: Optional[str] = None,
        retry_count: Optional[int] = None,
    ) -> Optional[Task]:
        """Обновить статус задачи и связанные поля."""
        values: dict = {"status": status}
        if started_at is not None:
            values["started_at"] = started_at
        if completed_at is not None:
            values["completed_at"] = completed_at
        if result is not None:
            values["result"] = result
        if error_message is not None:
            values["error_message"] = error_message
        if retry_count is not None:
            values["retry_count"] = retry_count

        await self._session.execute(
            update(Task).where(Task.id == task_id).values(**values)
        )
        return await self.get_by_id(task_id)

    async def transition_to_pending(self, task_id: str) -> Optional[Task]:
        """Перевести задачу из NEW в PENDING."""
        return await self.update_status(task_id, TaskStatus.PENDING)

    async def transition_to_in_progress(self, task_id: str) -> Optional[Task]:
        """Перевести задачу из PENDING в IN_PROGRESS."""
        return await self.update_status(
            task_id,
            TaskStatus.IN_PROGRESS,
            started_at=datetime.now(timezone.utc),
        )

    async def transition_to_completed(
        self, task_id: str, result: str
    ) -> Optional[Task]:
        """Перевести задачу в COMPLETED."""
        return await self.update_status(
            task_id,
            TaskStatus.COMPLETED,
            completed_at=datetime.now(timezone.utc),
            result=result,
        )

    async def transition_to_failed(
        self, task_id: str, error_message: str, retry_count: int
    ) -> Optional[Task]:
        """Перевести задачу в FAILED с информацией об ошибке."""
        return await self.update_status(
            task_id,
            TaskStatus.FAILED,
            completed_at=datetime.now(timezone.utc),
            error_message=error_message,
            retry_count=retry_count,
        )

    async def transition_to_cancelled(self, task_id: str) -> Optional[Task]:
        """Перевести задачу в CANCELLED."""
        return await self.update_status(
            task_id,
            TaskStatus.CANCELLED,
            completed_at=datetime.now(timezone.utc),
        )
