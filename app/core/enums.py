import enum


class TaskStatus(str, enum.Enum):
    """Состояние статуса задачи."""

    NEW = "NEW"
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"

    @property
    def is_terminal(self) -> bool:
        """Возвращает TRUE, если задача в неизменном состоянии"""
        return self in {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED}

    @property
    def is_cancellable(self) -> bool:
        """Возвращает TRUE, если задачу можно отменить"""
        return self in {TaskStatus.NEW, TaskStatus.PENDING}


class TaskPriority(str, enum.Enum):
    """Уровни приоритета, определяющие маршрутизацию очереди."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"

    @property
    def queue_name(self) -> str:
        from app.core.config import settings

        mapping = {
            TaskPriority.HIGH: settings.TASK_QUEUE_HIGH,
            TaskPriority.MEDIUM: settings.TASK_QUEUE_MEDIUM,
            TaskPriority.LOW: settings.TASK_QUEUE_LOW,
        }
        return mapping[self]

    @property
    def routing_key(self) -> str:
        return f"task.{self.value.lower()}"
