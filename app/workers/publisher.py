import json
import logging
from typing import Optional

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from aio_pika.abc import AbstractRobustConnection

from app.core.config import settings
from app.core.enums import TaskPriority
from app.schemas.task import TaskMessage

logger = logging.getLogger(__name__)


class TaskPublisher:
    """Публикует сообщения задач в RabbitMQ с маршрутизацией по приоритету."""

    def __init__(self) -> None:
        self._connection: Optional[AbstractRobustConnection] = None
        self._channel = None
        self._exchange = None

    async def connect(self) -> None:
        """Установить устойчивое (с автопереподключением) соединение с RabbitMQ."""
        self._connection = await aio_pika.connect_robust(
            settings.RABBITMQ_URL,
            reconnect_interval=5,
        )
        self._channel = await self._connection.channel()

        # Dead-letter exchange
        dlx = await self._channel.declare_exchange(
            settings.DEAD_LETTER_EXCHANGE,
            ExchangeType.FANOUT,
            durable=True,
        )
        await self._channel.declare_queue(
            settings.DEAD_LETTER_QUEUE,
            durable=True,
        )

        # Основной topic exchange
        self._exchange = await self._channel.declare_exchange(
            settings.TASK_EXCHANGE,
            ExchangeType.TOPIC,
            durable=True,
        )

        # Объявление и привязка очередей по приоритетам
        for priority in TaskPriority:
            queue = await self._channel.declare_queue(
                priority.queue_name,
                durable=True,
                arguments={
                    "x-dead-letter-exchange": settings.DEAD_LETTER_EXCHANGE,
                    "x-message-ttl": 86_400_000,  # 24 часа TTL
                },
            )
            await queue.bind(self._exchange, routing_key=priority.routing_key)

        logger.info("Publisher connected to RabbitMQ and topology declared")

    async def publish(self, message: TaskMessage) -> None:
        """Отправить TaskMessage в очередь, соответствующую его приоритету."""
        if self._exchange is None:
            await self.connect()

        body = json.dumps(message.model_dump()).encode()
        amqp_message = Message(
            body=body,
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json",
        )

        try:
            await self._exchange.publish(
                amqp_message,
                routing_key=message.priority.routing_key,
            )
            logger.info(
                "Published task_id=%s to queue=%s",
                message.task_id,
                message.priority.queue_name,
            )
        except Exception as exc:
            logger.exception("Failed to publish task_id=%s", message.task_id)
            from app.core.exceptions import QueuePublishException
            raise QueuePublishException() from exc

    async def close(self) -> None:
        if self._connection and not self._connection.is_closed:
            await self._connection.close()
            logger.info("Publisher connection closed")


_publisher: Optional[TaskPublisher] = None


async def get_publisher() -> TaskPublisher:
    """Зависимость, которая возвращает _publisher."""
    global _publisher
    if _publisher is None:
        _publisher = TaskPublisher()
        await _publisher.connect()
    return _publisher
