import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import TaskPriority, TaskStatus
from app.core.exceptions import TaskServiceException
from app.db.repositories.task_repository import TaskRepository
from app.db.session import get_db
from app.schemas.task import (
    TaskCreateRequest,
    TaskFilterParams,
    TaskListResponse,
    TaskResponse,
    TaskStatusResponse,
)
from app.services.task_service import TaskService
from app.workers.publisher import TaskPublisher, get_publisher

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tasks", tags=["Tasks"])


# Зависимости
def get_task_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    publisher: Annotated[TaskPublisher, Depends(get_publisher)],
) -> TaskService:
    repo = TaskRepository(db)
    return TaskService(repo, publisher)


# Маршруты
@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать новую задачу",
)
async def create_task(
    payload: TaskCreateRequest,
    service: Annotated[TaskService, Depends(get_task_service)],
) -> TaskResponse:
    """Создать новую задачу и поставить её в очередь."""
    return await service.create_task(payload)


@router.get(
    "",
    response_model=TaskListResponse,
    summary="Список задач",
    response_description="Список задач с пагинацией",
)
async def list_tasks(
    service: Annotated[TaskService, Depends(get_task_service)],
    status_filter: Optional[TaskStatus] = Query(None, alias="status"),
    priority: Optional[TaskPriority] = Query(None),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, alias="pageSize"),
) -> TaskListResponse:
    """Вернуть задачу с фильтрацией по статусу и приоритету."""
    filters = TaskFilterParams(
        status=status_filter,
        priority=priority,
        page=page,
        page_size=page_size,
    )
    return await service.list_tasks(filters)


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Получить информацию о задаче",
    responses={404: {"description": "Задача не найдена."}},
)
async def get_task(
    task_id: str,
    service: Annotated[TaskService, Depends(get_task_service)],
) -> TaskResponse:
    """Получить информацию о задаче по id."""
    return await service.get_task(task_id)


@router.delete(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Отменить задачу",
    responses={
        404: {"description": "Задача не найдена."},
        409: {"description": "Задачу нельзя отменить на текущем этапе."},
    },
)
async def cancel_task(
    task_id: str,
    service: Annotated[TaskService, Depends(get_task_service)],
) -> TaskResponse:
    """Отменить задачу. Можно отменить задачи со статусом NEW и PENDING."""
    return await service.cancel_task(task_id)


@router.get(
    "/{task_id}/status",
    response_model=TaskStatusResponse,
    summary="Получить статус задачи",
    responses={404: {"description": "Задача не найдена."}},
)
async def get_task_status(
    task_id: str,
    service: Annotated[TaskService, Depends(get_task_service)],
) -> TaskStatusResponse:
    """Вернуть текущий статус задачи."""
    return await service.get_task_status(task_id)
