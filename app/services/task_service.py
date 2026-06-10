import logging

from app.core.exceptions import (
    TaskNotFoundException,
    TaskNotCancellableException,
)
from app.db.repositories.task_repository import TaskRepository
from app.models.task import Task
from app.schemas.task import (
    TaskCreateRequest,
    TaskFilterParams,
    TaskListResponse,
    TaskMessage,
    TaskResponse,
    TaskStatusResponse,
    PaginationMeta,
)
from app.workers.publisher import TaskPublisher

logger = logging.getLogger(__name__)


class TaskService:
    """Менеджер создания, получения, отмены задач и получения их статуса."""

    def __init__(self, repository: TaskRepository, publisher: TaskPublisher) -> None:
        self._repo = repository
        self._publisher = publisher

    async def create_task(self, payload: TaskCreateRequest) -> TaskResponse:
        """Создать задачу, сохранить её как NEW, затем поместить в очередь."""
        task = await self._repo.create(payload)

        # Публикация в очередь с приоритетами
        message = TaskMessage(task_id=task.id, priority=task.priority)
        await self._publisher.publish(message)

        # Помечаем как pending после попадания в очередь
        updated = await self._repo.transition_to_pending(task.id)
        task = updated or task

        logger.info("Task created and queued: id=%s priority=%s", task.id, task.priority)
        return TaskResponse.model_validate(task)

    async def get_task(self, task_id: str) -> TaskResponse:
        """Вернуть полную информацию о задаче."""
        task = await self._repo.get_by_id(task_id)
        if task is None:
            raise TaskNotFoundException(task_id)
        return TaskResponse.model_validate(task)

    async def list_tasks(self, filters: TaskFilterParams) -> TaskListResponse:
        """Вернуть список задач с фильтрацией."""
        tasks, total, total_pages = await self._repo.list_with_filters(filters)
        return TaskListResponse(
            items=[TaskResponse.model_validate(t) for t in tasks],
            pagination=PaginationMeta(
                total=total,
                page=filters.page,
                page_size=filters.page_size,
                total_pages=total_pages,
            ),
        )

    async def cancel_task(self, task_id: str) -> TaskResponse:
        """Отменить задачу, если она находится в состоянии NEW или PENDING."""
        task = await self._repo.get_by_id(task_id)
        if task is None:
            raise TaskNotFoundException(task_id)

        if not task.status.is_cancellable:
            raise TaskNotCancellableException(task_id, task.status.value)

        updated = await self._repo.transition_to_cancelled(task_id)
        logger.info("Task cancelled: id=%s", task_id)
        return TaskResponse.model_validate(updated)

    async def get_task_status(self, task_id: str) -> TaskStatusResponse:
        """Вернуть простую информацию о статусе задачи."""
        task = await self._repo.get_by_id(task_id)
        if task is None:
            raise TaskNotFoundException(task_id)
        return TaskStatusResponse.model_validate(task)