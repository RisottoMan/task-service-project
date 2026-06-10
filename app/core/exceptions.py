from typing import Optional


class TaskServiceException(Exception):
    """Базовое исключение для всех ошибок."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, detail: str, error_code: Optional[str] = None):
        self.detail = detail
        if error_code:
            self.error_code = error_code
        super().__init__(detail)


class TaskNotFoundException(TaskServiceException):
    """Исключение, когда задача не найдена."""

    status_code = 404
    error_code = "TASK_NOT_FOUND"

    def __init__(self, task_id: str):
        super().__init__(detail=f"Task with id '{task_id}' not found")


class TaskAlreadyCancelledException(TaskServiceException):
    """Исключение при попытке отменить уже отмененную задачу."""

    status_code = 409
    error_code = "TASK_ALREADY_CANCELLED"

    def __init__(self, task_id: str):
        super().__init__(detail=f"Task '{task_id}' is already cancelled")


class TaskNotCancellableException(TaskServiceException):
    """Исключение при попытке отменить задачу в неизменном состоянии."""

    status_code = 409
    error_code = "TASK_NOT_CANCELLABLE"

    def __init__(self, task_id: str, current_status: str):
        super().__init__(
            detail=f"Task '{task_id}' cannot be cancelled in status '{current_status}'"
        )


class QueuePublishException(TaskServiceException):
    """Исключение, когда сообщение невозможно поместить в очередь."""

    status_code = 503
    error_code = "QUEUE_PUBLISH_FAILED"

    def __init__(self, detail: str = "Failed to publish task to message queue"):
        super().__init__(detail=detail)


class InvalidPaginationException(TaskServiceException):
    """Исключение при некорректных параметрах пагинации."""

    status_code = 422
    error_code = "INVALID_PAGINATION"
