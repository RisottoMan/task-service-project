import asyncio
import logging
import random
from datetime import datetime, timezone

from app.core.enums import TaskPriority

logger = logging.getLogger(__name__)

# Имитируемая вероятность ошибки для проверки обработки сбоев и retry-логики
SIMULATED_FAILURE_RATE = 0.15


async def process_task(task_id: str, priority: TaskPriority) -> str:
    """Выполнить бизнес-логику задачи."""
    logger.info("Processing task_id=%s priority=%s", task_id, priority)

    # Имитация разного времени выполнения в зависимости от приоритета
    durations = {
        TaskPriority.HIGH: (0.5, 2.0),
        TaskPriority.MEDIUM: (1.0, 4.0),
        TaskPriority.LOW: (2.0, 6.0),
    }
    min_dur, max_dur = durations[priority]
    duration = random.uniform(min_dur, max_dur)

    await asyncio.sleep(duration)

    # Имитируем случайные ошибки
    if random.random() < SIMULATED_FAILURE_RATE:
        raise RuntimeError(
            f"Simulated processing failure for task {task_id} "
            f"after {duration:.2f}s"
        )

    result = (
        f"Task {task_id} processed successfully in {duration:.2f}s "
        f"at {datetime.now(timezone.utc).isoformat()}"
    )
    logger.info("Completed task_id=%s result=%r", task_id, result[:80])
    return result
