from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import TaskPriority, TaskStatus


# Схемы запросов
class TaskCreateRequest(BaseModel):
    """Необходимые данные для создания новой задачи."""

    title: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Заголовк задачи",
        examples=["Example"],
    )
    description: Optional[str] = Field(
        None,
        max_length=5000,
        description="Описание задачи",
        examples=["Example"],
    )
    priority: TaskPriority = Field(
        TaskPriority.MEDIUM,
        description="Приоритет, влияющий на очередь задачи.",
    )

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Заголовок не должен быть пустым.")
        return v.strip()


# Схемы ответов
class TaskResponse(BaseModel):
    """Возвращает полную информацию о задачи."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: Optional[str]
    priority: TaskPriority
    status: TaskStatus
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    result: Optional[str]
    error_message: Optional[str]
    retry_count: int


class TaskStatusResponse(BaseModel):
    """Возвращает информацию статуса задачи."""

    id: str
    status: TaskStatus
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    model_config = ConfigDict(from_attributes=True)


# Схемы пагинации
class PaginationMeta(BaseModel):
    """Метаданные пагинации."""

    total: int
    page: int
    page_size: int
    total_pages: int


class TaskListResponse(BaseModel):
    """Список задач с пагинацией."""

    items: List[TaskResponse]
    pagination: PaginationMeta


# Схемы фильтров
class TaskFilterParams(BaseModel):
    """Параметры запроса для фильтрации и пагинации вывода списка задач."""

    status: Optional[TaskStatus] = Field(None, description="Фильтр по статусу задач")
    priority: Optional[TaskPriority] = Field(None, description="Фильтр по приоритету")
    page: int = Field(1, ge=1, description="Страница")
    page_size: int = Field(20, ge=1, le=100, description="Количество элементов на странице")


# Схемы очередей
class TaskMessage(BaseModel):
    """Сообщение из RabbitMQ."""

    task_id: str
    priority: TaskPriority
    retry_count: int = 0
