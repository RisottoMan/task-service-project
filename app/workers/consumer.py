import asyncio
import json
import logging
from typing import List, Optional

import aio_pika
from aio_pika import ExchangeType
from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection

from app.core.config import settings
from app.core.enums import TaskPriority, TaskStatus
from app.db.repositories.task_repository import TaskRepository
from app.db.session import AsyncSessionLocal
from app.schemas.task import TaskMessage
from app.workers.processor import process_task

logger = logging.getLogger(__name__)


class TaskConsumer:
    """Слушает очереди задач RabbitMQ и обрабатывает сообщения параллельно."""

    def __init__(self) -> None:
        self._connection: Optional[AbstractRobustConnection] = None
        self._consumers: List[asyncio.Task] = []
        # Ограничение общего числа одновременно выполняемых задач
        self._semaphore = asyncio.Semaphore(settings.MAX_WORKERS)
        self._running = False

    async def start(self) -> None:
        """Подключиться и начать обработку всех очередей по приоритетам."""
        self._running = True
        self._connection = await aio_pika.connect_robust(
            settings.RABBITMQ_URL,
            reconnect_interval=5,
        )
        logger.info("Consumer connected to RabbitMQ")

        for priority in TaskPriority:
            task = asyncio.create_task(
                self._consume_queue(priority),
                name=f"consumer-{priority.value.lower()}",
            )
            self._consumers.append(task)

        logger.info("Started %d queue consumers", len(self._consumers))

    async def stop(self) -> None:
        """Корректно остановить все consumer и закрыть соединение."""
        self._running = False
        for task in self._consumers:
            task.cancel()
        if self._consumers:
            await asyncio.gather(*self._consumers, return_exceptions=True)
        self._consumers.clear()

        if self._connection and not self._connection.is_closed:
            await self._connection.close()
        logger.info("Consumer stopped")

    async def _consume_queue(self, priority: TaskPriority) -> None:
        """Продолжать брать сообщения из очереди одного приоритета."""
        channel = await self._connection.channel()
        await channel.set_qos(prefetch_count=settings.WORKER_PREFETCH_COUNT)

        exchange = await channel.declare_exchange(
            settings.TASK_EXCHANGE,
            ExchangeType.TOPIC,
            durable=True,
        )
        queue = await channel.declare_queue(
            priority.queue_name,
            durable=True,
            arguments={
                "x-dead-letter-exchange": settings.DEAD_LETTER_EXCHANGE,
                "x-message-ttl": 86_400_000,
            },
        )
        await queue.bind(exchange, routing_key=priority.routing_key)

        logger.info("Consuming queue=%s", priority.queue_name)

        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                if not self._running:
                    break
                asyncio.create_task(self._handle_message(message))

    async def _handle_message(self, message: AbstractIncomingMessage) -> None:
        """Обработка одного сообщения RabbitMQ с учётом ограничения параллелизма."""
        async with self._semaphore:
            task_msg: Optional[TaskMessage] = None
            try:
                payload = json.loads(message.body.decode())
                task_msg = TaskMessage(**payload)

                async with AsyncSessionLocal() as session:
                    repo = TaskRepository(session)

                    task = await repo.get_by_id(task_msg.task_id)
                    if task is None:
                        logger.warning(
                            "Task not found task_id=%s — discarding", task_msg.task_id
                        )
                        await message.ack()
                        return

                    if task.status == TaskStatus.CANCELLED:
                        logger.info(
                            "Task cancelled task_id=%s — discarding", task_msg.task_id
                        )
                        await message.ack()
                        return

                    await repo.transition_to_in_progress(task_msg.task_id)
                    await session.commit()

                # Обработка выполняется вне сессии, чтобы не держать соединение открытым
                result = await process_task(task_msg.task_id, task_msg.priority)

                async with AsyncSessionLocal() as session:
                    repo = TaskRepository(session)
                    await repo.transition_to_completed(task_msg.task_id, result)
                    await session.commit()

                await message.ack()

            except Exception as exc:
                logger.exception(
                    "Error processing task_id=%s",
                    task_msg.task_id if task_msg else "unknown",
                )
                await self._handle_failure(message, task_msg, exc)

    async def _handle_failure(
        self,
        message: AbstractIncomingMessage,
        task_msg: Optional[TaskMessage],
        exc: Exception,
    ) -> None:
        """Определяет, нужно ли повторить задачу или окончательно пометить её как неуспешную."""
        if task_msg is None:
            # Некорректное сообщение отправляем в DLQ без повторов
            await message.nack(requeue=False)
            return

        retry_count = task_msg.retry_count + 1
        error_str = f"{type(exc).__name__}: {exc}"

        if retry_count <= settings.TASK_MAX_RETRIES:
            logger.info(
                "Scheduling retry %d/%d for task_id=%s",
                retry_count,
                settings.TASK_MAX_RETRIES,
                task_msg.task_id,
            )
            # Задержка
            delay = settings.TASK_RETRY_DELAY * (2 ** (retry_count - 1))
            await asyncio.sleep(delay)

            # Повторная публикация
            from app.workers.publisher import TaskPublisher

            publisher = TaskPublisher()
            await publisher.connect()
            retried_msg = TaskMessage(
                task_id=task_msg.task_id,
                priority=task_msg.priority,
                retry_count=retry_count,
            )
            await publisher.publish(retried_msg)
            await publisher.close()
            await message.ack()
        else:
            logger.error(
                "Task exceeded max retries task_id=%s error=%s",
                task_msg.task_id,
                error_str,
            )
            async with AsyncSessionLocal() as session:
                repo = TaskRepository(session)
                await repo.transition_to_failed(
                    task_msg.task_id, error_str, retry_count
                )
                await session.commit()
            await message.ack()
